"""Unit tests for local sample validation and output formatting."""

import ast
import builtins
import json
import unittest
from unittest.mock import patch

if __package__:
    from .project_cli import script_path
else:
    from project_cli import script_path

with script_path():
    from design_markdown import design_index, design_parts, markdown_parts, validate_markdown
    from sample_render import render_samples


def case(**changes):
    return {
        "id": "保留原值", "input": False,
        "when": ["result = echo(input_data)"], "then": ["assert result == input_data"],
        **changes,
    }


def sample(**changes):
    return {
        "id": "练习-1", "input": "重写以下短句", "expected_output": "参考文本",
        "criteria": ["保留原意", "不增加新事实"], **changes,
    }


class SampleRenderTests(unittest.TestCase):
    def test_generated_comparison_distinguishes_nested_booleans_from_integers(self):
        expected = {"flags": [True], "名称": "样例"}
        row = dict(id="typed", input="x", when=["result = predict(input_data)"], expected_output=expected)
        text = render_samples("cases", {"cases": [row]})["test-cases.md"]
        source = next(body for _, info, body in markdown_parts(text) if info)
        # Evaluate only the assertion produced for this fixed fixture. No project
        # or user code is run and the action above is intentionally undefined.
        assertion = next(line.strip() for line in source.splitlines() if line.strip().startswith("assert "))
        expression = ast.Expression(ast.parse(assertion).body[0].test)
        code = compile(expression, "<fixture>", "eval")
        env = {"__builtins__": {}, "_case_builtins": builtins, "_case_json": json}
        for value, matches in ((True, True), (1, False), (1.0, False), (None, False)):
            result = {"名称": "样例", "flags": [value]}
            self.assertIs(eval(code, env, {"result": result}), matches)

    def test_typed_checks_do_not_shadow_the_action_or_depend_on_its_local_names(self):
        for name, value in (("type", "书"), ("str", "书"), ("int", 0), ("dict", {}), ("list", [True]),
                            ("_case_builtins", 0), ("_case_json", {"a": None})):
            row = dict(id="named", input="x", given=["_case_json = initial_state()"],
                       when=[f"{name} = resolve(input_data)"], expected_output=value)
            text = render_samples("cases", {"cases": [row]})["test-cases.md"]
            source = next(body for _, info, body in markdown_parts(text) if info)
            lines = [line.strip() for line in source.splitlines()]
            env = {"__builtins__": {}, "_case_json": None}
            env[name] = value
            for statement in lines:
                if statement.startswith("import "):
                    _, module, _, alias = statement.split()
                    self.assertNotIn(alias, env)
                    env[alias] = {"json": json, "builtins": builtins}[module]
            assertion = next(line for line in lines if line.startswith("assert "))
            self.assertTrue(eval(assertion.removeprefix("assert "), env))

    def test_cases_preserve_json_literals_and_pass_existing_gate(self):
        values = [False, 0, "", None, {}, [], {"键": [0.5, None, "```\n~~~\u2028_framework_framework_case_"]}]
        rows = [case(id=f"示例_{i}", input=value) for i, value in enumerate(values)]
        rows[0].update(given=["启用原样返回。"], then=["验证 `result is False`。"])
        result = render_samples("cases", {"cases": rows})
        self.assertEqual(set(result), {"test-cases.md"})
        text = result["test-cases.md"]
        self.assertTrue(text.endswith("\n"))
        self.assertIn("未执行", text)
        self.assertIn("启用原样返回。", text)
        parts = list(design_parts(text))
        validate_markdown(parts, require_tests=True)
        self.assertEqual(list(design_index(parts)[1]), [row["id"] for row in rows])
        literals = [line.split(" = ", 1)[1] for line in text.splitlines() if line.startswith("        input_data = ")]
        self.assertEqual([repr(ast.literal_eval(s)) for s in literals], list(map(repr, values)))

    def test_jsonl_round_trip_keeps_types_and_row_boundaries(self):
        values = [False, 0, "", None, [], {}, [1, True, {"文": "\r\n\u0085\u2028\u2029"}]]
        rows = [sample(id=f"S-{i}", input=value, expected_output=value) for i, value in enumerate(values)]
        result = render_samples("dataset", {"samples": rows})
        self.assertEqual(set(result), {"train.jsonl"})
        text = result["train.jsonl"]
        self.assertTrue(text.endswith("\n"))
        self.assertIn("文", text)
        self.assertEqual([repr(json.loads(line)) for line in text.splitlines()], list(map(repr, rows)))

    def test_markdown_pairs_by_id_without_exposing_answers_or_injecting_fences(self):
        attack = "\n```\n## 隐藏标题\n~~~\n<script>x</script>"
        rows = [sample(id="A```[链接](url)", input=attack, expected_output={"答案": attack},
                       criteria=["唯一标准" + attack]), sample(input=None, expected_output=False)]
        packet = {"samples": rows, "cases": [case()]}
        files = render_samples("both", packet, output_format="markdown")
        self.assertEqual(set(files), {"test-cases.md", "exercises.md", "answers.md"})
        self.assertTrue(all(text.endswith("\n") for text in files.values()))
        for word in ("答案", "参考文本", "判断标准", "唯一标准", "保留原意"):
            self.assertNotIn(word, files["exercises.md"])
        for name, expected in (
            ("exercises.md", [attack, None]),
            ("answers.md", [{"答案": attack}, "1. 唯一标准" + attack, False]),
        ):
            parts = list(markdown_parts(files[name]))
            headings = [body for _, info, body in parts if not info and body.startswith("## ")]
            self.assertEqual(len(headings), len(rows))
            for heading, row in zip(headings, rows):
                self.assertIn(row["id"], heading)
            blocks = [json.loads(body) if info == ["json"] else body for _, info, body in parts if info]
            self.assertEqual(blocks, expected)

    def test_workbook_renders_plain_text_and_numbered_criteria(self):
        row = sample(input="改写 `清晨`。\n保持原意。", expected_output="早上")
        result = render_samples("dataset", {"samples": [row]}, output_format="markdown")
        self.assertIn("```text\n改写 `清晨`。\n保持原意。\n```", result["exercises.md"])
        self.assertIn("### 参考答案\n\n早上\n", result["answers.md"])
        self.assertIn("1. 保留原意\n2. 不增加新事实", result["answers.md"])
        row = sample(id="01", input="仓库有十本书。如何分装？<b>提示</b> [查看](url)")
        question = render_samples("dataset", {"samples": [row]}, output_format="markdown")["exercises.md"]
        self.assertIn("## 第 01 题\n\n仓库有十本书。如何分装？", question)
        for token in ("### 输入", "```", "<b>", "[查看](url)"):
            self.assertNotIn(token, question)

    def test_rejects_wrong_groups_and_fields(self):
        for kind, packet in (
            ("invalid", {}), ("cases", None), ("dataset", []), ("dataset", {}),
            ("cases", {"samples": [sample()]}), ("both", {"cases": [case()]}),
            ("dataset", {"samples": [sample()], "cases": [case()]}),
            ("cases", {"cases": [], "extra": True}), ("both", {"samples": [], "cases": [case()]}),
        ):
            with self.subTest(kind=kind, packet=packet), self.assertRaises(ValueError):
                render_samples(kind, packet)
        with self.assertRaises(ValueError):
            render_samples("dataset", {"samples": [sample()]}, output_format="csv")
        for kind, group, row in (("cases", "cases", case()), ("dataset", "samples", sample())):
            missing = [{k: v for k, v in row.items() if k != omit} for omit in row]
            for invalid in ([], None, row, [False], [row | {"extra": 1}], *([item] for item in missing)):
                with self.subTest(group=group, invalid=invalid), self.assertRaises(ValueError):
                    render_samples(kind, {group: invalid})

    def test_rejects_invalid_steps_and_unreachable_checks(self):
        for changes in (
            {"id": "two words"}, {"id": "class"}, {"id": 1}, {"given": "prepare()"},
            {"given": ["return"]}, {"given": ["x = 1; y = 2"]}, {"when": []}, {"when": [1]},
            {"when": ["pass"]}, {"when": ["..."]}, {"when": ["if False: run()"]},
            {"when": ["run()", "return"]}, {"when": ["run(", "value)"]},
            {"when": ["run()\nthen:"]}, {"given": ["x = 1\u2028```"]}, {"when": ["~~~"]},
            {"then": []}, {"then": [" "]}, {"then": ["通过。"]}, {"then": ["验证。"]},
            {"then": ["assert True"]}, {"then": ["assert result or True"]},
            {"then": ["验证 `False`。"]}, {"then": ["assert result", "assert 1 == 1"]},
            {"then": ["验证 True"]}, {"then": ["验证 1 == 1。"]}, {"then": ["验证..."]},
        ):
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                render_samples("cases", {"cases": [case(**changes)]})

    def test_rejects_invalid_sample_metadata(self):
        for changes in (
            {"id": ""}, {"id": "one\ntwo"}, {"id": False}, {"criteria": []},
            {"criteria": "说明"}, {"criteria": ["准确", "  "]}, {"criteria": [None]},
        ):
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                render_samples("dataset", {"samples": [sample(**changes)]})

    def test_rejects_non_json_values_even_in_markdown(self):
        for value in (float("nan"), float("inf"), -float("inf"), {1: "x"}, (1, 2), "\ud800"):
            with self.subTest(value=value):
                with self.assertRaises(ValueError):
                    render_samples("cases", {"cases": [case(input=[value])]})
                for fmt in ("jsonl", "markdown"):
                    with self.assertRaises(ValueError):
                        render_samples("dataset", {"samples": [sample(expected_output={"x": value})]},
                                       output_format=fmt)

    def test_rejects_duplicate_ids_samples_and_overlap_in_any_order(self):
        first = [{"a": 1, "b": 2}]
        reordered = [{"b": 2, "a": 1}]
        for kind, packet in (
            ("cases", {"cases": [case(), case(input=2)]}),
            ("dataset", {"samples": [sample(), sample(input=2)]}),
            ("both", {"cases": [case()], "samples": [sample(id=case()["id"])]}),
            ("dataset", {"samples": [sample(), sample(id="S2")]}),
            ("dataset", {"samples": [sample(input=first), sample(id="S2", input=reordered, expected_output=5)]}),
            ("both", {"samples": [sample(input=first)], "cases": [case(input=reordered)]}),
        ):
            with self.subTest(kind=kind, packet=packet), self.assertRaises(ValueError):
                render_samples(kind, packet)
        rows = [case(), case(id="另一状态", given=["state = 'ready'"])]
        files = render_samples("both", {"samples": [sample(input=0)], "cases": rows})
        self.assertEqual(set(files), {"test-cases.md", "train.jsonl"})

    def test_does_not_execute_examples_or_echo_failed_statements(self):
        with patch("os.remove") as remove:
            render_samples("cases", {"cases": [case(when=["os.remove(input_data)"])]})
            remove.assert_not_called()
        with self.assertRaises(ValueError) as caught:
            render_samples("cases", {"cases": [case(when=["os.remove('private-value'"])]})
        self.assertNotIn("private-value", str(caught.exception))


if __name__ == "__main__":
    unittest.main()
