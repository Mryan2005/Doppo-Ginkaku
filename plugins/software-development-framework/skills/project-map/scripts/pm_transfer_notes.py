"""Validate additional, source-backed object paths for curated maps (including Android)."""
from pathlib import PurePosixPath

KINDS = {"request": "请求", "response": "响应", "argument": "传参", "return": "返回",
         "read": "读取", "write": "写入", "delete": "删除", "view": "视图名"}
VALUE_KINDS = {"path", "query", "parameter", "return", "view"}


def record(item, required, optional=()):
    if not isinstance(item, dict) or item.keys() - set(required) - set(optional):
        raise ValueError("unexpected object transfer property")
    for key in set(required) | item.keys():
        if key in ("fields", "line"):
            continue
        value = item.get(key)
        if not isinstance(value, str) or (not value.strip() and key in required):
            raise ValueError("missing object transfer property: " + key)
    return dict(item)


def location(item, lines):
    file, line = item["file"], item.get("line")
    path = PurePosixPath(file)
    if (path.is_absolute() or ".." in path.parts or "\\" in file or path.as_posix() != file
            or type(line) is not int or not 0 < line <= lines.get(file, 0)):
        raise ValueError("object transfers require a project file and valid source line")


def checked_site(raw, lines, known, nodes):
    row = record(raw, ("source", "target", "objectId", "file", "line", "kind"),
                 ("fromFunction", "toFunction", "detail", "flowId"))
    location(row, lines)
    if (row["objectId"] not in known or row["source"] not in nodes or row["target"] not in nodes
            or row["kind"] not in KINDS):
        raise ValueError("unknown object, node or transfer kind")
    if "flowId" in row and nodes.get(row["flowId"]) != "flow":
        raise ValueError("flowId must identify an existing business flow")
    kind = row["kind"]
    is_view = known[row["objectId"]].get("valueKind") == "view"
    if kind == "delete" and nodes[row["target"]] != "table":
        raise ValueError("delete must target a table")
    if kind == "view" and (not is_view or nodes[row["source"]] not in ("local", "flow")
                           or nodes[row["target"]] != "api"):
        raise ValueError("view requires a view name from a handler to an API")
    if is_view and kind != "view":
        raise ValueError("a view name requires a view transfer")
    a, b = row.setdefault("fromFunction", "").strip(), row.setdefault("toFunction", "").strip()
    if row["source"] == row["target"] and (not a or not b or a == b):
        raise ValueError("same-box transfer needs two distinct functions")
    row["label"] = KINDS[row["kind"]]
    row.setdefault("detail", "依据源码标注")
    return row


def checked_schema(schema, lines, known):
    base = ("id", "name", "file", "line")
    if isinstance(schema, dict) and "valueKind" in schema:
        obj = record(schema, (*base, "valueKind", "valueType"))
        if obj["valueKind"] not in VALUE_KINDS:
            raise ValueError("unknown transfer value kind")
    else:
        obj = record(schema, (*base, "fields"), ("table",))
    location(obj, lines)
    if obj["id"] in known:
        raise ValueError("duplicate transfer object ID")
    if "valueKind" in obj:
        return obj
    fields = obj.get("fields")
    if not isinstance(fields, list) or not fields:
        raise ValueError("each object needs nonempty fields")
    names = {record(f, ("name", "type"))["name"] for f in fields}
    if len(names) != len(fields):
        raise ValueError("duplicate object field")
    return obj


def add_transfers(data, notes):
    if "transferObjects" not in notes and "transfers" not in notes:
        return
    arch = data["architecture"]
    if notes.get("architecture") != arch["stamp"]:
        data["warnings"].append(dict(file="AI", line=0, message="源码已变，已停用旧的对象传输标注"))
        return
    schemas = notes.get("transferObjects", [])
    sites = notes.get("transfers", [])
    if not isinstance(schemas, list) or not isinstance(sites, list):
        raise ValueError("transferObjects and transfers must be arrays")
    known = {o["id"]: o for o in arch.get("transferObjects", [])}
    nodes = {n["id"]: n["kind"] for n in data["nodes"]}
    objects = []
    for schema in schemas:
        obj = checked_schema(schema, arch["lines"], known)
        objects.append(obj)
        known[obj["id"]] = obj
    rows = [checked_site(raw, arch["lines"], known, nodes) for raw in sites]
    arch.setdefault("transferObjects", []).extend(objects)
    arch.setdefault("transfers", []).extend(rows)
