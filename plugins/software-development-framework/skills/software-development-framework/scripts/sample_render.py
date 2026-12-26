"""Validate generated practice data and render local documents without running examples."""

import ast
from html import escape
import json
import keyword
import math
import re
import warnings

from design_pseudocode import normalize_line, validate_pseudocode
from design_tests import concrete_assertion
from review_io import nonempty


GROUPS = {"cases": ("cases",), "dataset": ("samples",), "both": ("cases", "samples")}
FIELDS = {
    "cases": {"id", "input", "when", "then"},
    "samples": {"id", "input", "expected_output", "criteria"},
}
# Keep JSONL single-line even for readers that use str.splitlines().
LINE_BREAKS = {code: f"\\u{code:04x}" for code in (0x85, 0x2028, 0x2029)}


def _json_value(value):
    """Reject non-JSON values, including keys and tuples silently coerced by dumps."""
    if type(value) is dict:
        return all(type(k) is str and _json_value(k) and _json_value(v) for k, v in value.items())
    if type(value) is list:
        return all(_json_value(item) for item in value)
    if type(value) is str:
        return not re.search(r"[\ud800-\udfff]", value)
    if type(value) is float:
        return math.isfinite(value)
    return value is None or type(value) in (int, bool)


def _single_line(value):
    return nonempty(value) and "\x00" not in value and value.splitlines() == [value]


def _assertion(step, statement):
    # The shared checker treats unquoted 验证 as prose. Catch literal conditions
    # there too, without requiring a Chinese sentence to parse as Python.
    if step.startswith("验证") and "`" not in step:
        condition = step[2:].strip().rstrip("。.")
        try:
            statement = ast.Assert(test=ast.parse(condition, mode="eval").body)
        except SyntaxError:
            if not any(char.isalnum() for char in condition):
                return False
    return concrete_assertion(statement, guarded=False)


def _check_steps(steps, phase, location):
    if not isinstance(steps, list) or (not steps and phase != "given"):
        raise ValueError(f"{location}.{phase} needs a list of pseudocode statements")
    for step in steps:
        if not _single_line(step) or "```" in step or "~~~" in step:
            raise ValueError(f"{location}.{phase} needs single lines without code fences")
        step = step.strip()
        try:
            statements = ast.parse(normalize_line(step)).body
            if len(statements) != 1:
                raise SyntaxError()
            if phase == "then" and not _assertion(step, statements[0]):
                raise ValueError(f"{location}.then needs a nontrivial assert or 验证 on each line")
        except SyntaxError:
            raise ValueError(f"{location}.{phase} needs one complete statement per line") from None


def _check_record(row, group, location):
    required = FIELDS[group]
    if group == "cases" and isinstance(row, dict) and "expected_output" in row:
        required = required - {"then"} | {"expected_output"}
    allowed = required | {"given"} if group == "cases" else required
    if not isinstance(row, dict) or row.keys() - allowed:
        raise ValueError(f"{location} must be an object without unexpected fields")
    if missing := required - row.keys():
        raise ValueError(f"{location} missing fields: " + ", ".join(sorted(missing)))
    if not _single_line(row["id"]):
        raise ValueError(f"{location}.id needs a single-line name")
    if group == "samples":
        _check_criteria(row["criteria"], location)
        return
    if not row["id"].isidentifier() or keyword.iskeyword(row["id"]):
        raise ValueError(f"{location}.id needs a valid test name")
    for phase in ("given", "when", "then"):
        if phase in row:
            _check_steps(row[phase], phase, location)


def _check_criteria(criteria, location):
    if not isinstance(criteria, list) or not criteria or not all(map(nonempty, criteria)):
        raise ValueError(f"{location}.criteria needs a non-empty list of non-blank strings")


def _key(value):
    return json.dumps(value, sort_keys=True, allow_nan=False, ensure_ascii=False)


def _check_pairs(cases, samples):
    if not cases or len(cases) != len(samples):
        raise ValueError("paired output needs equal numbers of test cases and samples")
    for index, (case, sample) in enumerate(zip(cases, samples, strict=True)):
        for field in ("input", "expected_output"):
            if field in case and _key(case[field]) != _key(sample[field]):
                raise ValueError(f"samples[{index}] has a different {field} than its paired test case")


def _check_inputs(cases, samples, paired):
    # Distinct initial states can justify reusing a test input. Training rows
    # must be distinct from each other and, unless paired, from test inputs.
    if paired:
        _check_pairs(cases, samples)
    seen = set() if paired or not samples else {_key(row["input"]) for row in cases}
    for index, row in enumerate(samples):
        key = _key(row["input"])
        if key in seen:
            raise ValueError(f"samples[{index}] has a duplicate input or overlaps a test case")
        seen.add(key)


def _validate(kind, packet, paired):
    if not isinstance(kind, str) or kind not in GROUPS:
        raise ValueError("kind must be cases, dataset or both")
    if not isinstance(packet, dict) or packet.keys() != set(GROUPS[kind]):
        raise ValueError("expected exactly these fields: " + ", ".join(GROUPS[kind]))
    if not _json_value(packet):
        raise ValueError("expected JSON data with finite numbers and valid Unicode strings")

    ids = set()
    for group in GROUPS[kind]:
        rows = packet[group]
        if not isinstance(rows, list) or not rows:
            raise ValueError(f"{group} needs a non-empty list")
        for index, row in enumerate(rows):
            location = f"{group}[{index}]"
            _check_record(row, group, location)
            if row["id"] in ids:
                raise ValueError(f"{location} has a duplicate id")
            ids.add(row["id"])
    _check_inputs(packet.get("cases", []), packet.get("samples", []), paired)


def _delimiter(text, minimum):
    """Choose a Markdown delimiter longer than every backtick run in the data."""
    longest = max((len(run[0]) for run in re.finditer("`+", text)), default=0)
    return "`" * max(minimum, longest + 1)


def _heading(row):
    text = row["id"]
    ticks = _delimiter(text, 1)
    return f"## {ticks} {text} {ticks}\n"


def _literal(value):
    # The shared pseudocode gate reserves these names even in string literals.
    return re.sub(r"_(?=framework_)", r"\\x5f", repr(value))


def _result_name(case, index):
    action = ast.parse(normalize_line(case["when"][-1].strip())).body[0]
    if not (isinstance(action, ast.Assign) and len(action.targets) == 1
            and isinstance(action.targets[0], ast.Name)):
        raise ValueError(f"cases[{index}] with expected_output needs a final assignment such as result = check(input_data)")
    return action.targets[0].id


def _alias(module, names, given):
    alias = f"_case_{module}"
    while alias in names:
        alias += "_"
    given.append(f"import {module} as {alias}")
    return alias


def _steps(case, index):
    if "then" in case:
        return case
    # A typed expectation has one source of truth in both output formats.
    name = _result_name(case, index)
    expected = case["expected_output"]
    if expected is None or isinstance(expected, bool):
        return dict(case, then=[f"assert {name} is {expected}"])
    given = list(case.get("given", []))
    names = set(re.findall(r"\w+", "\n".join(given + case["when"]))) | {name}
    builtin = _alias("builtins", names, given)
    guard = f"{builtin}.type({name}) is {builtin}.{type(expected).__name__}"
    if isinstance(expected, (dict, list)):
        # Unlike container equality, JSON distinguishes nested true, 1 and 1.0.
        encoder = _alias("json", names, given)
        actual = f"{encoder}.dumps({name}, sort_keys=True, allow_nan=False, ensure_ascii=False)"
        check = f"{actual} == {_literal(_key(expected))}"
    else:
        check = f"{name} == {_literal(expected)}"
    return dict(case, given=given, then=[f"assert {guard} and {check}"])


def _test_cases(cases, as_jsonl):
    parts = ["# 测试用例\n\n仅生成伪代码，尚未执行。\n"]
    for index, row in enumerate(cases):
        case = _steps(row, index)
        lines = [f"test {case['id']}:", "    given:", f"        input_data = {_literal(case['input'])}"]
        for phase in ("given", "when", "then"):
            if phase != "given":
                lines.append(f"    {phase}:")
            lines.extend(f"        {step.strip()}" for step in case.get(phase, []))
        source = "\n".join(lines)
        try:
            names, _ = validate_pseudocode(source)
        except (SyntaxError, ValueError):
            raise ValueError(f"cases[{index}] needs valid pseudocode with a reachable action and assertion") from None
        if list(names) != [case["id"]]:
            raise ValueError(f"cases[{index}].id must match the parsed test name")
        if not as_jsonl:
            parts.extend((_heading(case), f"```pseudocode\n{source}\n```\n"))
    return _jsonl(cases) if as_jsonl else "\n".join(parts)


def _json(value, *, indent=None):
    return json.dumps(value, ensure_ascii=False, allow_nan=False, indent=indent).translate(LINE_BREAKS)


def _jsonl(rows):
    return "".join(_json(row) + "\n" for row in rows)


def _prose(text):
    """Keep ordinary questions wrappable without treating their content as markup."""
    safe = re.sub(r"([\\`*_\[\]#|~])", r"\\\1", escape(text, quote=False))
    return re.sub(r"^([+-]|\d+[.)])", lambda m: m[0][:-1] + "\\" + m[0][-1], safe)


def _field(title, value):
    if _single_line(value) and value == value.strip():
        label = "" if title == "输入" else f"### {title}\n\n"
        return f"{label}{_prose(value)}\n"
    if nonempty(value) and "\x00" not in value:
        text, language = value, "text"
    else:
        text, language = _json(value, indent=2), "json"
    ticks = _delimiter(text, 3)
    return f"### {title}\n\n{ticks}{language}\n{text}\n{ticks}\n"


def _workbook(samples):
    exercises, answers = ["# 练习题\n"], ["# 参考答案与判断标准\n"]
    for row in samples:
        heading = f"## 第 {row['id']} 题\n" if row["id"].isdecimal() else _heading(row)
        criteria = row["criteria"]
        exercises.extend((heading, _field("输入", row["input"])))
        answers.extend((heading, _field("参考答案", row["expected_output"])))
        if all(map(_single_line, criteria)):
            answers.append("### 判断标准\n")
            answers.append("\n".join(f"{i}. {_prose(rule)}" for i, rule in enumerate(criteria, 1)) + "\n")
        else:
            answers.append(_field("判断标准", "\n".join(f"{i}. {rule}" for i, rule in enumerate(criteria, 1))))
    return {"exercises.md": "\n".join(exercises), "answers.md": "\n".join(answers)}


def render_samples(kind, packet, *, output_format=None, paired=False) -> dict[str, str]:
    """Render only the requested artifacts after checking the entire packet."""
    if output_format not in (None, "jsonl", "markdown"):
        raise ValueError("format must be jsonl or markdown")
    result = {}
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("error", SyntaxWarning)
            _validate(kind, packet, paired)
            if "cases" in packet:
                extension = "jsonl" if output_format == "jsonl" else "md"
                result[f"test-cases.{extension}"] = _test_cases(packet["cases"], extension == "jsonl")
        if "samples" in packet:
            if output_format == "markdown":
                result.update(_workbook(packet["samples"]))
            else:
                result["train.jsonl"] = _jsonl(packet["samples"])
    except (RecursionError, SyntaxWarning):
        raise ValueError("invalid pseudocode or excessively nested data") from None
    return result
