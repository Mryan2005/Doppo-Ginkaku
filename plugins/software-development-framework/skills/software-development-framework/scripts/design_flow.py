"""Follow reachable pseudocode paths without importing or running the project."""

import ast
import builtins
import operator

LABEL = "_framework_syntax_label"
GOTO = "_framework_syntax_goto"
LITERAL_COMPARISONS = {
    ast.Eq: operator.eq, ast.NotEq: operator.ne, ast.Lt: operator.lt,
    ast.LtE: operator.le, ast.Gt: operator.gt, ast.GtE: operator.ge,
}
BLOCK_EXITS = (ast.Return, ast.Raise, ast.Break, ast.Continue)
DEFINITIONS = (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)


def flow_marker(node, name):
    if (isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == name
            and len(node.args) == 1 and isinstance(node.args[0], ast.Constant)
            and isinstance(node.args[0].value, str)):
        return node.args[0].value
    return None


def _collection_truth(expression):
    """An unpacking alone may contribute zero elements."""
    if isinstance(expression, (ast.Tuple, ast.List, ast.Set)):
        if not expression.elts or any(not isinstance(item, ast.Starred) for item in expression.elts):
            return bool(expression.elts)
    if isinstance(expression, ast.Dict):
        if not expression.keys or any(key is not None for key in expression.keys):
            return bool(expression.keys)
    return None


def _comparison_truth(expression):
    operands = [expression.left, *expression.comparators]
    if all(isinstance(operand, ast.Constant) for operand in operands):
        try:
            return all(LITERAL_COMPARISONS[type(op)](left.value, right.value)
                       for op, left, right in zip(expression.ops, operands, operands[1:]))
        except (KeyError, TypeError):
            pass
    return None


def constant_truth(expression):
    """Return the truth of simple expressions that need no project state."""
    if isinstance(expression, ast.Constant):
        return bool(expression.value)
    if isinstance(expression, (ast.Tuple, ast.List, ast.Set, ast.Dict)):
        return _collection_truth(expression)
    if isinstance(expression, ast.UnaryOp) and isinstance(expression.op, ast.Not):
        operand = constant_truth(expression.operand)
        return None if operand is None else not operand
    if isinstance(expression, ast.BoolOp):
        values = [constant_truth(value) for value in expression.values]
        decisive = isinstance(expression.op, ast.Or)
        if decisive in values:
            return decisive
        if None not in values:
            return not decisive
    if isinstance(expression, ast.Compare):
        return _comparison_truth(expression)
    return None


def branch_truth(statement):
    if isinstance(statement, ast.If) and flow_marker(statement.test, LABEL) is not None:
        return True
    return constant_truth(statement.test)


def statement_blocks(node):
    """Keep sibling suites distinct, including individual except and case bodies."""
    for field, children in ast.iter_fields(node):
        if isinstance(children, list) and children and isinstance(children[0], ast.stmt):
            yield (node, field), children
        elif field in {"handlers", "cases"}:
            for branch in children:
                yield from statement_blocks(branch)


def _paths(statements, seen, guarded=False):
    """Follow reachable labels in either direction. Visit each statement at most once per block."""
    labels = {name: i for i, stmt in enumerate(statements)
              if isinstance(stmt, ast.If) and (name := flow_marker(stmt.test, LABEL)) is not None}
    pending = [0]
    visited, paths = set(), set()
    while pending:
        index = pending.pop()
        if index == len(statements):
            paths.add(None)  # Ordinary fall-through to the enclosing block.
        elif index not in visited:
            visited.add(index)
            node = statements[index]
            seen.append((node, guarded))
            for outcome in _next_paths(node, seen, guarded):
                if outcome is None:
                    pending.append(index + 1)
                elif outcome in labels:
                    pending.append(labels[outcome])
                else:
                    paths.add(outcome)  # Exits or jumps to an enclosing block.
    return paths


def _branches(node, seen, guarded):
    known = branch_truth(node)
    if known is not None:
        return _paths(node.body if known else node.orelse, seen, guarded)
    return _paths(node.body, seen, True) | _paths(node.orelse, seen, True)


def _literal_range(expr):
    """Inspect literal numbers only. range is lazy, even for very large bounds."""
    args = []
    for arg in expr.args:
        if not isinstance(arg, (ast.Constant, ast.UnaryOp)):
            return None
        try:
            args.append(ast.literal_eval(arg))
        except ValueError:
            return None
    try:
        return bool(range(*args))
    except (TypeError, ValueError) as error:
        return type(error)


def _iterates(expr):
    if isinstance(expr, ast.Constant):
        return bool(expr.value) if isinstance(expr.value, (str, bytes)) else TypeError
    if isinstance(expr, ast.Call) and isinstance(expr.func, ast.Name) and expr.func.id == "range":
        return _literal_range(expr) if not expr.keywords else None
    return _collection_truth(expr)


def _loop_paths(node, seen, guarded):
    # Consume break and continue only at their own loop. Its else runs on exhaustion.
    while_loop = isinstance(node, ast.While)
    enters = branch_truth(node) if while_loop else _iterates(node.iter)
    if enters in (TypeError, ValueError):
        return {enters}
    if enters is False:
        return _paths(node.orelse, seen, guarded)
    body = _paths(node.body, seen, guarded or enters is None)
    paths = body - {None, ast.Break, ast.Continue}
    if ast.Break in body:
        paths.add(None)
    if enters is None or (not while_loop and (None in body or ast.Continue in body)):
        paths.update(_paths(node.orelse, seen, True))
    return paths


# Track known exception types as exits. ast.Raise represents an unknown dynamic exception.
_ERRORS = {k: v for k, v in vars(builtins).items() if isinstance(v, type) and issubclass(v, BaseException)}


def _exception_type(expr):
    return _ERRORS.get(expr.id, ast.Raise) if isinstance(expr, ast.Name) else ast.Raise


def _is_error(outcome):
    return outcome is ast.Raise or isinstance(outcome, type) and issubclass(outcome, BaseException)


def _caught(errors, handler):
    """Only definitely caught errors disappear before the next handler."""
    if handler is None:
        return errors, errors
    types = handler.elts if isinstance(handler, ast.Tuple) else [handler]
    known = tuple(map(_exception_type, types))
    caught = {error for error in errors if error is not ast.Raise and issubclass(error, known)}
    possible = errors if ast.Raise in known else caught | (errors & {ast.Raise})
    return possible, caught


def _try_paths(node, seen, guarded):
    paths = _paths(node.body, seen, guarded)
    errors = set(filter(_is_error, paths))
    paths -= errors
    if None in paths:
        paths.remove(None)
        paths.update(_paths(node.orelse, seen, True))
    for handler in node.handlers:
        possible, caught = _caught(errors, handler.type)
        if possible:
            paths.update(_paths(handler.body, seen, True))
        errors -= caught
    paths.update(errors)
    if not paths or not node.finalbody:
        return paths
    final = _paths(node.finalbody, seen, guarded)
    return paths | (final - {None}) if None in final else final


def _match_paths(node, seen):
    paths = set()
    for case in node.cases:
        if case.guard is None or constant_truth(case.guard) is not False:
            paths.update(_paths(case.body, seen, True))
        if case.guard is None and isinstance(case.pattern, ast.MatchAs) and case.pattern.pattern is None:
            return paths
    return paths | {None}


def _assert_paths(node):
    truth = constant_truth(node.test)
    if truth is None:
        return {None, AssertionError, ast.Raise}
    return {None} if truth else {AssertionError}


def _simple_paths(node):
    if isinstance(node, ast.Raise):
        target = node.exc.func if isinstance(node.exc, ast.Call) else node.exc
        return {_exception_type(target)}
    if isinstance(node, ast.Return):
        return {ast.Return} if node.value is None or isinstance(node.value, ast.Constant) else {ast.Return, ast.Raise}
    if isinstance(node, (ast.Continue, ast.Break)):
        return {type(node)}
    if isinstance(node, ast.Assert):
        return _assert_paths(node)
    if isinstance(node, ast.Expr) and (target := flow_marker(node.value, GOTO)):
        return {target}
    if isinstance(node, (ast.Pass, *DEFINITIONS)):
        return {None}
    # Calls and business statements can fail even without an explicit raise.
    return {None, ast.Raise}


def _next_paths(node, seen, guarded):
    if isinstance(node, ast.If):
        return _branches(node, seen, guarded)
    if isinstance(node, (ast.While, ast.For, ast.AsyncFor)):
        return _loop_paths(node, seen, guarded)
    if isinstance(node, ast.Try) or type(node).__name__ == "TryStar":
        return _try_paths(node, seen, guarded)
    if isinstance(node, ast.Match):
        return _match_paths(node, seen)
    if isinstance(node, (ast.With, ast.AsyncWith)):
        body = _paths(node.body, seen, guarded)
        return body | {None} if any(map(_is_error, body)) else body  # __exit__ may suppress exceptions.
    return _simple_paths(node)


def reachable(statements):
    """Return reachable statements with guard flags, and whether the next phase can run."""
    seen = []
    paths = _paths(statements, seen)
    return seen, None in paths
