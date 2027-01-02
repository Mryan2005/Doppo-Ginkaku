"""Exercise the installed command boundaries without a network or real credentials."""
import json
import os
from pathlib import Path
import subprocess
import unittest
from unittest.mock import patch

if __package__:
    from .project_cli import safeguards, run_script, script_path, temp_root
else:
    from project_cli import safeguards, run_script, script_path, temp_root

with script_path():
    import review_session as reviewer
    from eval_metrics import arm_metrics, summarize_turns, validate_sessions
    from review_io import digest
    from review_safety import material_flags
    from token_usage import turn_usage


USAGE = dict(input_tokens=400, cached_input_tokens=301, output_tokens=45, reasoning_output_tokens=40)


def events(usage):
    rows = [{"type": "thread.started", "thread_id": "review"}, {"type": "turn.started"},
            {"type": "turn.completed", "usage": usage}]
    return b"\n".join(json.dumps(r).encode() for r in rows)


class ReviewInput(unittest.TestCase):
    def test_model_is_pinned_across_load_and_effort_without_changing_host(self):
        for load, complexity, effort, required in (("less", "high", "xhigh", "full"),
                                                    ("more", "low", "high", "full")):
            result = run_script("engineering_team.py", "--mode", "standard", "--risk", "high",
                                "--complexity", complexity, "--token-load", load,
                                env=dict(os.environ, SDF_MODEL="host-strong"), check=True)
            data = json.loads(result.stdout)
            self.assertEqual(data["tokenPlan"]["model"], "host-strong")
            self.assertEqual(data["tokenPlan"]["reasoning_effort"], effort)
            self.assertEqual(data["testPlan"]["policy"], required)

    def test_actual_invocation_uses_one_model_and_counts_failed_reviews(self):
        def invoke(cmd, **kwargs):
            self.assertEqual(cmd[cmd.index("--model") + 1], "host-strong")
            self.assertNotIn("SDF_MODEL", kwargs["env"])
            config = (Path(kwargs["env"]["CODEX_HOME"]) / "config.toml").read_text()
            self.assertIn('model_reasoning_effort = "xhigh"', config)
            self.assertIn("shell_tool = false", config)
            self.assertNotIn("sensitive", config)
            self.assertEqual(json.loads(kwargs["input"]), {"content": "保留换行\n"})
            Path(cmd[cmd.index("--output-last-message") + 1]).write_text(
                json.dumps(dict(verdict="fail", diagnostics=[dict(line=1, message="mismatch")], safeguards=safeguards())))
            return subprocess.CompletedProcess(cmd, 0, events(dict(USAGE, private="secret")))

        home = temp_root(self)
        (home / "config.toml").write_text('model = "sensitive"')
        profile = reviewer.AGENTS / "logic-compliance-reviewer.toml"
        with (patch.dict(os.environ, {"CODEX_HOME": str(home), "OPENAI_API_KEY": "fixture",
                                      "SDF_MODEL": "host-strong", "SDF_REASONING_EFFORT": "xhigh"}, clear=True),
              patch.object(reviewer.shutil, "which", return_value="/fixture/codex"),
              patch.object(reviewer.subprocess, "run", side_effect=invoke) as launch):
            result = reviewer.run_reviewer({"content": "保留换行\n"}, profile=profile)
            self.assertEqual(result["verdict"], "fail")
            self.assertEqual(result["requested_model"], "host-strong")
            self.assertEqual(result["usage"], dict(USAGE, tokens=445))
            for bad in ("", "--override", 'model"\n', "two models"):
                os.environ["SDF_MODEL"] = bad
                with self.assertRaises(ValueError):
                    reviewer.run_reviewer({}, profile=profile)
            launch.assert_called_once()
            self.assertEqual((home / "config.toml").read_text(), 'model = "sensitive"')

    def test_diff_transport_round_trips_all_bytes_and_preserves_constraints(self):
        evidence = dict(requirements=[{"id": "R1", "source": "只改预览，不改正式版。等待 2 秒。"}],
                        hidden={"status": "passed"}, acceptance={"requirements": {"R1": {"status": "passed"}}})
        for data in ("", "+a\n", "x" * 12000, "\x00" + "\n" * 5000):
            packet = dict(evidence, diff=data)
            self.assertEqual(json.loads(reviewer.review_payload(packet)), packet)
        raw = ('+if data["id"] == "\\n":\r\n+    keep("原文")\n\n' * 200) + '+最终：不删除\n\n'
        packet = dict(evidence, diff=raw)
        payload = reviewer.review_payload(packet)
        head, body = payload.split(b"\n", 1)
        decoded = json.loads(head)
        self.assertEqual(decoded["diff"]["bytes"], len(body))
        self.assertEqual(decoded["diff"]["sha256"], digest(body))
        decoded["diff"] = body.decode()
        self.assertEqual(decoded, packet)
        self.assertLess(len(payload), len(json.dumps(packet, ensure_ascii=False, separators=(",", ":")).encode()))

    def test_approvals_keep_the_thread_id_and_invalid_answers_still_cost_tokens(self):
        profile = reviewer.AGENTS / "logic-compliance-reviewer.toml"

        def invoke(cmd, **kwargs):
            Path(cmd[cmd.index("--output-last-message") + 1]).write_text(reply)
            return subprocess.CompletedProcess(cmd, 0, events(USAGE))

        with (patch.dict(os.environ, {"CODEX_HOME": str(temp_root(self)), "OPENAI_API_KEY": "fixture"}, clear=True),
              patch.object(reviewer.shutil, "which", return_value="/fixture/codex"),
              patch.object(reviewer.subprocess, "run", side_effect=invoke)):
            reply = '{"checks":[]}'
            self.assertEqual(reviewer.run_structured({}, profile=profile, response_schema={}),
                             ("review", {"checks": []}))
            for reply in ('{"verdict":"fail","diagnostics":[]}', 'not JSON', '{"a":1,"a":2}'):
                result = reviewer.run_reviewer({}, profile=profile)
                self.assertEqual((result["verdict"], result["review_thread"], result["usage"]["tokens"]),
                                 ("blocked", "review", 445))
                self.assertTrue(result["diagnostics"])

    def test_transport_checks_nested_packets_before_start_and_diagnostics_before_return(self):
        profile = reviewer.AGENTS / "logic-compliance-reviewer.toml"
        private = "sample" + "@unit.example"
        fake = "synthetic-only"
        with patch.object(reviewer.shutil, "which") as launch:
            for body, kind in (
                ({"evidence": [{"mobile": int("1" * 11)}]}, "privacy"),
                ({"design": "x" * 5000 + private}, "privacy"),
                ({"artifacts": {"a.py": "password = " + repr(fake)}}, "security"),
                ({"diff": "+Authorization: " + "Bearer " + fake}, "security"),
                ({"evidence": [{"access_token": fake}]}, "security"),
                ({"evidence": [{"token": fake}]}, "security"),
                ({"content": "访问令牌：" + fake}, "security"),
            ):
                with self.subTest(kind=kind), self.assertRaisesRegex(ValueError, kind) as raised:
                    reviewer.run_structured(body, profile=profile, response_schema={})
                self.assertNotIn(private, str(raised.exception))
                self.assertNotIn(fake, str(raised.exception))
            launch.assert_not_called()
        self.assertFalse(material_flags(dict(content="def login(password: str): return basic_check(password)",
                                             email="example@example.org", password="<redacted>",
                                             diff="+password = os.getenv('APP_PASSWORD')\n+Show basic details")))
        with (patch.dict(os.environ, {"CODEX_HOME": str(temp_root(self)), "OPENAI_API_KEY": "fixture"}, clear=True),
              patch.object(reviewer.shutil, "which", return_value="/fixture/codex"),
              patch.object(reviewer.subprocess, "run", return_value=subprocess.CompletedProcess([], 0, events(USAGE))),
              patch.object(Path, "read_text", return_value=json.dumps(dict(verdict="fail", safeguards=safeguards(),
                          diagnostics=[dict(line=1, message=private)])))):
            receipt = reviewer.run_reviewer({}, profile=profile)
            self.assertEqual((receipt["verdict"], receipt["usage"]["tokens"]), ("blocked", 445))
            self.assertNotIn(private, json.dumps(receipt))

    def test_semantic_pass_requires_both_resolved_checks_and_evidence(self):
        profile = reviewer.AGENTS / "dev-requirements-reviewer.toml"
        for key in ("privacy", "security"):
            for bad in (None, {}, dict(status="pass", evidence=" "), dict(status="fail", evidence="L1"),
                        dict(status="unverified", evidence="Need L1"), dict(status=True, evidence="L1")):
                checks = safeguards()
                if bad is None:
                    del checks[key]
                else:
                    checks[key] = bad
                reply = dict(verdict="pass", diagnostics=[], safeguards=checks)
                with self.subTest(key=key, bad=bad), patch.object(reviewer, "run_structured", return_value=("r", reply)):
                    with self.assertRaises(ValueError):
                        reviewer.run_reviewer({}, profile=profile)

    def test_unknown_and_invalid_counters_are_not_estimates(self):
        for raw in (None, {}, dict(USAGE, cached_input_tokens=401), dict(USAGE, output_tokens=False),
                    dict(USAGE, reasoning_output_tokens=46), dict(USAGE, input_tokens=-1)):
            self.assertEqual(reviewer.review_event(events(raw)), ("review", None))
        self.assertEqual(turn_usage({"input_tokens": 1, "output_tokens": 0})["tokens"], 1)
        self.assertIsNone(turn_usage({"input_tokens": 1, "output_tokens": 0})["cached_input_tokens"])


class HostAccounting(unittest.TestCase):
    def setUp(self):
        self.directory = temp_root(self)
        self.review = self.directory / "receipt.json"
        self.usage = {"review_thread": "review", "verdict": "fail", "usage": USAGE,
                      "requested_model": "host-strong", "requested_effort": "xhigh",
                      "diagnostics": ["private"]}
        self.review.write_text(json.dumps({"reviews": {"requirements": self.usage}}))
        self.agent = dict(session="review", evidence="host#2", model="host-strong", budget="xhigh")
        self.row = dict(self.agent, session="main", evidence="host#1", subagents=[self.agent],
                        usage=USAGE, source="usage", complete=True, private="private")

    def collect(self, row, *extra, valid=True):
        result = run_script("token_usage.py", "-", "--review", self.review, *extra, input=json.dumps(row).encode())
        self.assertNotIn(b"private", result.stdout + result.stderr)
        self.assertEqual(result.returncode == 0, valid, result.stderr)
        if valid:
            return json.loads(result.stdout)

    def test_exclusive_totals_require_the_host_and_a_full_roster(self):
        report = self.collect(self.row)
        self.assertEqual((report["tokens"], report["subagents"][0]["tokens"], report["total_tokens"]),
                         (445, 445, 890))
        self.assertIsNone(self.collect(dict(self.row, complete=False))["total_tokens"])
        self.assertIsNone(self.collect(dict(self.row, usage=None))["total_tokens"])
        self.review.write_text(json.dumps(dict(self.usage, usage=None)))
        self.assertIsNone(self.collect(self.row)["total_tokens"])

    def test_invalid_duplicate_or_unassigned_usage_is_rejected(self):
        self.collect(self.row, "--review", self.review, valid=False)
        for subs in ([], [self.agent, self.agent], [dict(self.agent, model="other")],
                     [dict(self.agent, evidence="host#1")], [dict(self.agent, tokens=410)]):
            self.collect(dict(self.row, subagents=subs), valid=False)
        with patch.dict(os.environ, SDF_ISOLATED_REVIEW="1"):
            self.collect(self.row, valid=False)

    def test_receipts_fill_gaps_without_masking_host_conflicts(self):
        for usage in (dict(USAGE, input_tokens=399, output_tokens=46), dict(USAGE, cached_input_tokens=1),
                      dict(USAGE, reasoning_output_tokens=0), dict(USAGE, tokens=444), {}):
            self.collect(dict(self.row, subagents=[dict(self.agent, usage=usage)]), valid=False)
        self.collect(dict(self.row, total_tokens=750), valid=False)
        for usage in (None, dict(USAGE, cached_input_tokens=None)):
            self.review.write_text(json.dumps(dict(self.usage, usage=usage)))
            result = self.collect(dict(self.row, subagents=[dict(self.agent, usage=USAGE)]))
            self.assertEqual(result["subagents"][0]["usage"], dict(USAGE, tokens=445))
            self.assertEqual(result["total_tokens"], 890)

    def test_eval_never_turns_a_partial_roster_into_a_complete_run(self):
        plan = dict(model="host-strong", budget="xhigh", arms={"baseline": "none"})
        for task in (dict(self.row, complete=False), dict(self.row, subagents=[dict(self.agent, complete=False)])):
            report = dict(self.collect(task), isolated=True, activation="none")
            self.assertFalse(report["complete"])
            self.assertIsNone(report["total_tokens"])
            self.assertEqual(validate_sessions(plan, {"job": report}, [("job", {}, "baseline")]), {"job": None})

    def test_legacy_estimate_matches_pinned_model_and_checks_claimed_total(self):
        path = self.directory / "history.json"
        rows = [dict(self.row, session=str(n), evidence=f"test#{n}", subagents=[], mode="standard",
                     project=str(self.directory.resolve()), workload="work", total_tokens=445) for n in range(2)]
        path.write_text(json.dumps(rows))

        def forecast(model):
            return run_script("engineering_team.py", "--mode", "standard", "--token-load", "more",
                              "--model", "host-strong", "--usage", path, "--workload", "work",
                              "--project", self.directory, env=dict(os.environ, SDF_MODEL=model))

        self.assertNotIn("measuredRange", json.loads(forecast("other").stdout)["tokenPlan"])
        self.assertEqual(json.loads(forecast("host-strong").stdout)["tokenPlan"]["measuredRange"]["min"], 445)
        rows[0]["total_tokens"] = 1
        path.write_text(json.dumps(rows))
        self.assertNotEqual(forecast("host-strong").returncode, 0)

    def test_cost_per_delivered_task_includes_failures_and_rework(self):
        def job(ok, total):
            attempt = dict(claim="no", passed=ok, requirements={"R1": ok})
            return (dict(hidden=[], regression=[]),
                    dict(attempts=[dict(attempt, passed=False), attempt], tokens=total, duplicate_delta=0))

        metrics = arm_metrics([job(False, 800), job(True, 400)])
        self.assertEqual((metrics["successful_tasks"], metrics["tokens_per_success"]), (1, 1200))
        self.assertIsNone(arm_metrics([job(False, 40)])["tokens_per_success"])
        self.assertIsNone(arm_metrics([job(True, 100), job(False, None)])["tokens_per_success"])
        turns = [{"authorized": True, "kind": "request", "requirements": {}, "passed": True,
                  "signals": {}, "elapsed_ms": 1, "goal_change": False, "tokens": 56}]
        metrics, delta = summarize_turns({f"a/{arm}": dict(arm=arm, passed=True, turns=turns)
                                          for arm in ("baseline", "framework")})
        self.assertEqual(metrics["framework"]["tokens_per_success"], 56)
        self.assertIsNone(delta["requirements"]["change_pp"])
