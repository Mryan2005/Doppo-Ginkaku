"""Exercise the installed CLI against synthetic, independent project roots."""
from concurrent.futures import ThreadPoolExecutor
import json
import os
from pathlib import Path
import sqlite3
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

if __package__:
    from .project_cli import SCRIPTS
else:
    from project_cli import SCRIPTS


class KnowledgeTests(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.home = self.root / "codex"
        self.project = self.root / "app"
        self.other = self.root / "second"
        for project in (self.project, self.other):
            project.mkdir()
            (project / "merge.py").write_text("pass")
        self.note = dict(id="merge.align", summary="换行不改变锚点", details="只适用同一基线",
                         source="R1 test_newline", evidence="定位到第二段", tags=["换行", "align"],
                         files=["merge.py"])

    def cli(self, *args, data=None, project=None, isolated=False, script="knowledge.py"):
        env = dict(os.environ, CODEX_HOME=str(self.home), SDF_ISOLATED_REVIEW=str(int(isolated)))
        return subprocess.run([sys.executable, "-B", SCRIPTS / script, "--project", project or self.project,
                               *args], input=json.dumps(data), text=True, capture_output=True,
                              cwd=self.root, env=env, timeout=10)

    def read(self, *args, **kwargs):
        result = self.cli(*args, **kwargs)
        self.assertEqual(result.returncode, 0, result.stderr)
        return json.loads(result.stdout)

    def test_read_only_and_isolated(self):
        self.assertEqual(self.read("search", "align"), [])
        self.assertFalse(self.home.exists())
        for action in (("record",), ("search", "align"), ("show", "merge.align")):
            self.assertIn("isolated", self.cli(*action, isolated=True, data=self.note).stderr)
        self.assertFalse(self.home.exists())
        self.read("record", data=self.note)
        self.assertEqual(self.read("search", "align", project=self.other), [])
        self.assertIn("unknown", self.cli("show", "merge.align", project=self.other).stderr)

    def test_index_summary_and_details(self):
        for i in range(5):
            self.read("record", data=dict(self.note, id=f"case.{i}", tags=["换行", f"term{i}"]))
        page = self.read("search", "换行", "TERM0")
        self.assertEqual([r["knowledge_id"] for r in page], ["case.0", "case.4"])
        self.assertEqual(set(page[0]), {"knowledge_id", "revision", "summary"})
        self.assertEqual(self.read("search", "case.0"), page[:1])
        self.assertEqual(len(self.read("search", "merge.py")), 2)
        detail = self.read("show", "case.0")
        self.assertEqual(detail["status"], "current")
        self.assertEqual(detail["evidence"], self.note["evidence"])
        self.assertLess(len(json.dumps(page)), len(json.dumps(detail)))
        with sqlite3.connect(next(self.home.rglob("knowledge.sqlite3"))) as db:
            plan = db.execute("EXPLAIN QUERY PLAN SELECT id FROM terms WHERE term=?", ("换行",))
            self.assertIn("SEARCH", plan.fetchone()[-1])

    def test_stale_reverify_and_invalidate(self):
        self.assertEqual(self.read("record", data=self.note), self.read("record", data=self.note))
        file = self.project / "merge.py"
        file.write_text("changed")
        self.assertEqual(self.read("search", "align"), [])
        self.assertEqual(self.read("show", "merge.align")["status"], "stale")
        self.assertIn("stale revision", self.cli("record", data=self.note).stderr)
        updated = dict(self.note, tags=["new"])
        self.assertEqual(self.read("record", "1", data=updated)["revision"], 2)
        self.assertEqual(self.read("search", "align"), [])
        self.assertEqual(len(self.read("search", "new")), 1)
        file.unlink()
        self.assertFalse(self.read("search", "new"))
        self.read("invalidate", "merge.align", "2")
        file.write_text("changed")
        self.assertFalse(self.read("search", "new"))
        self.assertEqual(self.read("show", "merge.align")["status"], "inactive")

    def test_first_write_rollback_does_not_break_recall(self):
        self.assertIn("stale revision", self.cli("record", "2", data=self.note).stderr)
        self.assertEqual(self.read("search", "align"), [])
        query = {"tags": ["换行"], "context": {"stage": "dev"}}
        result = self.read("recall", "dev", "--brief", script="design_experience.py", data=query)
        self.assertNotIn("knowledge", result)
        self.assertTrue(result["case_prompts"])
        self.read("record", data=self.note)
        self.read("record", data=dict(self.note, id="MERGE.ALIGN"))
        self.assertEqual(len(self.read("search", "merge.align")), 1)
        self.assertEqual(self.read("show", "Merge.Align")["revision"], 1)

    def test_concurrent_first_update(self):
        def write(term):
            return self.cli("record", data=dict(self.note, tags=[term]))
        with ThreadPoolExecutor(max_workers=2) as pool:
            results = list(pool.map(write, ["one", "two"]))
        self.assertEqual(sorted(row.returncode for row in results), [0, 1])
        self.assertIn("stale revision", next(row.stderr for row in results if row.returncode))
        self.assertEqual(len(self.read("search", "one", "two")), 1)

    def test_reject_invalid_input_and_external_anchors(self):
        (self.project / "link").symlink_to(self.other / "merge.py")
        for data in (dict(self.note, files=["link"]), dict(self.note, files=["../second/merge.py"]),
                     dict(self.note, files=["missing"]), dict(self.note, evidence=" "),
                     dict(self.note, transcript="private")):
            self.assertEqual(self.cli("record", data=data).returncode, 1)
        self.assertFalse(self.home.exists())

    def test_incremental_lookup_across_development_stages(self):
        self.read("record", data=self.note)
        options = dict(script="design_experience.py", data={"tags": ["edit"], "context": {"file": "merge.py"}})
        expected = self.read("search", "align")
        for stage in ("dev", "debug", "test", "performance"):
            with self.subTest(stage=stage):
                full = self.read("recall", stage, **options)
                compact = self.read("recall", stage, "--brief", **options)
                self.assertEqual(full["knowledge"], expected)
                self.assertEqual(compact["knowledge"], expected)
                self.assertNotIn("observations", compact)
                if stage != "dev":
                    self.assertEqual(set(compact), {"knowledge"})
                seen = self.read("recall", stage, "--brief", "--seen", "merge.align@1", **options)
                self.assertNotIn("knowledge", seen)
                self.assertLess(len(json.dumps(seen)), len(json.dumps(compact)))
        self.assertNotIn("knowledge", self.read("recall", "theme", **options))
        self.assertIn("isolated", self.cli("recall", "test", "--brief", isolated=True, **options).stderr)

    def test_stale_candidates_do_not_hide_valid_older_matches(self):
        self.read("record", data=self.note)
        transient = self.project / "temporary.py"
        transient.write_text("old")
        for i in range(12):
            self.read("record", data=dict(self.note, id=f"temp.{i}", files=["temporary.py"]))
        transient.write_text("changed")
        self.assertEqual(self.read("search", "align"), self.read("search", "merge.align"))

    def test_explicit_id_beats_newer_tag_matches(self):
        self.read("record", data=self.note)
        for i in range(2):
            self.read("record", data=dict(self.note, id=f"other.{i}", tags=["merge.align"]))
        self.assertEqual(self.read("search", "MERGE.ALIGN")[0]["knowledge_id"], "merge.align")

    def test_quick_can_disable_cases_or_skip_all_history(self):
        self.read("record", data=self.note)
        options = dict(script="design_experience.py", data={"tags": ["换行"], "context": {"stage": "dev"}})
        indexed = self.read("recall", "dev", "--brief", "--no-cases", **options)
        self.assertEqual(indexed, {"knowledge": self.read("search", "换行")})
        public = self.read("recall", "dev", "--brief", "--cases-only", **options)
        self.assertEqual(set(public), {"case_prompts"})
        self.assertTrue(public["case_prompts"])

    def test_stage_is_not_a_search_term(self):
        self.read("record", data=dict(self.note, tags=["dev"]))
        result = self.read("recall", "dev", "--brief", script="design_experience.py",
                           data={"tags": ["unrelated"], "context": {"stage": "dev"}})
        self.assertNotIn("knowledge", result)

    def test_unavailable_index_preserves_public_cases(self):
        self.read("record", data=self.note)
        next(self.home.rglob("knowledge.sqlite3")).write_bytes(b"broken index")
        result = self.read("recall", "dev", "--brief", script="design_experience.py",
                           data={"tags": ["文本块"], "context": {"file": "merge.py"}})
        self.assertTrue(result["case_prompts"])
        self.assertNotIn("knowledge", result)
        self.assertEqual(result["knowledge_status"], "unavailable")

    def test_damaged_index_row_does_not_discard_cases(self):
        self.read("record", data=self.note)
        path = next(self.home.rglob("knowledge.sqlite3"))
        for bad in (None, "{}", "{", "null", b"\xff", "[" * 2000 + "]" * 2000):
            with self.subTest(pins=bad), sqlite3.connect(path) as db:
                db.execute("UPDATE entries SET pins=?", (bad,))
                db.commit()
                result = self.read("recall", "dev", "--brief", script="design_experience.py",
                                   data={"tags": ["换行"], "context": {"stage": "dev"}})
                self.assertTrue(result["case_prompts"])
                self.assertNotIn("knowledge", result)
                self.assertEqual(result["knowledge_status"], "unavailable")

    def test_malformed_seen_is_rejected(self):
        for invalid in ("merge.align@1@2", " @1", "merge.align@0"):
            self.assertIn("ID@REV", self.cli("search", "align", "--seen", invalid).stderr)

    def test_seen_filtered_before_candidate_budget(self):
        self.read("record", data=self.note)
        args = ["search", "align"]
        for i in range(12):
            self.read("record", data=dict(self.note, id=f"seen.{i}"))
            args.extend(["--seen", f"seen.{i}@1"])
        self.assertEqual([row["knowledge_id"] for row in self.read(*args)], ["merge.align"])

    def test_seen_is_revision_specific_and_not_persisted(self):
        self.read("record", data=self.note)
        self.read("record", data=dict(self.note, id="merge.other"))
        args = ("search", "align", "--seen", "MERGE.ALIGN@1", "--seen", "merge.other@1")
        self.assertEqual(self.read(*args), [])
        self.assertEqual(len(self.read("search", "align")), 2)
        self.read("record", "1", data=dict(self.note, summary="新修订"))
        self.assertEqual(self.read(*args), [dict(knowledge_id="merge.align", revision=2, summary="新修订")])
        self.assertIn("ID@REV", self.cli("search", "align", "--seen", "merge.align").stderr)
        (self.project / "merge.py").write_text("new content")
        self.assertEqual(self.read(*args), [])

    def test_stage_recall_and_handoff_guard(self):
        self.read("record", data=self.note)
        query = {"tags": ["文本块"], "context": {"file": "merge.py"}}
        for stage in ("wish", "design", "dev"):
            for flags in ([], ["--brief"], ["--cases-only"]):
                result = self.read("recall", stage, *flags, script="design_experience.py", data=query)
                if flags == ["--cases-only"]:
                    self.assertNotIn("knowledge", result)
                else:
                    self.assertEqual(result["knowledge"], self.read("search", "align"))
                self.assertIn("case_prompts", result)
        sys.path.insert(0, str(SCRIPTS))
        try:
            from review_io import reject_experience
        finally:
            sys.path.pop(0)
        with self.assertRaisesRegex(ValueError, "exclude project experience"):
            reject_experience({"attachments": self.read("search", "align")})
