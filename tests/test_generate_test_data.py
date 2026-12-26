"""Exercise the packaged generation commands on a project with no design or intake."""

import json
import os
from pathlib import Path
import unittest

if __package__:
    from .project_cli import SKILLS, run_script, temp_root
else:
    from project_cli import SKILLS, run_script, temp_root


SCRIPT = "generate_test_data.py"
CASES = {"id": "reject", "fields": ["qty", "note"], "inputs": [[0, None], [6, "零"]],
         "when": ["allowed = borrow(input_data)"], "then": ["assert allowed is False"]}
SAMPLES = {"id": "Q", "fields": ["qty", "note"], "inputs": [[1, "借阅"], [5, None]],
           "expected_output": True, "criteria": ["借阅数量在 1 到 5 之间，含端点。"]}


class GenerateTestData(unittest.TestCase):
    def setUp(self):
        self.root = temp_root(self)
        self.project = self.root / "clean"
        self.project.mkdir()

    def generate(self, packet, *args, error=False):
        data = packet if isinstance(packet, str) else json.dumps(packet, ensure_ascii=False)
        result = run_script(SCRIPT, "--project", self.project, *args, cwd=self.root, input=data,
                            env=dict(os.environ, CODEX_HOME=str(self.root / "home")), encoding="utf-8")
        self.assertFalse((self.root / "home").exists())
        if error:
            self.assertNotEqual(result.returncode, 0)
            self.assertNotIn("Traceback", result.stderr)
            self.assertFalse(result.stdout)
            return result.stderr
        self.assertEqual(result.returncode, 0, result.stderr)
        return json.loads(result.stdout)

    def test_only_requested_files_with_typed_batch_inputs_and_real_syntax_gate(self):
        packet = {"cases": [CASES], "samples": [SAMPLES]}
        args = ("--kind", "both", "--case-count", "2", "--sample-count", "2")
        preview = self.generate(packet, *args, "--no-save")
        self.assertEqual(preview["counts"], {"cases": 2, "samples": 2})
        self.assertFalse(list(self.project.iterdir()))
        result = self.generate(packet, *args, "--out", "outputs/借书")
        self.assertEqual(result["status"], "saved")
        self.assertEqual(set(result["files"]), {"outputs/借书/test-cases.md", "outputs/借书/train.jsonl"})
        for name in result["files"]:
            self.assertEqual((self.project / name).read_text(), preview["files"][Path(name).name])
        markdown = self.project / "outputs/借书/test-cases.md"
        lint = run_script("check_design_syntax.py", "--require-tests", markdown, text=True)
        self.assertEqual(lint.returncode, 0, lint.stderr)
        self.assertIn("test reject_2:", markdown.read_text())
        self.assertIn("'qty': 6, 'note': '零'", markdown.read_text())
        rows = [json.loads(row) for row in preview["files"]["train.jsonl"].splitlines()]
        self.assertEqual([r["input"] for r in rows], [{"qty": 1, "note": "借阅"}, {"qty": 5, "note": None}])
        self.assertTrue(all(r["expected_output"] is True and r["criteria"] == SAMPLES["criteria"] for r in rows))
        self.assertEqual([r["id"] for r in rows], ["Q_1", "Q_2"])

    def test_exercises_are_separate_and_tests_can_be_requested_alone(self):
        packet = {"samples": [{"id": "Q", "inputs": ["2+2", "1+3"],
                               "expected_output": "四", "criteria": ["独立得分点"]}]}
        result = self.generate(packet, "--kind", "dataset", "--format", "markdown", "--out", "practice")
        self.assertEqual(set(result["files"]), {"practice/exercises.md", "practice/answers.md"})
        book = (self.project / "practice/exercises.md").read_text()
        key = (self.project / "practice/answers.md").read_text()
        for part in ["四", "独立得分点"]:
            self.assertIn(part, key)
            self.assertNotIn(part, book)
        for item in ["Q_1", "Q_2"]:
            self.assertIn(item, book)
            self.assertIn(item, key)
        test = self.generate({"cases": [CASES]}, "--kind", "cases")
        self.assertEqual(set(test["files"]), {"test-cases.md"})

    def test_invalid_batches_are_rejected_before_writes(self):
        for bad in (dict(SAMPLES, fields=["x", "x"]), dict(SAMPLES, fields=["a"]),
                    dict(SAMPLES, inputs=[[]]), dict(SAMPLES, inputs=[]),
                    dict(SAMPLES, input={}), dict(SAMPLES, inputs=[[6, "零"]])):
            with self.subTest(bad=bad):
                self.generate({"cases": [CASES], "samples": [bad]}, "--kind", "both", "--out", "bad", error=True)
        for bad in ('{"cases":[],"cases":[]}', '{"cases":null}', 'null', '{"samples": []}'):
            self.generate(bad, "--kind", "cases", "--out", "bad", error=True)
        for flags in (("--case-count", "1"), ("--sample-count", "3"), ("--no-save",), ("--case-count", "-2")):
            self.generate({"cases": [CASES]}, "--kind", "cases", *flags, "--out", "bad", error=True)
        self.assertEqual(list(self.project.iterdir()), [])

    def test_typed_results_survive_expansion_for_tests_and_samples(self):
        batch = dict(id="pack", fields=["pieces", "fragile"], inputs=[[4, True], [12, False]],
                     when=["allowed = can_pack(input_data)"], expected_output=True)
        cases = {"cases": [batch]}
        tests = self.generate(cases, "--kind", "cases", "--format", "jsonl")["files"]
        self.assertEqual(set(tests), {"test-cases.jsonl"})
        rows = [json.loads(line) for line in tests["test-cases.jsonl"].splitlines()]
        self.assertEqual(len(rows), 2)
        self.assertTrue(all(item["expected_output"] is True for item in rows))
        self.assertIs(rows[1]["input"]["fragile"], False)
        markdown = self.generate(cases, "--kind", "cases")["files"]["test-cases.md"]
        self.assertEqual(markdown.count("assert allowed is True"), 2)
        both = self.generate(dict(cases, samples=[SAMPLES]), "--kind", "both", "--format", "jsonl")
        self.assertEqual(set(both["files"]), {"test-cases.jsonl", "train.jsonl"})
        for bad in (dict(batch, when=["check(input_data)"]), dict(batch, then=["assert allowed is False"])):
            self.generate({"cases": [bad]}, "--kind", "cases", "--format", "jsonl", error=True)

    def test_never_replaces_files_or_writes_outside_project(self):
        saved = self.project / "previous"
        saved.mkdir()
        (saved / "train.jsonl").write_text("user data")
        (self.project / "link").symlink_to(self.root, target_is_directory=True)
        for dest in ("previous", "../escape", "link/escape", ".git/escape", str(self.root / "escape")):
            with self.subTest(dest=dest):
                self.generate({"samples": [SAMPLES]}, "--kind", "dataset", "--out", dest, error=True)
        self.assertFalse((self.root / "escape").exists())
        self.assertFalse((self.project / ".git").exists())
        self.assertEqual((saved / "train.jsonl").read_text(), "user data")

    def test_explicit_pairing_honors_a_two_value_domain_and_rejects_misalignment(self):
        def packet(first, second):
            return {
                "cases": [dict(id=f"T{i}", input=x, when=["result = toggle(input_data)"],
                               expected_output=not x) for i, x in enumerate((False, True))],
                "samples": [dict(id=f"Q{i}", input=x, expected_output=not x,
                                 criteria=["布尔值取反"]) for i, x in enumerate((first, second))],
            }
        flags = ("--kind", "both", "--format", "jsonl")
        data = packet(False, True)
        self.generate(data, *flags, error=True)
        paired = self.generate(data, *flags, "--paired")
        self.assertEqual(paired["counts"], {"cases": 2, "samples": 2})
        wrong_answer = packet(False, True)
        wrong_answer["samples"][0]["expected_output"] = 1
        missing = packet(False, True)
        missing["cases"].pop()
        for bad in (packet(True, False), packet(0, True), wrong_answer, missing):
            self.generate(bad, *flags, "--paired", "--out", "invalid", error=True)
        self.assertEqual(list(self.project.iterdir()), [])

    def test_skill_example_is_runnable_as_written(self):
        guide = (SKILLS / "test-data/references/generate.md").read_text()
        result = self.generate(guide.split("<<'JSON'\n")[1].split("\nJSON\n")[0], "--kind", "both",
                               "--case-count", "2", "--sample-count", "2", "--no-save")
        self.assertEqual(result["counts"], {"cases": 2, "samples": 2})
        self.assertEqual(set(result["files"]), {"test-cases.md", "train.jsonl"})
