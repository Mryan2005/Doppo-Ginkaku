"""Behavioral checks of development feedback using only temporary project state."""

from datetime import datetime, timezone
import io
import json
import os
from pathlib import Path
import sys
from types import SimpleNamespace
import unittest
from unittest.mock import patch

if __package__:
    from .project_cli import ProjectCliTests, SCRIPTS, script_path
else:
    from project_cli import ProjectCliTests, SCRIPTS, script_path

with script_path():
    from design_experience import MAX_RECORDS, STAGES, check_record, execute, rank
    from review_io import reject_experience
    from verify_dev_coverage import run_tests
    from project_state import replace_state, state_path
    from review_session import AGENTS, reviewer_environment, run_structured


SCRIPT = "design_experience.py"
QUERY = {"tags": ["retry", "history"], "context": {"module": "history", "api": "v2"}}
EVENT = {
    "id": "R4-retry", "tags": QUERY["tags"], "applies_to": {"module": "history"},
    "source": {"kind": "test", "ref": "history.xml#retry"},
    "choice": "按请求去重", "outcome": "passed", "evidence": "离线重试后只有一条历史",
}
DETAILS = {
    "requirements": {"omission": "漏了离线重试", "correction": "重试要保留同一请求标识"},
    "architecture": {"cause": "入口各自持久化", "duplication": "重连与手动提交重复写入"},
    "coding": {"pitfall": "循环内重新生成标识"},
    "debugging": {"symptom": "重试多写", "cause": "标识改变", "fix": "复用同一个请求标识"},
    "testing": {"boundary": "写入成功但确认响应丢失"},
    "performance": {"metric": "p95", "unit": "ms", "direction": "lower", "workload": "1k retries",
                    "before": 30.2, "after": 22, "quality_preserved": True},
    "tokens": {"context": "无关页面源码", "workload": "重试修复的同题同模型成对会话",
               "before": 2000, "after": 1500, "quality_preserved": True},
}


def observation(scope):
    event = dict(EVENT, details=DETAILS[scope])
    if scope == "requirements":
        event.update(source={"kind": "user", "ref": "R4/rev2"}, outcome="accepted", evidence="用户更正重试规则")
    elif scope in ("performance", "tokens"):
        kind = "benchmark" if scope == "performance" else "usage"
        event.update(source={"kind": kind, "ref": "run-42/run-43"}, evidence="重试用例均通过且用量降低")
    return event


class FeedbackValidationTests(unittest.TestCase):
    def test_source_scope_outcome_and_category_content_are_mandatory(self):
        for scope in ("design", "theme", *DETAILS):
            event = observation(scope) if scope in DETAILS else EVENT
            self.assertEqual(check_record(event, scope), event)
            for key in event:
                with self.subTest(scope=scope, missing=key), self.assertRaises(ValueError):
                    check_record({k: v for k, v in event.items() if k != key}, scope)
            for key in event.get("details", {}):
                with self.subTest(scope=scope, missing_detail=key), self.assertRaises(ValueError):
                    check_record(dict(event, details={k: v for k, v in event["details"].items() if k != key}), scope)
        for fields in ({"source": "unknown"}, {"source": {"kind": "user", "ref": "R4"}},
                       {"source": {"kind": "review", "ref": "pass"}},
                       {"source": {"kind": "test", "ref": "  "}}, {"applies_to": {}},
                       {"applies_to": {"version": ""}}, {"applies_to": {"v": "a", " v": "b"}},
                       {"invalidated": "old"}, {"expires_at": "2028-07-02T00:00:00"},
                       {"expires_at": "2028-02-30T09:00:00Z"}, {"expires_at": "2028-07-02T00:00:00+08:65"}):
            with self.subTest(fields=fields), self.assertRaises(ValueError):
                check_record(dict(EVENT, **fields))

    def test_real_measurements_and_quality_are_required_for_positive_feedback(self):
        for scope in ("performance", "tokens"):
            event = observation(scope)
            with self.assertRaises(ValueError):
                check_record(dict(event, source=EVENT["source"]), scope)
            for before in (True, float("inf"), float("nan"), "100", -1, None):
                with self.subTest(scope=scope, before=before), self.assertRaises(ValueError):
                    check_record(dict(event, details=dict(event["details"], before=before)), scope)
            for change in ({"quality_preserved": False}, {"after": event["details"]["before"]}, {"after": 5000}):
                row = dict(event, details={**event["details"], **change})
                with self.assertRaisesRegex(ValueError, "conflicts"):
                    check_record(row, scope)
                self.assertEqual(check_record(dict(row, outcome="failed"), scope)["outcome"], "failed")
        with self.assertRaises(ValueError):
            check_record(dict(observation("tokens"), details=dict(DETAILS["tokens"], after=17.5)), "tokens")
        higher = dict(DETAILS["performance"], metric="throughput", unit="req/s", direction="higher", after=59.4)
        self.assertEqual(check_record(dict(observation("performance"), details=higher), "performance")["details"], higher)

    def test_exclusions_precede_similarity_limit_and_baseline(self):
        now = datetime(2026, 6, 30, 16, tzinfo=timezone.utc)
        expired = dict(EVENT, expires_at="2026-07-01T00:00:00+08:00", outcome="failed")
        wrong = dict(EVENT, applies_to={"module": "history", "api": "V2"}, outcome="failed")
        other = dict(EVENT, applies_to={"module": "history", "platform": "ios"}, outcome="failed")
        active = dict(EVENT, tags=["history"], expires_at="2026-06-30T16:00:00.1Z")
        blocked = [expired, wrong, other, dict(EVENT, invalidated="retired")] * 3
        self.assertEqual(rank([active, *blocked], QUERY, now=now), rank([active], QUERY, now=now))
        self.assertEqual(rank([active], QUERY, now=now)["matches"], 1)
        for context in (None, {}, {"module": "  "}):
            with self.assertRaises(ValueError):
                rank([active], dict(QUERY, context=context))


class DevelopmentExperienceTests(ProjectCliTests):
    def call(self, scope, *args, **kwargs):
        return self.invoke_json(SCRIPT, "--scope", scope, *args, **kwargs)

    def recall(self, stage, **kwargs):
        return self.invoke_json(SCRIPT, "recall", stage, value=QUERY, **kwargs)

    def test_wording_is_local_exact_and_never_guesses_through_conflict(self):
        event = dict(EVENT, choice="interpret", outcome="accepted", source={"kind": "user", "ref": "R2/rev3"},
                     applies_to={"stage": "dev", "module": "history", "phrase": "收起来"},
                     details={"meaning": "折叠侧栏", "boundary": "保留内容和入口"})
        request = dict(QUERY, phrase="收起来")

        def lookup(*flags, stage="dev", value=request, **kwargs):
            return self.invoke_json(SCRIPT, "recall", stage, *flags, value=value, **kwargs).get("wording")

        self.call("wording", "record", "0", value=event)
        expected = dict(event["details"], id=event["id"])
        self.assertEqual(lookup(), expected)
        self.assertEqual(lookup("--brief"), expected)
        self.assertIsNone(lookup("--cases-only"))
        self.assertIsNone(lookup(project=self.other))
        self.assertIsNone(lookup(stage="design"))
        self.assertIsNone(lookup(value=dict(request, context={"module": "editor"})))
        self.assertIsNone(lookup(value=dict(request, phrase="不要收起来")))
        conflict = dict(request, context=dict(QUERY["context"], phrase="不要收起来"))
        self.assertEqual(lookup(value=conflict), {"conflict": True})
        self.assertIsNone(lookup(value=QUERY))
        changed = dict(event, id="new", details=dict(event["details"], meaning="折叠历史分组"))
        self.call("wording", "record", "1", value=changed)
        self.assertEqual(lookup(), {"conflict": True})
        self.call("wording", "invalidate", "2", "new", "纠正")
        self.assertEqual(lookup(), expected)
        self.call("wording", "forget", "3", event["id"])
        self.assertIsNone(lookup())

    def test_wording_needs_explicit_user_feedback_and_scope(self):
        event = dict(EVENT, details={"meaning": "折叠", "boundary": "不删除"}, choice="interpret",
                     applies_to={"stage": "dev", "module": "sidebar", "phrase": "收起来"})
        self.call("wording", "record", "0", value=event, error="accepted")
        event.update(source={"kind": "user", "ref": "R1"}, outcome="accepted")
        self.call("wording", "record", "0", value=dict(event, applies_to={"stage": "dev"}), error="module")
        self.call("wording", "record", "0", value=dict(event, expires_at="2020-01-01T00:00:00Z"))
        result = self.invoke_json(SCRIPT, "recall", "dev", value=dict(QUERY, phrase="收起来", context={"module": "sidebar"}))
        self.assertNotIn("wording", result)

    def test_stage_routing_bounded_and_scoped(self):
        for stage in STAGES:
            self.assertEqual(self.recall(stage)["observations"], [])
        self.assertFalse(self.home.exists())
        self.assertFalse({"review", "merge", "eval", "verify"} & STAGES.keys())
        for scope, stage in zip(DETAILS, ("wish", "design", "dev", "debug", "test", "performance", "wish")):
            event = observation(scope)
            self.assertEqual(self.call(scope, "record", "0", value=event), {"count": 1, "revision": 1})
            result = self.recall(stage)
            self.assertEqual(result["revisions"][scope], 1)
            self.assertIn(dict(event, scope=scope), result["observations"])
            self.assertEqual(self.recall(stage, project=self.other)["observations"], [])
            ranked = self.call(scope, "rank", value=QUERY)
            self.assertEqual(ranked["results"][0]["examples"][0]["details"], DETAILS[scope])
        self.assertEqual(len(self.recall("dev")["observations"]), 3)
        self.assertEqual([r["scope"] for r in self.recall("wish")["observations"]], ["requirements", "tokens"])
        self.assertEqual([r["scope"] for r in self.recall("theme")["observations"]], ["tokens"])

    def test_expiration_and_idempotent_invalidation_do_not_revive_stale_feedback(self):
        event = observation("debugging")
        old = dict(event, id="past", expires_at="2001-02-03T00:00:00Z")
        self.call("debugging", "record", "0", value=old)
        self.call("debugging", "record", "1", value=event)
        self.assertEqual(self.call("debugging", "rank", value=QUERY)["matches"], 1)
        self.call("debugging", "invalidate", "1", event["id"], "接口改版", error="stale revision")
        self.call("debugging", "invalidate", "2", event["id"], " ", error="invalidation reason")
        for rev in ("2", "3"):
            self.assertEqual(self.call("debugging", "invalidate", rev, event["id"], "接口改版")["revision"], 3)
        self.call("debugging", "record", "3", value=event, error="inactive feedback")
        self.call("debugging", "record", "3", value=dict(event, id="past"), error="inactive feedback")
        self.assertEqual(self.recall("debug")["observations"], [])
        self.assertEqual(self.call("debugging", "rank", value=QUERY)["matches"], 0)
        records = self.call("debugging", "list")["records"]
        self.assertEqual(records[0]["invalidated"], "接口改版")
        self.assertEqual([r["status"] for r in records], ["invalidated", "expired"])
        self.assertEqual(self.call("debugging", "forget", "3", "past")["count"], 1)

    def test_old_design_and_theme_feedback_needs_attribution_without_automatic_migration(self):
        legacy = {k: v for k, v in EVENT.items() if k not in ("source", "applies_to")}
        for scope in ("design", "theme"):
            with patch.dict(os.environ, {"CODEX_HOME": str(self.home)}):
                path = state_path(self.project)
                replace_state(path, "experience." + scope, 0, [legacy])
            before = path.read_bytes()
            self.assertEqual(self.call(scope, "list")["records"], [dict(legacy, status="legacy")])
            self.assertEqual(self.call(scope, "rank", value=QUERY)["matches"], 0)
            self.assertEqual(self.recall(scope)["observations"], [])
            self.call(scope, "record", "1", value=legacy, error="feedback requires")
            self.assertEqual(before, path.read_bytes())
            self.assertEqual(self.call(scope, "record", "1", value=EVENT), {"count": 1, "revision": 2})
            self.assertEqual(self.call(scope, "rank", value=QUERY)["matches"], 1)

    def test_duplicate_context_key_fails_before_writing(self):
        bad = json.dumps(EVENT).replace('"module": "history"', '"module": "other", "module": "history"')
        self.invoke(SCRIPT, "--project", self.project, "--scope", "design", "record", "0",
                    content=bad, error="duplicate key")
        self.assertFalse(self.home.exists())

    def test_eligibility_uses_time_after_input_arrives(self):
        self.call("design", "record", "0", value=dict(EVENT, expires_at="2027-01-01T00:00:00Z"))
        args = SimpleNamespace(command="record", scope="design", project=self.project, revision=1)
        data = io.BytesIO(json.dumps(EVENT).encode())
        with patch.dict(os.environ, {"CODEX_HOME": str(self.home)}), \
                patch.object(sys, "stdin", SimpleNamespace(buffer=data)), patch("design_experience.datetime") as clock:
            clock.now.side_effect = lambda tz: datetime(2027 if data.tell() else 2026, 1, 1, tzinfo=tz)
            with self.assertRaisesRegex(ValueError, "inactive feedback"):
                execute(args)

    def test_capacity_does_not_revive_disabled_ids_and_forget_removes_digest(self):
        history = [dict(EVENT, invalidated="retired", evidence="old observation"),
                   dict(EVENT, id="past", expires_at="2001-02-03T00:00:00Z")]
        history.extend(dict(EVENT, id=str(i)) for i in range(MAX_RECORDS - 2))
        with patch.dict(os.environ, {"CODEX_HOME": str(self.home)}):
            path = state_path(self.project)
            replace_state(path, "experience.design", 0, history)
        for revision in ("1", "2"):
            self.call("design", "record", revision, value=dict(EVENT, id="new-" + revision))
        saved = self.call("design", "list")
        self.assertEqual(len(saved["records"]), MAX_RECORDS)
        self.assertEqual(saved["retired_count"], 2)
        self.assertNotIn("old observation", json.dumps(saved))
        for identifier in (EVENT["id"], "past"):
            self.call("design", "record", "3", value=dict(EVENT, id=identifier), error="inactive feedback")
        self.call("design", "forget", "3", EVENT["id"])
        self.assertEqual(self.call("design", "list")["retired_count"], 1)
        self.call("design", "clear", "4")
        self.assertEqual(self.call("design", "list"), {"revision": 5, "records": []})

    def test_private_test_and_eval_commands_have_fresh_state(self):
        self.call("coding", "record", "0", value=observation("coding"))
        probe = """
import os, pathlib, subprocess, sys
home = pathlib.Path(os.environ["CODEX_HOME"])
assert home.is_dir() and not list(home.iterdir()) and "CODEX_THREAD_ID" not in os.environ
probe = subprocess.run([sys.executable, "-B", sys.argv[1], "--project", ".", "--scope", "coding", "list"],
                       capture_output=True, text=True)
assert probe.returncode == 1 and "isolated reviewers" in probe.stderr and not probe.stdout
pathlib.Path(sys.argv[2]).write_text('<testsuite><testcase name="isolated"/></testsuite>')
"""
        with patch.dict(os.environ, {"CODEX_HOME": str(self.home), "CODEX_THREAD_ID": "developer"}):
            command = [sys.executable, "-B", "-c", probe, str(SCRIPTS / SCRIPT), "{junit}"]
            results, failed = run_tests(self.project, command, {}, private=True)
        self.assertEqual(results, {"isolated": "passed"})
        self.assertFalse(failed)

    def test_business_identifiers_and_requirement_text_are_preserved(self):
        content = json.dumps(EVENT)
        packet = {"coverage": {"experience": {"section": "S1", "tests": ["T1"]}},
                  "evidence": [{"source": "applicant.json", "text": '{"experience":"10 years"}'}],
                  "requirements": [{"id": "experience", "source": "example schema", "text": content}]}
        reject_experience(packet)
        self.assertEqual(packet["requirements"][0]["text"], content)

    def test_isolated_reviewer_cannot_use_project_state_or_receive_exported_feedback(self):
        event = observation("coding")
        self.call("coding", "record", "0", value=event)
        ranked = self.call("coding", "rank", value=QUERY)
        for data in (event, self.call("coding", "list"), ranked, {"source": "snippet", "text": json.dumps(ranked)},
                     {"source": "snippet", "text": "output\n```json\n" + json.dumps(ranked) + "\n```"},
                     {"source": "snippet", "text": "x", "data": ranked["results"][0]["examples"][0]},
                     self.recall("dev"), {"framework_experience": [{"text": "private"}]}):
            with self.subTest(fields=list(data)), patch("review_session.subprocess.run") as launch:
                with self.assertRaisesRegex(ValueError, "exclude project experience"):
                    run_structured({"evidence": [data]}, profile=AGENTS / "dev-code-reviewer.toml", response_schema={})
                launch.assert_not_called()
        isolated = Path(self.home.parent) / "review"
        isolated.mkdir()
        with patch.dict(os.environ, {"CODEX_HOME": str(self.home), "OPENAI_API_KEY": "test-only"}):
            env = reviewer_environment(isolated)
        self.assertFalse((isolated / "software-development-framework").exists())
        # Even if the parent home were mistakenly set again, reject all state operations.
        with patch.dict(os.environ, env):
            self.call("coding", "list", error="isolated reviewers")
            self.call("coding", "clear", "1", error="isolated reviewers")
            self.recall("dev", error="isolated reviewers")
        self.assertEqual(self.call("coding", "list")["revision"], 1)


if __name__ == "__main__":
    unittest.main()
