"""Render source-backed interface contracts. Only include names, types and locations."""
from pathlib import PurePosixPath
import re


def plain(value):
    clean = "".join(c if c.isprintable() else " " for c in str(value)).strip()
    return re.sub(r"\w+://\S+", "（链接已略）", clean)


def prose(value):
    text = re.sub(r"([\\`*_{}\[\]<>|!~&#])", r"\\\1", plain(value))
    return re.sub(r"^([-+=]|\d+\.)(?=\s|[-=])", r"\\\1", text)


def code(value):
    """Keep graph text inside a single inline code span, including in headings."""
    clean = plain(value).replace("`", "ˋ").replace("![", "！[")
    return "`" + (clean or "未确认") + "`"


def relative(file):
    return (bool(file) and "\\" not in file and ":" not in file and file.isprintable()
            and not PurePosixPath(file).is_absolute() and ".." not in PurePosixPath(file).parts)


def site(row, file=None):
    file, line = file or row.get("file"), row.get("line")
    if not relative(file):
        return "位置未确认"
    return code(f"{file}:{line}" if type(line) is int and line > 0 else file)


def note(node):
    ai = node.get("ai", {})
    items = dict.fromkeys(ai[key] for key in ("what", "role") if ai.get(key))
    return "项目地图 · " + " ".join(map(prose, items)) if items else ""


def names(items):
    return "、".join(map(code, dict.fromkeys(items))) or "未确认"


def signature(fn, prefix=""):
    # The scanner emits '=…' for optional arguments. Do not accept other defaults.
    text = fn.get("signature", "")
    if not text or re.search("=(?!…)", text):
        text = fn["name"] + "(…)"
    return code(("async " if fn.get("isAsync") else "") + prefix + text)


def request_contract(api):
    groups, missing = [], []
    for key, title in (("routeArgs", "路径参数"), ("query", "查询参数"), ("headers", "请求头"),
                       ("fields", "请求字段"), ("required", "必填项")):
        items = []
        for name in api.get(key, []):
            if not isinstance(name, str) or not re.fullmatch(r"[\w.-]{1,80}", name):
                continue
            typ = api.get("types", {}).get(name) if key == "fields" else None
            items.append(f"{name} ({typ})" if typ else name)
        if items:
            groups.append(title + " " + names(items))
        else:
            missing.append(title)
    if groups:
        yield " · ".join(groups)
    if missing:
        yield "未确认 · " + "、".join(missing)


def response_contract(api):
    statuses = [s for s in api.get("statuses", []) if type(s) is int and 100 <= s <= 599]
    status = "、".join(f"HTTP {s}" for s in statuses) or "HTTP 状态未确认"
    if set(statuses) == {204}:
        yield status + " · 无响应体"
        if api.get("output"):
            yield "静态识别到返回字段，需核对与 204 的差异 · " + names(api["output"])
    else:
        yield status + " · 响应字段 " + names(api.get("output", []))
    if errors := [s for s in statuses if s >= 400]:
        yield "异常响应 · " + names(errors)


def handle_contract(info):
    if info.get("mode") == "window":
        yield (f"接收端 {code(info.get('receiver', ''))} · 句柄 {code(info.get('type', ''))}"
               f" · 消息 {code(info.get('message', ''))}")
        return
    params = ", ".join(p.split("=", 1)[0] for p in info.get("parameters", []))
    yield f"导出签名 {code(info['handler'] + '(' + params + ')')} · 返回 {code(info.get('result', ''))}"
    yield f"句柄参数 {code(info.get('argument', ''))} · 类型 {code(info.get('type', ''))}"
    for key, label in (("factories", "获取"), ("releases", "释放")):
        methods = [code(row["function"]) + " " + site(row) for row in info.get(key, [])]
        yield label + "候选 " + ("、".join(methods) or "未确认")


def interface(model, node):
    key = node["id"]
    info = node.get("api") or node.get("handle", {})
    evidence = next(iter(node.get("evidence", [])), {})
    handler = info.get("handler") or ""
    fn = model.handlers.get(key)
    title = signature(fn) if fn else code(handler)
    yield f"处理函数 {title} · {site(evidence)}"
    if meaning := note(node):
        yield meaning
    if node["kind"] == "api":
        yield from request_contract(info)
        yield from response_contract(info)
    else:
        yield from handle_contract(info)
    yield from model.transfers[key]
    if fn:
        for effect in model.effects[fn["id"]]:
            yield "副作用 · " + effect
    for flow in model.flows[key]:
        yield from flow_contract(model, flow)


def flow_contract(model, flow):
    yield "关联流程 " + model.labels[flow]
    for step in model.nodes[flow].get("evidence", []):
        if step.get("outcome") == "failure":
            yield f"流程失败分支 · {prose(step['role'])} · {site(step)}"
        elif re.search(r"[A-Za-z_]\w*(?:Error|Exception)\b", step["role"]):
            yield f"流程异常线索 · {prose(step['role'])} · {site(step)}"
    for effect in model.effects[flow]:
        yield "流程副作用 · " + effect


def public_contracts(model, node):
    for cls, fn in model.public[node["id"]]:
        prefix = cls["name"] + "." if cls else ""
        kind = {"class": "类方法", "static": "静态方法", "instance": "实例方法"}.get(fn.get("kind"), "函数")
        row = f"{kind} {signature(fn, prefix)} · {site(fn, cls['file'] if cls else None)}"
        if fn.get("purpose"):
            row += " · 项目地图 " + prose(fn["purpose"])
        yield "- " + row
        for effect in model.effects[fn["id"]]:
            yield "  - 副作用 · " + effect


def external_contracts(model):
    rows = []
    for kind, title in (("api", "HTTP 接口"), ("handle", "接收句柄")):
        if not model.groups[kind]:
            continue
        rows.extend(["", "## " + title])
        if kind == "api":
            rows.extend(["", "字段和状态按处理函数汇总。类型线索可能来自默认值。业务码与 HTTP 状态分开记录。"])
        for node in model.groups[kind]:
            rows.extend(["", "### " + model.labels[node["id"]], ""])
            rows.extend("- " + item for item in interface(model, node))
    return rows


def contracts(model):
    rows = ["## 契约范围", "",
            "以下依据源码声明与项目地图。未确认的字段、返回类型、异常和副作用仍需核对。"]
    rows.extend(external_contracts(model))
    if model.schemas:
        rows.extend(["", "## 传输对象", ""])
        for item in model.schemas.values():
            fields = [f"{f['name']} ({f['type']})" for f in item.get("fields", [])]
            desc = names(fields) if fields else code(item.get("valueType", ""))
            rows.append(f"- {code(item['name'])} · {desc} · {site(item)}")
    if any(model.public.values()):
        rows.extend(["", "## 自研公开函数与类方法", "",
                     "按公开命名筛选，包含显式构造函数。`=…` 表示有默认值。HTTP 处理函数见相应接口。"])
        for node in model.groups["local"]:
            if model.public[node["id"]]:
                rows.extend(["", "### " + model.labels[node["id"]], ""])
                rows.extend(public_contracts(model, node))
    if not (model.groups["api"] or model.groups["handle"] or any(model.public.values())):
        rows.extend(["", "尚未识别出 HTTP 接口、接收句柄或自研公开函数与类方法。"])
    return rows
