"""Exercise the packaged generation commands on a project with no design or intake."""

from concurrent.futures import ThreadPoolExecutor
import json
import os
from pathlib import Path
import sys
import unittest

if __package__:
    from .project_cli import ProjectCliTests, SKILLS, run_script, temp_root
else:
    from project_cli import ProjectCliTests, SKILLS, run_script, temp_root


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


class CustomCases(ProjectCliTests):
    case = {"id": "favorite_once", "name": "重复收藏", "input": {"word": "茶", "flag": True},
            "given": [], "when": ["add(input_data)", "add(input_data)"],
            "then": ["assert count(input_data) == 1"]}

    def custom(self, *args, **kwargs):
        return self.invoke_json("custom_cases.py", *args, **kwargs)

    def test_temporary_preview_and_reads_never_create_state_or_execute_steps(self):
        # ProjectCliTests checks that neither project acquired any files after each invocation.
        case = dict(self.case, when=["open('unexpected', 'w').close()"])
        self.assertEqual(self.custom("prepare", value=case), {"status": "prepared", "case": case})
        self.assertEqual(self.custom("save", "--no-save", value=case), {"status": "preview", "case": case})
        self.assertEqual(self.custom("list"), {"status": "listed", "cases": []})
        self.custom("show", case["id"], error="no matching")
        self.assertFalse(self.home.exists())

    def test_rejects_invalid_data_before_saving(self):
        for changes, error in (({"id": "bad-id"}, "valid test name"), ({"id": None}, "single-line"),
                               ({"id": ""}, "single-line"), ({"name": "a\nb"}, "single-line"),
                               ({"when": ["pass"]}, "reachable"), ({"then": ["assert True"]}, "nontrivial"),
                               ({"command": "run"}, "unexpected"), ({"input": float("inf")}, "finite")):
            with self.subTest(changes=changes):
                self.custom("save", value=dict(self.case, **changes), error=error)
        self.invoke("custom_cases.py", "--project", self.project, "save",
                    content='{"id":"a","id":"b"}', error="duplicate key")
        self.assertFalse(self.home.exists())

    def test_save_roundtrip_is_project_local_and_idempotent_with_typed_data(self):
        case = dict(self.case, when=["n = count(input_data)"], expected_output=1)
        del case["then"]
        self.assertEqual(self.custom("save", value=case), {"status": "saved", "case": case})
        self.assertEqual(self.custom("save", value=case)["status"], "unchanged")
        for change in ({"input": {"word": "茶", "flag": 1}}, {"expected_output": 1.0}, {"name": "改名"}):
            self.custom("save", value=dict(case, **change), error="different content")
        for selector in (case["id"], case["name"]):
            self.assertEqual(self.custom("show", selector), {"status": "found", "case": case})
        self.assertEqual(self.custom("list", project=self.other)["cases"], [])
        self.custom("show", case["id"], project=self.other, error="no matching")
        self.assertEqual(self.custom("save", value=self.case, project=self.other)["status"], "saved")

    def test_list_has_labels_only_and_ambiguous_names_never_select_a_case(self):
        other = dict(self.case, id="add_twice")
        clash = dict(self.case, id="clash", name=self.case["id"])
        for case in (self.case, other, clash):
            self.custom("save", value=case)
        expected = [{"id": case["id"], "name": case["name"]} for case in (other, clash, self.case)]
        self.assertEqual(self.custom("list")["cases"], expected)
        self.custom("show", self.case["name"], error="add_twice, favorite_once")
        self.custom("show", self.case["id"], error="clash, favorite_once")
        self.assertEqual(self.custom("show", "--id", self.case["id"])["case"], self.case)
        self.custom("show", "--id", self.case["name"], error="no matching")
        self.assertEqual(self.custom("show", "--name=favorite_once")["case"], clash)

    single = {"id": "checked", "name": "核对结果", "input": {"word": "茶"},
              "when": ["result = open('unexpected', 'w')"], "expected_output": {"ok": [True], "n": 1}}

    def run_case(self, *args, value=None, code=0):
        result = run_script("custom_cases.py", "--project", self.project, "run", *args, cwd=self.other,
                            input=json.dumps(value) if value is not None else "", encoding="utf-8",
                            env=dict(os.environ, CODEX_HOME=str(self.home)), timeout=10)
        self.assertEqual(result.returncode, code, result.stderr)
        self.assertEqual(result.stderr, "")
        return json.loads(result.stdout)

    def test_run_inline_and_saved_pass_only_input_to_the_current_project_runner(self):
        program = ("import json, sys; from pathlib import Path; "
                   "assert Path.cwd() == Path(sys.argv[1]) and sys.argv[2:] == ['two words', '{input}', '--', '-q']; "
                   "assert json.load(sys.stdin) == {'word':'茶'}; "
                   "print(json.dumps({'n':1,'ok':[True]}))")
        runner = ("--runner", sys.executable, "-c", program, self.project, "two words", "{input}", "--", "-q")
        expected = {k: v for k, v in self.single.items() if k != "when"}
        expected.update(status="passed", actual_output=self.single["expected_output"])
        self.assertEqual(self.run_case(*runner, value=self.single), expected)
        self.assertFalse(self.home.exists())
        self.custom("save", value=self.single)
        self.assertEqual(self.run_case(self.single["name"], *runner), expected)
        self.assertEqual(self.run_case(self.single["id"], "--id", *runner), expected)
        self.assertEqual(self.custom("show", self.single["id"])["case"], self.single)

    def test_run_reports_typed_differences_and_blocks_bad_output_without_echoing_logs(self):
        for output in ('{"ok":[1],"n":1}', '{"ok":[true],"n":1.0}'):
            with self.subTest(output=output):
                run = self.run_case("--runner", sys.executable, "-c", f"print({output!r})", value=self.single, code=1)
                self.assertEqual(run["status"], "failed")
                self.assertEqual(json.dumps(run["expected_output"]), json.dumps(self.single["expected_output"]))
                self.assertEqual(json.dumps(run["actual_output"]), json.dumps(json.loads(output)))
        for program in ("print('private log')", "print('true false')", "print('NaN')",
                        """print('{"x":1,"x":2}')""", "raise SystemExit('private log')"):
            with self.subTest(program=program):
                run = self.run_case("--runner", sys.executable, "-c", program, value=self.single, code=2)
                self.assertEqual(run["status"], "blocked")
                self.assertNotIn("actual_output", run)
                self.assertNotIn("private log", str(run))
        missing = self.run_case("--runner", self.project / "missing", value=self.single, code=2)
        self.assertEqual(missing["status"], "blocked")

    def test_run_does_not_start_without_an_unambiguous_structured_case_and_explicit_runner(self):
        runner = ("--runner", sys.executable, "-c", "open('unexpected', 'w').close()")
        self.custom("run", error="verified --runner")
        self.custom("run", *runner, error="one case on stdin")
        self.custom("run", "--no-save", *runner, value=self.single, error="disables execution")
        self.custom("run", *runner, "--no-save", value=self.single, error="disables execution")
        for case in (dict(self.single, given=["prepare(input_data)"]),
                     dict(self.single, when=["begin()", "result = finish()"]),
                     dict(self.case, when=["add(input_data)"], then=["验证收藏数量增加"])):
            self.custom("run", *runner, value=case, error="verify each step")
        self.assertFalse(self.home.exists())
        for key in ("tea", "coffee"):
            self.custom("save", value=dict(self.single, id=key))
        self.custom("run", self.single["name"], *runner, error="coffee, tea")
        self.custom("run", "missing", *runner, error="no matching")

    def test_omitted_id_is_temporary_until_save_and_reuses_matching_content(self):
        case = {"name": "回显", "input": 1, "when": ["value = echo(input_data)"], "expected_output": 1}
        self.assertEqual(self.custom("prepare", value=case)["case"], case)
        run = self.run_case("--runner", sys.executable, "-c", "import sys; print(sys.stdin.read())", value=case)
        self.assertEqual(run["status"], "passed")
        self.assertIsNone(run["id"])
        self.assertEqual(self.custom("save", "--no-save", value=case)["case"]["id"], "T001")
        self.assertFalse(self.home.exists())

        explicit = dict(case, id="T001", name="指定编号")
        self.custom("save", value=explicit)
        self.assertEqual(self.custom("save", value=dict(case, name=explicit["name"])),
                         {"status": "unchanged", "case": explicit})
        saved = self.custom("save", value=case)
        self.assertEqual(saved, {"status": "saved", "case": dict(case, id="T002")})
        self.assertEqual(self.custom("save", value=case), dict(saved, status="unchanged"))
        self.assertEqual(self.custom("save", value=dict(case, input=True))["case"]["id"], "T003")
        self.assertEqual(self.custom("show", "T001")["case"], explicit)
        self.assertEqual(self.custom("show", "T002")["case"], saved["case"])

    def test_concurrent_automatic_ids_are_unique_and_retry_the_same_case_only_once(self):
        cases = [dict(name="同名", input=i, when=["n = echo(input_data)"], expected_output=i) for i in range(4)]
        with ThreadPoolExecutor(max_workers=4) as pool:
            results = list(pool.map(lambda case: self.custom("save", value=case), cases * 2))
        self.assertEqual(sorted(row["status"] for row in results), ["saved"] * 4 + ["unchanged"] * 4)
        ids = [item["id"] for item in self.custom("list")["cases"]]
        self.assertEqual(ids, ["T001", "T002", "T003", "T004"])
        stored = {key: self.custom("show", key)["case"] for key in ids}
        for case, result in zip(cases * 2, results, strict=True):
            key = result["case"]["id"]
            self.assertEqual(stored[key], dict(case, id=key))

    def test_option_like_names_can_be_selected_for_show_and_run_without_guessing(self):
        case = {"name": "--smoke", "input": 1, "when": ["value = echo(input_data)"], "expected_output": 1}
        runner = ("--runner", sys.executable, "-c", "import sys; print(sys.stdin.read())")
        self.custom("save", value=case)
        self.assertEqual(self.custom("show", "--name=--smoke")["case"], dict(case, id="T001"))
        self.assertEqual(self.run_case("--name=--smoke", *runner)["id"], "T001")
        self.custom("save", value=dict(case, input=2))
        self.custom("show", "--name=--smoke", error="T001, T002")
        self.custom("run", "--name=--smoke", *runner, error="T001, T002")
        self.assertEqual(self.run_case("--id", "T001", *runner)["status"], "passed")

        literal = self.custom("save", value=dict(case, name="--"))["case"]
        self.assertEqual(self.custom("show", "--name=--")["case"], literal)
        program = "import sys; assert sys.argv[1:] == ['--', '--name=--']; print(sys.stdin.read())"
        run = self.run_case("--name=--", "--runner", sys.executable, "-c", program, "--", "--name=--")
        self.assertEqual(run["id"], literal["id"])
