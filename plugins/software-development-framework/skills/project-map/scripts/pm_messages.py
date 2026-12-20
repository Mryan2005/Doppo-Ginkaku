"""Recognize receive-side window message contracts. Never acquire or use a window handle."""
import ast
import re

from pm_api import dotted, literal

# Ordinary UI and lifecycle messages do not constitute an inter-application API.
CUSTOM = r"WM_(?:USER|APP)\s*\+\s*(?:0[xX][0-9A-Fa-f]+|\d+)"


def window_entry(handler, message, value, line, receiver):
    return dict(name=message, line=line, handle=dict(
        mode="window", type="HWND", handler=handler, message=message, value=value, receiver=receiver))


def message_value(text, constants):
    text = text.strip().strip("()").strip()
    if text in ("WM_COPYDATA", "74") or re.fullmatch(r"0[xX]0*4[aA]", text):
        return "WM_COPYDATA", "0x004A"
    if re.fullmatch(CUSTOM, text):
        name = re.sub(r"\s*\+\s*", " + ", text)
        return name, name
    if text in constants:
        return text, constants[text]
    return None


def python_message(expr, constants):
    if isinstance(expr, ast.Call) and dotted(expr.func).split(".")[-1] in (
            "RegisterWindowMessage", "RegisterWindowMessageW", "RegisterWindowMessageA"):
        return None, "RegisterWindowMessage"
    if isinstance(expr, ast.BinOp) and isinstance(expr.op, ast.Add):
        base = dotted(expr.left).split(".")[-1]
        value = literal(expr.right)
        if base in ("WM_USER", "WM_APP") and type(value) is int:
            return message_value(f"{base} + {value}", constants)
    symbol = dotted(expr).split(".")[-1]
    if symbol or type(literal(expr)) is int:
        return message_value(symbol or str(literal(expr)), constants)
    return None


def callback_comparisons(fn):
    """Do not attribute a nested function's conditions to the window callback."""
    pending = list(fn.body)
    while pending:
        expr = pending.pop()
        if isinstance(expr, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef, ast.Lambda)):
            continue
        if isinstance(expr, ast.Compare) and len(expr.ops) == 1 and isinstance(expr.ops[0], ast.Eq):
            yield expr
        pending.extend(ast.iter_child_nodes(expr))


def python_receivers(tree):
    """Qt native hooks and Win32 callbacks, with a comparison on the incoming message."""
    def visit(scope, prefix, inherited):
        constants = dict(inherited)
        for stmt in scope.body:
            if not isinstance(stmt, (ast.Assign, ast.AnnAssign)):
                continue
            target = stmt.targets[0] if isinstance(stmt, ast.Assign) else stmt.target
            if not isinstance(target, ast.Name):
                continue
            value = python_message(stmt.value, constants)
            if value:
                constants[target.id] = value[1] if not value[0] else value[0]
        for fn in scope.body:
            if isinstance(fn, ast.ClassDef):
                yield from visit(fn, prefix+fn.name+".", constants)
                continue
            if not isinstance(fn, ast.FunctionDef):
                continue
            params = [arg.arg for arg in fn.args.posonlyargs + fn.args.args if arg.arg not in ("self", "cls")]
            qt = fn.name in ("nativeEvent", "nativeEventFilter") and len(params) >= 2
            win32 = fn.name.lower().endswith(("wndproc", "windowproc", "wnd_proc")) and len(params) >= 4
            if not (qt or win32):
                continue
            registered = dict(constants)
            for stmt in fn.body:
                if isinstance(stmt, ast.Assign) and isinstance(stmt.targets[0], ast.Name):
                    value = python_message(stmt.value, registered)
                    if value:
                        registered[stmt.targets[0].id] = value[0] or value[1]
            seen = set()
            for cond in sorted(callback_comparisons(fn), key=lambda c: c.lineno):
                left, right = cond.left, cond.comparators[0]
                for field, expr in ((left, right), (right, left)):
                    is_message = (isinstance(field, ast.Attribute) and field.attr == "message" if qt
                                  else isinstance(field, ast.Name) and field.id == params[1])
                    if not is_message:
                        continue
                    value = python_message(expr, registered)
                    if not value or not value[0] or value[0] in seen:
                        continue
                    seen.add(value[0])
                    yield window_entry(prefix+fn.name, *value, cond.lineno, "Qt" if qt else "Win32")
    yield from visit(tree, "", {})


def matching_brace(text, start):
    depth = 1
    for match in re.compile(r"[{}]").finditer(text, start):
        depth += 1 if match[0] == "{" else -1
        if depth == 0:
            return match.start()
    return None


CALLBACK = re.compile(
    r"\b((?:\w+::)*(?:nativeEvent(?:Filter)?|\w*(?:WndProc|WindowProc)\w*))\s*"
    r"\(([^;{}()]*)\)\s*(?:(?:override|final|noexcept)\s*)*\{")
MESSAGE = rf"(?:{CUSTOM}|\w+)"


def direct_cases(body, start):
    """Restrict case labels to this switch, excluding nested state machines."""
    depth = 1
    for token in re.compile(rf"[{{}}]|\bcase\s+({MESSAGE})\s*:").finditer(body, start):
        if token[0] == "{":
            depth += 1
        elif token[0] == "}":
            depth -= 1
            if not depth:
                break
        elif depth == 1:
            yield token.start(), token[1]


def native_receivers(text, constants):
    """Match comparisons and switch cases within a receiver, not outbound SendMessage calls."""
    for fn in CALLBACK.finditer(text):
        handler, params = fn.groups()
        qt = handler.split("::")[-1] in ("nativeEvent", "nativeEventFilter")
        if qt:
            if not re.search(r"\bvoid\s*\*", params):
                continue
            field = r"\b\w+\s*(?:\.|->)\s*message\b"
        else:
            parts = params.split(",")
            if len(parts) < 4 or not re.search(r"\bHWND\b", parts[0]):
                continue
            ident = re.search(r"\b(\w+)\s*$", parts[1])
            if not ident:
                continue
            field = rf"\b{ident[1]}\b"
        end = matching_brace(text, fn.end())
        if end is None:
            continue
        body = text[fn.end():end]
        matches = []
        for eq in (rf"{field}\s*==\s*({MESSAGE})\b", rf"\b({MESSAGE})\s*==\s*{field}"):
            matches.extend((m.start(), m[1]) for m in re.finditer(eq, body))
        for switch in re.finditer(rf"\bswitch\s*\(\s*{field}\s*\)\s*\{{", body):
            matches.extend(direct_cases(body, switch.end()))
        seen = set()
        for pos, token in sorted(matches):
            value = message_value(token, constants)
            if value and value[0] not in seen:
                seen.add(value[0])
                line = text.count("\n", 0, fn.end()+pos)+1
                yield window_entry(handler, *value, line, "Qt" if qt else "Win32")
