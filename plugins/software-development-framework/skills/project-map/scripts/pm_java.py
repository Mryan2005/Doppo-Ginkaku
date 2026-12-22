"""Read explicit JPA tables, embedded identifiers and joins as supplementary evidence."""
import re
from pm_tables import ID, NAME

SQL_TYPES = {"String": "VARCHAR(255)", "Long": "BIGINT", "long": "BIGINT", "Integer": "INT",
             "int": "INT", "Boolean": "BIT", "boolean": "BIT", "Double": "FLOAT",
             "LocalDateTime": "DATETIME2", "LocalDate": "DATE"}


def fields(text):
    for match in re.finditer(rf"\bprivate\s+({ID})\s+({ID})\s*(?:=[^;]*)?;", text):
        attrs = text[text.rfind(";", 0, match.start()) + 1:match.start()]
        if "@Transient" in attrs:
            continue
        col = re.search(rf'@(?:Join)?Column\s*\(\s*name\s*=\s*"({ID})"', attrs)
        name = col[1] if col else match[2]
        typ = SQL_TYPES.get(match[1])
        declared = re.search(r'columnDefinition\s*=\s*"([\w ()\-,]+)"', attrs)
        length = re.search(r"\blength\s*=\s*(\d+)", attrs)
        if length and match[1] == "String":
            typ = f"VARCHAR({length[1]})"
        if declared:
            typ = declared[1]
        yield attrs, match, name, typ


def embedded_keys(files):
    result = {}
    for file, text in files.items():
        cls = re.search(rf"@Embeddable\b.*?\bclass\s+({ID})", text, re.S)
        if cls:
            site = dict(file=file, line=text.count("\n", 0, cls.start(1)) + 1, role="嵌入式主键")
            result.setdefault(cls[1], []).append((site, list(fields(text))))
    return result


def _join_type(attrs, name, typ, columns, mapped):
    mapped_key = re.search(rf'@MapsId\s*\(\s*"({ID})"', attrs)
    if mapped_key:
        mapped[mapped_key[1]] = name
    elif "@MapsId" in attrs:
        previous = re.sub(r'_([a-z])', lambda m: m[1].upper(), name)
        typ = columns.pop(previous, "").split(" ")[0] or None
    return typ


def _column_type(attrs, typ):
    kind = typ or "/* 类型未确认 */"
    if "GenerationType.IDENTITY" in attrs:
        kind += " IDENTITY(1,1)"
    if re.search(r"nullable\s*=\s*false", attrs):
        kind += " NOT NULL"
    if re.search(r"unique\s*=\s*true", attrs):
        kind += " UNIQUE"
    if re.search(r"@Id\b", attrs) or ("@MapsId" in attrs and "@OneToOne" in attrs):
        kind += " PRIMARY KEY"
    return kind


def _composite_columns(columns, composite, mapped, unresolved):
    pk = []
    for member, key, typ in composite:
        column = mapped.get(member, key)
        if column not in columns:
            columns[column] = typ or "/* 类型未确认 */"
        elif typ:
            columns[column] = columns[column].replace("/* 类型未确认 */", typ)
        pk.append(column)
    result = [k + " " + v for k, v in columns.items()]
    if pk:
        result.append("PRIMARY KEY (" + ", ".join(pk) + ")")
    if unresolved:
        result.append("/* 未找到唯一的嵌入式主键定义 */")
    return result


def jpa_entity(text, embedded):
    table = re.search(rf'@Table\s*\([^)]*?\bname\s*=\s*"({NAME})"', text)
    cls = re.search(rf"\bclass\s+({ID})", text)
    if not (table and cls and re.search(r"@Entity\b", text)):
        return None
    table_name = table[1]
    schema = re.search(rf'@Table\s*\([^)]*?\bschema\s*=\s*"({ID})"', text)
    if schema and "." not in table_name:
        table_name = schema[1] + "." + table_name
    columns, joins, mapped, key_sites = {}, [], {}, []
    composite, unresolved = [], False
    for attrs, match, name, typ in fields(text):
        if "@EmbeddedId" in attrs:
            choices = embedded.get(match[1], [])
            if len(choices) == 1 and choices[0][1]:
                source, keys = choices[0]
                key_sites.append(source)
                for _, field, key, key_type in keys:
                    composite.append((field[2], key, key_type))
            else:
                unresolved = True
            continue
        if "@JoinColumn" in attrs:
            typ = _join_type(attrs, name, typ, columns, mapped)
            cascade = bool(re.search(r"@OnDelete\s*\(\s*action\s*=\s*OnDeleteAction\.CASCADE\b", attrs))
            joins.append((match[1], name, text.count("\n", 0, match.start()) + 1, cascade))
        columns[name] = _column_type(attrs, typ)
    result = _composite_columns(columns, composite, mapped, unresolved)
    return cls[1], table_name, text.count("\n", 0, table.start()) + 1, result, joins, key_sites


def java_models(root, files, warn):
    documents = {}
    for file in files:
        if file.endswith(".java"):
            try:
                text = (root / file).read_text(encoding="utf-8-sig")
                if "@Entity" in text or "@Embeddable" in text:
                    documents[file] = re.sub(r"(?s)/\*.*?\*/|//[^\n]*", lambda m: "\n"*m[0].count("\n"), text)
            except (OSError, UnicodeError):
                warn(file, 0, "未能读取实体映射")
    embedded = embedded_keys(documents)
    return {f: jpa_entity(t, embedded) for f, t in documents.items()}
