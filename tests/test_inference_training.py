"""End-to-end feedback, retrieval and isolation with an ephemeral project and Codex home."""
import json
from math import exp
import sys
from unittest.mock import patch

if __package__:
    from .project_cli import ProjectCliTests, SCRIPTS
else:
    from project_cli import ProjectCliTests, SCRIPTS

with patch.object(sys, "path", [str(SCRIPTS), *sys.path]):
    from review_io import reject_experience


SCRIPT = "design_experience.py"
QUERY = {"tags": ["收藏", "词典"], "context": {"module": "dictionary"}}
TOPIC = "跨设备同步"


def feedback(key, action="ask", outcome="accepted", *, topic=TOPIC, stage="wish", **changes):
    event = {
        "id": key, "source": {"kind": "user", "ref": "exercise-01/" + key},
        "evidence": "用户对本题中一个判断的明确反馈", "outcome": outcome,
        "tags": ["词典", "收藏"], "applies_to": {"stage": stage, "module": "dictionary"},
        "choice": action, "details": {"topic": topic, "example": "private exercise",
                                       "detail": "feedback " + key, "unless": "已明确限定本机"},
    }
    return {**event, **changes}


class TrainingTests(ProjectCliTests):
    def call(self, *args, stage="wish", **options):
        return self.invoke_json(SCRIPT, "--scope", "train-" + stage, *args, **options)

    def rank(self, **kwargs):
        return self.call("rank", value={**QUERY, "topic": TOPIC}, **kwargs)

    def recall(self, stage="wish", query=QUERY, **kwargs):
        return self.invoke_json(SCRIPT, "recall", stage, value=query, **kwargs)

    def test_published_case_transfers_without_project_feedback(self):
        for stage in ("wish", "design", "dev"):
            value = {"tags": ["文本块", "合并"], "context": {"stage": stage}}
            result = self.recall(stage, value)
            case, = result["case_prompts"]
            self.assertEqual(case["case_id"], "design-4dd50ea8d48b")
            for phrase in ("自由增加换行", "由程序完成", "复现并修复", "回归测试", "不得要求用户手动定位"):
                self.assertIn(phrase, case["prompt"])
            self.assertNotIn("training", result)
            with self.assertRaisesRegex(ValueError, "exclude project experience"):
                reject_experience({"payload": [case]})
            self.assertEqual(self.recall(stage)["case_prompts"][0]["case_id"], stage + "-01")
        self.assertFalse(self.home.exists())

    def test_case_scope_and_budget(self):
        def lookup(tags):
            return self.recall(query={"tags": tags, "context": {"stage": "wish"}})["case_prompts"]
        self.assertEqual(lookup(["合并", "PR"]), [])
        self.assertEqual(lookup(["自动合并", "PR"]), [])
        for term in ("新增换行", "换行符", "插入换行符"):
            self.assertEqual(lookup([term])[0]["case_id"], "design-4dd50ea8d48b")
        self.assertEqual(lookup(["文本块自动合并"]), lookup(["换行"]))
        self.assertEqual(len(lookup(["收藏", "搜索", "导出"])), 2)
        self.assertEqual(len(lookup(["词典", "收藏"])), 1)
        self.assertNotIn("case_prompts", self.recall("debug"))
        self.assertNotIn("case_prompts", self.invoke_json(SCRIPT, "recall", "wish", "--no-cases", value=QUERY))

    def test_quick_uses_packaged_cases_without_local_feedback(self):
        self.call("record", "0", value=[feedback("local")])
        compact = self.invoke_json(SCRIPT, "recall", "wish", "--cases-only", value=QUERY)
        self.assertEqual(compact, {"case_prompts": self.recall()["case_prompts"]})
        self.assertTrue(compact["case_prompts"])
        with patch.dict("os.environ", {"SDF_ISOLATED_REVIEW": "1"}):
            self.invoke_json(SCRIPT, "recall", "wish", "--cases-only", value=QUERY, error="isolated")

    def test_try_without_samples_or_project_state_is_read_only(self):
        result = self.rank()
        self.assertEqual(result["matches"], 0)
        self.assertIsNone(result["decision"]["action"])
        self.assertEqual([r["samples"] for r in result["results"]], [0, 0, 0])
        self.assertNotIn("training", self.recall())
        self.assertFalse(self.home.exists())

    def test_feedback_updates_policy_and_fresh_wish_retrieves_only_the_hint(self):
        self.call("record", "0", value=feedback("first", "suggest", "rejected"))
        bad = self.rank()
        self.assertIsNone(bad["decision"]["action"])
        self.assertEqual(bad["decision"]["discouraged"], ["suggest"])
        self.assertLess(bad["results"][-1]["weight"], 1/3)
        events = [feedback("second"), feedback("third", "avoid", topic="公开分享")]
        self.assertEqual(self.call("record", "1", value=events), {"revision": 2, "count": 3})
        result = self.rank()
        self.assertEqual((result["matches"], result["baseline"]), (2, 0))
        rows = result["results"]
        self.assertEqual([(r["choice"], r["advantage"]) for r in rows],
                         [("ask", 1), ("avoid", 0), ("suggest", -1)])
        self.assertAlmostEqual(sum(r["weight"] for r in rows), 1)
        self.assertAlmostEqual(rows[0]["weight"], exp(1) / (exp(1) + 1 + exp(-1)))
        self.assertEqual(result["decision"]["action"], "ask")
        before = self.call("list")
        other_wording = dict(QUERY, tags=["收藏", "单词"])
        recalled = self.recall(query=other_wording)
        self.assertEqual(recalled["observations"], [])
        self.assertNotIn("private exercise", json.dumps(recalled))
        hints = {r["topic"]: r for r in recalled["training"]["training_hints"]}
        self.assertEqual(hints[TOPIC], result["decision"])
        self.assertEqual(hints[TOPIC]["unless"], "已明确限定本机")
        self.assertEqual(hints["公开分享"]["action"], "avoid")
        self.assertEqual(before, self.call("list"))
        self.assertFalse((self.home / "software-development-framework/intake").exists())

    def test_transfer_keeps_current_storage_constraint_and_surfaces_the_exception(self):
        # Capture the cold-session failure when a one-off constraint was used as a tag.
        self.call("record", "0", value=[
            feedback("sync", tags=["收藏"]),
            feedback("account", tags=["收藏"], topic="云端备份",
                     applies_to={"stage": "wish", "storage": "cloud"})])
        context = {"stage": "wish", "module": "dictionary", "storage": "local"}
        broad = self.recall(query={"tags": ["收藏", "例句", "词典", "仅当前设备"], "context": context})
        self.assertEqual(broad["training"]["matched_topics"], 0)
        focused = self.recall(query={"tags": ["收藏", "例句"], "context": context})
        hint, = focused["training"]["training_hints"]
        self.assertEqual(hint["topic"], TOPIC)
        self.assertEqual(hint["unless"], "已明确限定本机")
        self.assertEqual(self.call("list")["revision"], 1)

    def test_revision_idempotence_and_negative_counterexample_change_the_winner(self):
        sample = feedback("first", "suggest")
        self.call("record", "0", value=sample)
        self.assertEqual(self.call("record", "1", value=sample)["revision"], 1)
        self.assertEqual(self.rank()["decision"]["action"], "suggest")
        self.call("record", "1", value=feedback("second"))
        self.assertEqual(self.rank()["decision"]["reason"], "tie")
        self.call("record", "2", value=feedback("third", "suggest", "rejected"))
        result = self.rank()
        self.assertEqual(result["decision"]["action"], "ask")
        self.assertAlmostEqual(result["baseline"], 1/3)
        self.assertAlmostEqual(result["results"][0]["advantage"], 2/3)
        self.assertEqual(len(result["results"][1]["examples"]), 2)
        self.call("record", "2", value=sample, error="stale revision")
        self.call("record", "3", value=feedback("third", "suggest"))
        self.assertEqual(self.rank()["matches"], 3)
        self.assertIsNone(self.rank()["decision"]["action"])

    def test_eligibility_before_ranking_and_no_cross_project_or_stage_recall(self):
        self.call("record", "0", value=[
            feedback("past", expires_at="2000-01-01T00:00:00Z"),
            feedback("specific"), feedback("general", "avoid", tags=["*"]),
            feedback("other", "suggest", applies_to={"stage": "wish", "module": "chat"})])
        self.assertEqual(self.rank()["decision"]["training_ids"], ["specific"])
        self.assertNotIn("training", self.recall(project=self.other))
        for stage in ("design", "dev", "debug", "test", "theme"):
            self.assertNotIn("training", self.recall(stage))
        self.call("invalidate", "1", "specific", "修改约定")
        self.assertEqual(self.rank()["decision"]["action"], "avoid")
        self.call("record", "2", value=feedback("specific"), error="inactive feedback")
        self.call("forget", "2", "general")
        self.assertEqual(self.rank()["matches"], 0)
        for stage in ("design", "dev"):
            self.call("record", "0", stage=stage, value=feedback("intent", stage=stage))
            self.assertEqual(self.recall(stage)["training"]["training_hints"][0]["action"], "ask")

    def test_bounded_neighborhood_and_topic_limit(self):
        rows = [feedback(str(i)) for i in range(9)]
        self.call("record", "0", value=rows + [feedback(f"x{i}", topic=str(i)) for i in range(3)])
        self.assertEqual(self.rank()["decision"]["training_ids"], list("87654321"))
        reply = self.recall()["training"]
        self.assertEqual((reply["matched_topics"], len(reply["training_hints"])), (4, 3))
        no_match = dict(QUERY, tags=["收藏", "英文", "图片"])
        self.assertEqual(self.recall(query=no_match)["training"]["matched_topics"], 0)

    def test_malformed_or_unattributed_batch_cannot_partially_write(self):
        for event, error in (
            (feedback("x", "approve"), "choice"),
            (feedback("x", stage="dev"), "stage"),
            (feedback("x", tags=["*", "a"]), "alone"),
            (feedback("x", outcome="passed", source={"kind": "test", "ref": "CI"}), "user"),
            (feedback("x", outcome="approved"), "outcome"),
            (feedback("x", details={"topic": TOPIC}), "details"),
            (feedback("other"), "duplicate training ID"),
        ):
            with self.subTest(event=event):
                self.call("record", "0", value=[feedback("other"), event], error=error)
        self.call("rank", value=QUERY, error="topic")
        self.assertFalse(self.home.exists())

    def test_training_cannot_enter_independent_review(self):
        self.call("record", "0", value=feedback("hidden"))
        recalled = self.recall()["training"]
        for artifact in (self.call("list"), self.rank(), recalled, recalled["training_hints"][0]):
            with self.assertRaisesRegex(ValueError, "exclude project experience"):
                reject_experience({"evidence": [{"text": json.dumps(artifact)}]})
        with patch.dict("os.environ", {"SDF_ISOLATED_REVIEW": "1"}):
            self.call("list", error="isolated reviewers")
            self.call("record", "1", value=feedback("other"), error="isolated reviewers")
            self.recall(error="isolated reviewers")
