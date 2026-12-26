"""Normalize and check acceptance cases written in design pseudocode."""

import ast
import keyword
import re

from design_flow import BLOCK_EXITS, DEFINITIONS, GOTO, branch_truth, constant_truth, flow_marker, reachable
from syntax_options import syntax_error


TEST_PREFIX = "_framework_case_"
PHASE_PREFIX = "_framework_phase_"
HEADER = re.compile(r"^(?:test|测试)\s+([^\W\d]\w*)[:：]$")
INLINE_ASSERTION = re.compile(r"^验证\s*`([^`]+)`\s*[。.]?$")
PHASES = {
    "given": "given", "准备": "given",
    "when": "when", "执行": "when",
    "then": "then", "验证": "then",
}


def normalize_test_line(body, original):
    if TEST_PREFIX in body or PHASE_PREFIX in body:
        raise SyntaxError("reserved test syntax name")
    if re.match(r"^(?:test|测试)\s", body):
        header = HEADER.fullmatch(body)
        if not header or keyword.iskeyword(header[1]):
            raise SyntaxError("expected test <name>: or 测试 <名称>：")
        return f"def {TEST_PREFIX}{header[1]}():"

    heading = body[:-1].strip() if body.endswith((":", "：")) else None
    if heading in PHASES:
        return f"if {PHASE_PREFIX}{PHASES[heading]}:"

    if body.startswith("验证"):
        assertion = body[2:].strip().strip("。")
        if not assertion:
            raise SyntaxError("验证 requires an assertion")
        if code := INLINE_ASSERTION.fullmatch(original):
            return f"assert {code[1].strip()}"
        return f"assert {PHASE_PREFIX}prose"
    return None


def phase_name(node):
    if isinstance(node, ast.If) and isinstance(node.test, ast.Name) and node.test.id.startswith(PHASE_PREFIX):
        return node.test.id[len(PHASE_PREFIX):]
    return None


def concrete_assertion(statement, guarded):
    if not isinstance(statement, ast.Assert):
        return False
    truth = constant_truth(statement.test)
    return truth is None or (guarded and truth is False)


def _calls_action(expression):
    return any(isinstance(node, ast.Call) and not (isinstance(node.func, ast.Name) and node.func.id == "range")
               for node in ast.walk(expression))


def concrete_action(statement):
    if isinstance(statement, (ast.If, ast.While, ast.Assert)):
        return branch_truth(statement) is None and _calls_action(statement.test)
    if isinstance(statement, (ast.For, ast.AsyncFor)):
        return _calls_action(statement.iter)
    if isinstance(statement, (ast.Pass, ast.Try, ast.Match, *BLOCK_EXITS, *DEFINITIONS)):
        return False
    return not (isinstance(statement, ast.Expr) and (
        isinstance(statement.value, ast.Constant) or flow_marker(statement.value, GOTO) is not None
    ))


def _validate_phases(node):
    phases = [phase_name(phase) for phase in node.body]
    if phases not in (["when", "then"], ["given", "when", "then"]):
        raise syntax_error("test phases must be given (optional), when, then", node.lineno)
    if any(phase.orelse for phase in node.body):
        raise syntax_error("test phases cannot have an else branch", node.lineno)
    reached = {}
    for index, phase in enumerate(node.body):
        name = phases[index]
        reached[name], continues = reachable(phase.body)
        if name != "then" and not continues:
            raise syntax_error(f"{name} exits before {phases[index + 1]} can run", phase.lineno)
    _validate_observations(reached, *node.body[-2:])


def _validate_observations(reached, action, checks):
    if not any(concrete_action(statement) for statement, _ in reached["when"]):
        raise syntax_error("when needs an action beyond placeholders", action.lineno)
    if not any(concrete_assertion(statement, guarded) for statement, guarded in reached["then"]):
        raise syntax_error("then needs at least one reachable, nontrivial assert or 验证 statement", checks.lineno)


def validate_test_cases(tree):
    cases = {}
    allowed_phases = set()
    for node in ast.walk(tree):
        if not isinstance(node, ast.FunctionDef) or not node.name.startswith(TEST_PREFIX):
            continue
        name = node.name[len(TEST_PREFIX):]
        if node not in tree.body:
            raise syntax_error("test must be at the top level of a pseudocode block", node.lineno)
        if name in cases:
            raise syntax_error(f"duplicate test {name}", node.lineno)
        _validate_phases(node)
        allowed_phases.update(node.body)
        cases[name] = node.lineno

    for node in ast.walk(tree):
        if phase_name(node) is not None and node not in allowed_phases:
            raise syntax_error("given, when and then must be direct children of a test", node.lineno)
    return cases
