"""Exercise the offline training deck from outside the plugin."""
import json
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest


SKILL = Path(__file__).resolve().parents[1] / "plugins/software-development-framework/skills/train"
STAGES = ("wish", "design", "dev")


class TrainingCasesTests(unittest.TestCase):
    def setUp(self):
        root = TemporaryDirectory()
        self.addCleanup(root.cleanup)
        self.root = Path(root.name)

    def run_cli(self, *args, error=False, **env):
        result = subprocess.run(
            [sys.executable, "-B", SKILL / "scripts/cases.py", *args],
            cwd=self.root, env={**os.environ, "CODEX_HOME": str(self.root / "home"), **env},
            capture_output=True, text=True, timeout=10,
        )
        self.assertEqual(list(self.root.iterdir()), [])
        if error:
            self.assertEqual(result.returncode, 2, result.stderr)
            self.assertFalse(result.stdout)
            return
        self.assertEqual(result.returncode, 0, result.stderr)
        return json.loads(result.stdout)

    def test_previous_merge_case_id_opens_the_corrected_bug(self):
        current = self.run_cli("show", "design-4dd50ea8d48b")
        self.assertEqual(self.run_cli("show", "design-dd8f0cbd4f19"), current)
        self.assertIn("复现并修复", current["prompt"])
        self.assertNotIn("design-dd8f0cbd4f19", self.run_cli("list"))

    def test_catalog_and_stage_filters_cover_same_scenarios(self):
        catalog = self.run_cli("list")
        core = json.loads((SKILL / "assets/cases.json").read_text(encoding="utf-8"))
        self.assertGreaterEqual(len(core), 24)
        filtered = {}
        scenarios = {}
        for stage in STAGES:
            rows = self.run_cli("list", stage)
            self.assertTrue(rows)
            for key, title in rows.items():
                if key not in core:
                    self.assertRegex(key, rf"^{stage}-[0-9a-f]{{12}}$")
                    self.assertEqual(self.run_cli("show", key)["stage"], stage)
                    continue
                self.assertRegex(key, rf"^{stage}-[0-9]{{2}}$")
                self.assertIsInstance(title, str)
                number = key.split("-")[1]
                self.assertEqual(scenarios.setdefault(number, title), title)
            filtered.update(rows)
        self.assertEqual(filtered, catalog)
        self.assertEqual(len(scenarios) * len(STAGES), len(core))

    def test_each_round_exposes_one_prompt_and_no_answer_or_feedback(self):
        cases = json.loads((SKILL / "assets/cases.json").read_text(encoding="utf-8"))
        notes = json.loads((SKILL / "references/case-notes.json").read_text(encoding="utf-8"))
        self.assertEqual(cases.keys(), notes.keys())
        seen = set()
        for key, row in cases.items():
            self.assertEqual(set(row), {"title", "tags", "prompt", "variant", "exception"})
            self.assertTrue(1 <= len(set(row["tags"])) <= 2)
            self.assertNotIn("*", row["tags"])
            for kind in ("prompt", "variant", "exception"):
                with self.subTest(key=key, kind=kind):
                    args = [] if kind == "prompt" else [kind]
                    output = self.run_cli("show", key, *args)
                    self.assertEqual(output, {"id": key, "stage": key.split("-")[0],
                                             "tags": row["tags"], "round": kind, "prompt": row[kind]})
                    self.assertTrue(row[kind].strip())
                    self.assertNotIn(row[kind], seen)
                    seen.add(row[kind])
            self.assertEqual(set(notes[key]), {"suggest", "ask", "avoid"})
            self.assertTrue(all(text.strip() for text in notes[key].values()))
            self.assertEqual(self.run_cli("notes", key), {"id": key, "discussion": notes[key]})

    def test_invalid_input_and_reviewers_receive_no_cases(self):
        for args in (("show", "../cases"), ("show", "wish-00"), ("show", "wish-01", "notes"),
                     ("notes", "dev-99"), ("list", "review"), ("record", "wish-01")):
            self.run_cli(*args, error=True)
        for args in (("list",), ("show", "wish-01"), ("notes", "dev-01")):
            self.run_cli(*args, error=True, SDF_ISOLATED_REVIEW="1")
