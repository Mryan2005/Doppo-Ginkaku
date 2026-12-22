"""Collect table declarations and uses. No database connection and no row values."""
import ast
import re

ID = r'[a-zA-Z_][\w$]*'
NAME = rf'{ID}(?:\.{ID})?'
ACTION = {"create": "建表", "insert": "新增", "update": "更新", "delete": "删除", "from": "查询", "join": "联查",
          "alter": "改表", "drop": "删表"}
TOKEN = rf'(?:{ID}|"[\w$]+"|\[[\w$]+\]|`[\w$]+`)'
QUALIFIED = rf"{TOKEN}(?:\s*\.\s*{TOKEN})?"
TABLE_USE = re.compile(rf"\b(create\s+table(?:\s+if\s+not\s+exists)?|alter\s+table|drop\s+table(?:\s+if\s+exists)?|insert\s+into|update|delete\s+from|from|join)\s+({QUALIFIED})(?=\s|$|[;(,])", re.I)
REFERENCE = re.compile(rf"\bREFERENCES\s+({QUALIFIED})", re.I)
LITERALS = re.compile(r"'(?:''|[^'])*'|/\*.*?\*/|--[^\n]*", re.S)


def format_ddl(header, fields):
    """Use one line per top-level definition, both on screen and on the clipboard."""
    lines = []
    for field in fields:
        clean = field.strip()
        if not clean:
            continue
        clean = re.sub(r"\s+(?=REFERENCES\s|ON\s+(?:UPDATE|DELETE)\s)", "\n    ", clean, flags=re.I)
        lines.append(clean)
    text = ",\n  ".join(lines) if lines else "/* 仅见读写位置，未找到字段定义 */"
    return header.strip() + " (\n  " + text + "\n);"


def sanitized(fragment):
    clean = LITERALS.sub(lambda m: "'<已隐藏>'" if m[0].startswith("'") else " ", fragment)
    return re.sub(r"\s+", " ", clean).strip()


def definitions(body, original, start):
    """Split only at top-level commas. The mask retains offsets of literals and comments."""
    pos = start + 1
    depth = 1
    for match in re.compile(r"[(),]").finditer(body, pos):
        token = match[0]
        if token == "(":
            depth += 1
        elif token == ")":
            depth -= 1
        if depth == 0 or (token == "," and depth == 1):
            yield sanitized(original[pos:match.start()]), depth == 0, pos, match.start()
            pos = match.end()
        if depth == 0:
            break


def _create_table(body, original, match, location):
    columns, related, ddl = [], [], ""
    opening = re.compile(r"\s*\(").match(body, match.end())
    if opening:
        for field, last, start, stop in definitions(body, original, opening.end()-1):
            if field:
                columns.append(field)
            ref = REFERENCE.search(body, start, stop)
            if ref:
                related.append((re.sub(r'[\s\[\]"`]', "", ref[1]), location(ref.start())))
            if last:
                header = sanitized(original[match.start():match.end()])
                ddl = format_ddl(header, columns)
                break
        if not ddl:
            columns = []
    return columns, related, ddl


def sql_records(body, line, end_line=None):
    # Escaped newlines in a Python string do not add physical source lines.
    exact = end_line is None or end_line == line + body.count("\n")

    def location(offset):
        return line + body.count("\n", 0, offset) if exact else line

    original = body
    body = LITERALS.sub(lambda m: re.sub(r"[^\n]", " ", m[0]), body)
    if not re.search(r"\b(select|update|delete|insert|create|drop|alter)\s", body, re.I):
        return
    for match in TABLE_USE.finditer(body):
        op, name = match[1].split()[0].lower(), re.sub(r'[\s\[\]"`]', "", match[2])
        if op == "update" and (re.search(r"\bON\s+$", body[max(0, match.start()-25):match.start()], re.I)
                               or not re.match(r"\s+(?:AS\s+\w+\s+)?SET\b", body[match.end():], re.I)):
            continue
        if name.lower() == "sysobjects" or name.lower().startswith(("information_schema.", "sys.")):
            continue
        at = location(match.start())
        if op == "create":
            columns, related, ddl = _create_table(body, original, match, location)
        else:
            columns, related, ddl = [], [], ""
        yield name, ACTION[op], at, columns, related, ddl


def _orm_type(expr):
    typ = expr.func if isinstance(expr, ast.Call) else expr
    label = getattr(typ, "id", getattr(typ, "attr", ""))
    sql = {"Integer": "INTEGER", "BigInteger": "BIGINT", "String": "VARCHAR", "Text": "TEXT",
           "Boolean": "BOOLEAN", "DateTime": "DATETIME", "Date": "DATE", "Numeric": "NUMERIC",
           "Float": "FLOAT"}.get(label, "/* 类型未知 */")
    if label in ("String", "Numeric") and isinstance(expr, ast.Call) and expr.args:
        sizes = [getattr(arg, "value", None) for arg in expr.args]
        if all(type(size) is int for size in sizes):
            sql += "(" + ", ".join(map(str, sizes)) + ")"
    return sql


def orm_column(key, call, fields=None):
    attribute = key
    args = list(call.args)
    if args and isinstance(args[0], ast.Constant):
        if isinstance(args[0].value, str) and re.fullmatch(ID, args[0].value):
            key = args.pop(0).value
    expr = args[0] if args else None
    sql = _orm_type(expr)
    if fields is not None and attribute and not sql.startswith("/*"):
        fields[attribute] = sql
    opts = {kw.arg: getattr(kw.value, "value", None) for kw in call.keywords}
    for k, value, text in (("primary_key", True, "PRIMARY KEY"), ("nullable", False, "NOT NULL"),
                           ("unique", True, "UNIQUE")):
        if opts.get(k) is value:
            sql += " " + text
    return key + " " + sql


def _excluded_sql_nodes(tree, file, warn, source):
    examples = set()
    lines = source.splitlines()
    for part in ast.walk(tree):
        if isinstance(part, ast.If) and isinstance(part.test, ast.Compare) and getattr(part.test.left, "id", "") == "__name__":
            intro = "\n".join(lines[part.lineno:part.body[0].lineno-1])
            if re.search(r"(示例|演示|\bexample\b|\bdemo\b)", intro, re.I):
                examples.update(child for stmt in part.body for child in ast.walk(stmt))
        if isinstance(part, ast.JoinedStr):
            examples.update(part.values)
            if re.search(r"\b(INSERT INTO|CREATE TABLE|SELECT\b.*? FROM|UPDATE)\s*\{", ast.unparse(part), re.I):
                warn(file, part.lineno, "SQL 表名由运行时生成，未推断目标表")
    return examples


def _orm_table(item, orm_fields):
    name, columns, fields = "", [], {}
    for statement in item.body:
        if not isinstance(statement, (ast.Assign, ast.AnnAssign)):
            continue
        target = statement.targets[0] if isinstance(statement, ast.Assign) else statement.target
        key = getattr(target, "id", "")
        if key in ("__tablename__", "db_table"):
            name = getattr(statement.value, "value", "")
        if isinstance(statement.value, ast.Call):
            method = statement.value.func
            if getattr(method, "id", getattr(method, "attr", "")) in ("Column", "mapped_column"):
                columns.append(orm_column(key, statement.value, fields))
    if isinstance(name, str) and re.fullmatch(NAME, name):
        if orm_fields is not None:
            orm_fields[str(item.lineno)] = fields
        yield name, "ORM 映射", item.lineno, columns, []


def _import_table(item):
    if (len(item.args) > 1
            and re.match(r"^(insert|load|write)_\w+_from_\w+$", getattr(item.func, "attr", ""))
            and any(kw.arg == "schema" for kw in item.keywords)):
        name = getattr(item.args[1], "value", "")
        schema = next((getattr(kw.value, "value", "") for kw in item.keywords if kw.arg == "schema"), "")
        if isinstance(name, str) and re.fullmatch(ID, name) and isinstance(schema, str) and re.fullmatch(ID, schema):
            yield (schema + "." if schema else "") + name, "导入调用", item.lineno, [], []


def python_tables(tree, file, warn, source="", orm_fields=None):
    examples = _excluded_sql_nodes(tree, file, warn, source)
    for item in ast.walk(tree):
        if item in examples:
            continue
        if isinstance(item, ast.Constant) and isinstance(item.value, str):
            if re.match(r"\s*(IF\s+NOT\s+EXISTS|SELECT|(?:CREATE|DROP|ALTER)\s+TABLE|UPDATE(?=\s+[\w.\[\]]+\s+SET\b)|DELETE\s+FROM|INSERT\s+INTO)\s+", item.value, re.I):
                yield from sql_records(item.value, item.lineno, item.end_lineno)
        if isinstance(item, ast.ClassDef):
            yield from _orm_table(item, orm_fields)
        if isinstance(item, ast.Call):
            yield from _import_table(item)
