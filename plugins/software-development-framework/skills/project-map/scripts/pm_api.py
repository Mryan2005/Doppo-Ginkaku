"""Read route declarations and resource acquisitions, without creating any resources."""
import ast
import re

METHODS = {"GET", "POST", "PUT", "PATCH", "DELETE", "HEAD", "OPTIONS"}
RESOURCES = {
    "open": "文件流", "io.open": "文件流", "os.open": "文件描述符", "socket.socket": "网络套接字",
    "tkinter.Tk": "主窗口", "tkinter.Toplevel": "子窗口", "multiprocessing.Process": "子进程",
    "multiprocessing.Queue": "进程队列", "subprocess.Popen": "子进程",
    "threading.Event": "线程事件", "threading.Lock": "互斥锁", "asyncio.new_event_loop": "事件循环",
    "sqlalchemy.create_engine": "数据库引擎", "win32gui.CreateWindow": "窗口句柄",
    "win32gui.FindWindow": "窗口句柄", "win32file.CreateFile": "文件句柄",
    "win32api.OpenProcess": "进程句柄", "ctypes.windll.user32.FindWindowW": "窗口句柄",
}
for db in ("pymssql", "pyodbc", "sqlite3", "psycopg2", "psycopg", "mysql.connector", "pymysql"):
    RESOURCES[db + ".connect"] = db + " 连接"


def dotted(expr):
    if isinstance(expr, ast.Attribute):
        return dotted(expr.value) + "." + expr.attr
    return getattr(expr, "id", "")


def literal(expr):
    return expr.value if isinstance(expr, ast.Constant) else None


def imports(tree):
    result = {}
    for node in ast.walk(tree):
        if isinstance(node, (ast.Import, ast.ImportFrom)):
            for alias in node.names:
                prefix = (node.module + ".") if getattr(node, "module", "") else ""
                key = alias.asname or alias.name.split(".")[0]
                result[key] = prefix + (alias.name if prefix or alias.asname else key)
    return result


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


def contract(fn, path):
    statuses, body, required, query, headers, output = (set() for _ in range(6))
    aliases = {"request.json"}
    types, dictionaries = {}, {}
    for stmt in ast.walk(fn):
        if isinstance(stmt, ast.Assign):
            if isinstance(stmt.value, ast.Dict):
                for target in stmt.targets:
                    dictionaries[ast.unparse(target)] = stmt.value
            expr = stmt.value.func if isinstance(stmt.value, ast.Call) else stmt.value
            if dotted(expr) in ("request.get_json", "request.json"):
                aliases.update(dotted(t) for t in stmt.targets if isinstance(t, ast.Name))
    for item in ast.walk(fn):
        if isinstance(item, ast.Return):
            value = item.value
            if isinstance(value, ast.Tuple) and len(value.elts) > 1:
                code = literal(value.elts[1])
                if isinstance(code, int) and 100 <= code <= 599:
                    statuses.add(code)
                value = value.elts[0]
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


def resources(tree):
    names = imports(tree)
    for call in ast.walk(tree):
        if not isinstance(call, ast.Call):
            continue
        raw = dotted(call.func)
        first, _, rest = raw.partition(".")
        op = names.get(first, first) + ("." + rest if rest else "")
        kind = RESOURCES.get(op)
        if re.search(r"(?:conn|connection|_conn)\.cursor$", op):
            kind = "数据库游标"
        if op.endswith("._engine.connect"):
            kind = "引擎连接"
        if kind:
            yield kind, op, call.lineno
