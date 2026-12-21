"""Read HTTP route declarations and request contracts without running the application."""
import ast
import re
from collections import deque

METHODS = {"GET", "POST", "PUT", "PATCH", "DELETE", "HEAD", "OPTIONS"}


def dotted(expr):
    if isinstance(expr, ast.Attribute):
        return dotted(expr.value) + "." + expr.attr
    return getattr(expr, "id", "")


def literal(expr):
    return expr.value if isinstance(expr, ast.Constant) else None


def routes(fn):
    for dec in fn.decorator_list:
        if not isinstance(dec, ast.Call) or not isinstance(dec.func, ast.Attribute):
            continue
        action = dec.func.attr.upper()
        opts = {kw.arg: kw.value for kw in dec.keywords}
        path = literal(dec.args[0] if dec.args else opts.get("path", opts.get("rule")))
        if not isinstance(path, str) or not path.startswith("/") or len(path) > 250:
            continue
        methods = [action]
        if action in ("ROUTE", "API_ROUTE"):
            methods = [literal(x) for x in getattr(opts["methods"], "elts", [])] if "methods" in opts else ["GET"]
        for method in methods:
            if isinstance(method, str) and method.upper() in METHODS:
                yield method.upper(), path, dec.lineno


def explicit_statuses(call):
    for kw in call.keywords:
        code = literal(kw.value)
        if kw.arg == "status_code" and type(code) is int and 100 <= code <= 599:
            yield code


def handler_nodes(fn):
    """Only the route's own statements can define its response."""
    pending = deque(fn.body)
    while pending:
        node = pending.popleft()
        if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef, ast.Lambda)):
            yield node
            pending.extend(ast.iter_child_nodes(node))


def contract(fn, path, registered=None):
    statuses, body, required, query, headers, output = (set() for _ in range(6))
    for dec in fn.decorator_list:
        if isinstance(dec, ast.Call) and dec.lineno == registered:
            statuses.update(explicit_statuses(dec))
    aliases = {"request.json"}
    types, dictionaries = {}, {}
    for stmt in handler_nodes(fn):
        if isinstance(stmt, ast.Assign):
            if isinstance(stmt.value, ast.Dict):
                for target in stmt.targets:
                    dictionaries[ast.unparse(target)] = stmt.value
            expr = stmt.value.func if isinstance(stmt.value, ast.Call) else stmt.value
            if dotted(expr) in ("request.get_json", "request.json"):
                aliases.update(dotted(t) for t in stmt.targets if isinstance(t, ast.Name))
    for item in handler_nodes(fn):
        if isinstance(item, ast.Return):
            value = item.value
            if isinstance(value, ast.Tuple) and len(value.elts) > 1:
                code = literal(value.elts[1])
                if isinstance(code, int) and 100 <= code <= 599:
                    statuses.add(code)
                value = value.elts[0]
            if isinstance(value, ast.Call) and dotted(value.func).split(".")[-1] in ("Response", "JSONResponse"):
                statuses.update(explicit_statuses(value))
            if isinstance(value, ast.Call) and dotted(value.func).endswith("jsonify") and value.args:
                value = value.args[0]
            if isinstance(value, (ast.Name, ast.Subscript)):
                value = dictionaries.get(ast.unparse(value), value)
            if isinstance(value, ast.Dict):
                output.update(literal(k) for k in value.keys if isinstance(literal(k), str)
                              and re.fullmatch(r"[\w.-]{1,80}", literal(k)))
        if isinstance(item, ast.Compare) and isinstance(item.ops[0], ast.NotIn):
            key = literal(item.left)
            if isinstance(key, str) and dotted(item.comparators[0]) in aliases:
                required.add(key)
                body.add(key)
        if isinstance(item, ast.Call) and dotted(item.func).endswith(".get") and item.args:
            owner, key = dotted(item.func)[:-4], literal(item.args[0])
        elif isinstance(item, ast.Subscript):
            owner, key = dotted(item.value), literal(item.slice)
        else:
            continue
        if not isinstance(key, str) or not re.fullmatch(r"[\w.-]{1,80}", key):
            continue
        if owner in aliases:
            body.add(key)
            if isinstance(item, ast.Call) and len(item.args) > 1:
                default = literal(item.args[1])
                if isinstance(default, (str, int, bool, float)):
                    types[key] = type(default).__name__
        elif owner == "request.args":
            query.add(key)
        elif owner == "request.headers":
            headers.add(key)
    return dict(path=path, handler=fn.name, routeArgs=[a or b for a, b in re.findall(r"<(?:\w+:)?(\w+)>|\{(\w+)\}", path)],
                fields=sorted(body), types=types, required=sorted(required), query=sorted(query),
                headers=sorted(headers), statuses=sorted(statuses), output=sorted(output))
