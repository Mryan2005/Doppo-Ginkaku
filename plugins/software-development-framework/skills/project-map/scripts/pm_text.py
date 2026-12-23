"""Pure Markdown views of one annotated project graph."""
from collections import Counter, defaultdict
import re

from pm_text_contracts import code, contracts, names, note, prose, relative, site
from pm_transfer_notes import KINDS
from pm_mermaid import charts

NAMES = ("系统架构图.md", "模块职责.md", "接口契约.md")


def label(node, repeated):
    name = node["name"]
    if node["kind"] == "api":
        api = node["api"]
        method = api.get("method") or name.partition(" ")[0]
        path = re.split("[?#]", api.get("path", ""))[0]
        name = method + " " + path
    elif node["kind"] == "local" and repeated:
        path = node["id"].removeprefix("local:")
        if relative(path):
            name = path
    return code(name)


def functions(node):
    for fn in node.get("functions", []):
        yield None, fn
    for cls in node.get("classes", []):
        for fn in cls.get("methods", []):
            yield cls, fn


def is_public(cls, fn):
    if fn.get("testCandidate") or fn.get("apiIds"):
        return False
    if cls and any(part.startswith("_") for part in cls["name"].split(".")):
        return False
    return not fn["name"].startswith("_") or (cls and fn["name"] == "__init__")


class Model:
    """Index evidence once. No joins by similar function, module or path names."""

    def __init__(self, data):
        self.nodes = {n["id"]: n for n in data["nodes"]}
        counts = Counter(n["name"] for n in data["nodes"])
        self.labels = {k: label(n, counts[n["name"]] > 1) for k, n in self.nodes.items()}
        self.groups = defaultdict(list)
        self.relations = defaultdict(dict)
        self.details = defaultdict(lambda: defaultdict(dict))
        self.exchange = defaultdict(dict)
        self.access = defaultdict(dict)
        self.mapped = set()
        self.flows = defaultdict(dict)
        self.effects = defaultdict(list)
        self.public = defaultdict(list)
        self.handlers = {}
        self.transfers = defaultdict(list)
        self.schemas = {s["id"]: s for s in data["architecture"].get("transferObjects", [])}
        for node in self.nodes.values():
            self.groups[node["kind"]].append(node)
        self.index_links(data["edges"])
        self.index_access()
        self.index_transfers(data["architecture"].get("transfers", []))
        owners = {}
        for node in self.groups["local"]:
            for file in node.get("files", []):
                owners[file] = node["id"] if file not in owners else None
        for node in self.groups["local"]:
            self.symbols(node, owners)
            self.member_effects(node)

    def index_links(self, edges):
        for flow in self.groups["flow"]:
            for step in flow.get("evidence", []):
                for key in step.get("links", []):
                    self.flows[key][flow["id"]] = None
        for edge in edges:
            self.edge(edge)
        for node in self.groups["api"] + self.groups["handle"]:
            key = node["id"]
            info = node.get("api") or node.get("handle", {})
            if key not in self.mapped and info.get("handler"):
                row = next(iter(node.get("evidence", [])), {})
                self.connect("入口映射", self.labels[key] + " → " + code(info["handler"]), row)

    def index_access(self):
        for (a, b, _), ops in self.access.items():
            left, right = self.labels[a], self.labels[b]
            example = next(iter(ops.values()))
            self.connect("数据访问、映射与表关系", f"{left} → {right} · {names(ops)}", example)
            if self.nodes[b]["kind"] == "local":
                self.detail(a, "下游访问", right, example)
                self.detail(b, "上游访问者", left, example)
            else:
                self.detail(a, "数据", f"{right} · {names(ops)}", example)
        known = {b for _, b, _ in self.access}
        for table in self.groups["table"]:
            if table["id"] not in known and table.get("evidence"):
                row = table["evidence"][0]
                self.connect("数据访问、映射与表关系", self.labels[table["id"]] + " · " + code(row.get("role", "数据表")), row)

    def index_transfers(self, rows):
        for row in rows:
            self.transfer(row)
        for (a, b, source, target, kind), objects in self.exchange.items():
            row = next(iter(objects.values()))
            left = self.labels[a] + (" " + code(source) if source else "")
            right = self.labels[b] + (" " + code(target) if target else "")
            text = KINDS[kind] + " " + names(objects)
            link = f"{left} → {right} · {text}"
            self.connect("数据传递", link, row)
            for key in dict.fromkeys((a, b)):
                if self.nodes[key]["kind"] in ("api", "handle"):
                    self.transfers[key].append(link + " · " + site(row))
                elif a == b:
                    self.detail(key, "内部传递", link, row)
                elif key == a:
                    self.detail(key, "传出", right + " · " + text, row)
                else:
                    self.detail(key, "传入", left + " · " + text, row)

    def connect(self, section, text, row):
        # Collapse repeated sites for the same relationship, keeping a concrete source.
        self.relations[section].setdefault(text, site(row))

    def detail(self, key, section, text, row):
        self.details[key][section].setdefault(text, site(row))

    def edge(self, edge):
        a, b, kind = edge["source"], edge["target"], edge["kind"]
        left, right = self.labels[a], self.labels[b]
        if kind == "business":
            if self.nodes[a]["kind"] == "flow":
                self.flows[b][a] = None
            elif self.nodes[b]["kind"] == "flow":
                self.flows[a][b] = None
        elif kind in ("receiver", "route"):
            self.mapped.add(a)
            handler = code(edge.get("label", ""))
            self.connect("入口映射", f"{left} → {right} · {handler}", edge)
            self.detail(b, "入口", f"{left} → {handler}", edge)
        elif kind == "import":
            self.connect("模块导入", f"{left} → {right}", edge)
            self.detail(a, "导入依赖", right, edge)
            self.detail(b, "被导入", left, edge)
        elif kind == "dependency":
            self.connect("包依赖", f"{left} → {right}", edge)
        elif kind in ("access", "relation"):
            op = edge.get("label") or ("表关联" if kind == "relation" else "访问")
            self.access[a, b, kind].setdefault(op, edge)

    def transfer(self, row):
        a, b = row["source"], row["target"]
        obj = self.schemas[row["objectId"]]
        kind = row["kind"]
        # Retain method names for intra-module paths so their direction stays meaningful.
        source, target = (row["fromFunction"], row["toFunction"]) if a == b else ("", "")
        self.exchange[a, b, source, target, kind].setdefault(obj["name"], row)
        if kind in ("write", "delete"):
            flow = row.get("flowId", a)
            if self.nodes[flow]["kind"] == "flow":
                text = f"{self.labels[a]} → {self.labels[b]} · {KINDS[kind]} {code(obj['name'])}"
                self.effects[flow].append(text + " · " + site(row))

    def symbols(self, node, owners):
        key = node["id"]
        for cls, fn in functions(node):
            if is_public(cls, fn):
                self.public[key].append((cls, fn))
            for api in fn.get("apiIds", []):
                self.handlers[api] = fn
            name = (cls["name"] + "." if cls else "") + fn["name"]
            for use in fn.get("uses", []):
                source = owners.get(use["file"])
                if use["kind"] != "call" or not source:
                    continue
                left = self.labels[source] + " " + code(use["who"])
                right = self.labels[key] + " " + code(name + "()")
                self.connect("函数调用", f"{left} → {right}", use)
                if source != key:
                    self.detail(source, "下游调用", right, use)
                    self.detail(key, "上游调用者", left, use)

    def member_effects(self, node):
        for cls in node.get("classes", []):
            for attr in cls.get("attributes", []):
                for use in attr.get("uses", []):
                    caller = use.get("callerId") or use.get("functionId")
                    if caller and use["kind"] in ("write", "mutate"):
                        field = code(cls["name"] + "." + attr["name"])
                        self.effects[caller].append(f"修改 {field} · {site(use)}")


def flow_steps(model, flow):
    for number, step in enumerate(flow.get("evidence", []), 1):
        text = prose(step["role"])
        links = [model.labels[k] for k in step.get("links", [])]
        if links:
            text += " · 涉及 " + "、".join(links)
        paths = [(prose(p["label"]) + " " if p.get("label") else "") + f"→ 步骤 {p['to']}"
                 for p in step.get("next", []) if type(p.get("to")) is int]
        if paths:
            text += " · " + "，".join(paths)
        if outcome := {"success": "成功", "failure": "失败"}.get(step.get("outcome")):
            text += " · " + outcome
        yield f"{number}. {text} · {site(step)}"


def overview(model):
    """One explicit path per business area. Never splice edges from different steps."""
    rooms = set()
    for flow in model.groups["flow"]:
        steps = flow.get("evidence", [])
        room = flow.get("room") or flow["id"]
        if not steps or room in rooms:
            continue
        entries = [k for k in steps[0].get("links", []) if model.nodes[k]["kind"] in ("api", "handle")]
        if not entries:
            continue
        rooms.add(room)
        parts, seen = [], set()
        number = 1
        while number not in seen and 1 <= number <= len(steps):
            seen.add(number)
            step = steps[number - 1]
            parts.append(prose(step.get("title") or step["role"]))
            paths = step.get("next", [])
            if not paths:
                break
            if len(parts) == 6:
                parts.append("…")
                break
            if paths[0].get("label"):
                parts[-1] += "（" + prose(paths[0]["label"]) + "）"
            number = paths[0]["to"]
        yield (f"- {model.labels[entries[0]]} · {model.labels[flow['id']]} · "
               + " → ".join(parts) + " · " + site(steps[0]))
        if len(rooms) == 5:
            return


def system_overview(model):
    counts = [f"{title} {len(model.groups[k])}" for k, title in (
        ("api", "HTTP 接口"), ("handle", "接收句柄"), ("flow", "业务流程"),
        ("local", "项目模块"), ("table", "数据表")) if model.groups[k]]
    rows = ["## 系统总览", "", " · ".join(counts) or "当前图未识别到项目入口、流程、模块或数据表。"]
    if examples := list(overview(model)):
        rows.extend(["", "### 入口与业务路径示例", "", *examples])
    elif not model.relations["入口映射"]:
        rows.extend(["", "尚无可确认的入口与处理函数映射。"])
    for group, title in (("local", "项目模块"), ("table", "数据表"),
                         ("framework", "框架"), ("library", "第三方包")):
        labels = [model.labels[n["id"]] for n in model.groups[group]]
        if labels:
            rows.extend(["", "### " + title, ""])
            rows.extend("- " + "、".join(labels[i:i+6]) for i in range(0, len(labels), 6))
    return rows


def architecture(model):
    rows = system_overview(model)
    rows.extend(["", "## 静态关系与标注", "",
                 "箭头按各节标明的关系读取。同组关系列出一处示例。导入和映射不能证明运行时调用。"])
    for section in ("入口映射", "函数调用", "模块导入", "包依赖", "数据访问、映射与表关系", "数据传递"):
        if entries := model.relations[section]:
            rows.extend(["", "### " + section, ""])
            rows.extend(f"- {text} · {where}" for text, where in entries.items())
    if not model.relations["函数调用"]:
        rows.extend(["", "尚无可确认的函数调用关系。"])
    rows.extend(["", "## 业务流程（项目地图）"])
    if not model.groups["flow"]:
        rows.extend(["", "尚无与本次图修订匹配的业务步骤。"])
    for flow in model.groups["flow"]:
        rows.extend(["", "### " + model.labels[flow["id"]], ""])
        if flow.get("summary"):
            rows.extend([prose(flow["summary"]), ""])
        if flow.get("evidence"):
            diagrams = charts(flow["evidence"])
            if diagrams["general"] == diagrams["detail"]:
                rows.extend(["#### 泛流程图与细节流程图（相同）", "", diagrams["detail"], ""])
            else:
                rows.extend(["#### 泛流程图", "", diagrams["general"], "",
                             "#### 细节流程图", "", diagrams["detail"], ""])
        rows.extend(flow_steps(model, flow))
    return rows


def static_role(model, node):
    """Summarize observed implementation responsibilities without inferring business intent."""
    key = node["id"]
    roles = []
    if entries := model.details[key]["入口"]:
        roles.append(f"处理 {len(entries)} 个接口入口")
    if classes := node.get("classes"):
        roles.append("定义类 " + names(cls["name"] for cls in classes))
    if model.public[key]:
        roles.append(f"提供 {len(model.public[key])} 个公开函数或方法")
    return "源码可见 · " + "，".join(roles) if roles else "业务职责待确认"


def module_outline(model, node):
    yield "- 职责 · " + (note(node) or static_role(model, node))
    positions = {}
    for e in node.get("evidence", [])[:1] + node.get("classes", []) + node.get("functions", []):
        positions.setdefault(e["file"], site(e))
    for file in node.get("files", []):
        positions.setdefault(file, site(dict(file=file)))
    yield "- 位置 · " + ("、".join(positions.values()) or "未确认")


def modules(model):
    rows = ["## 自研模块", ""]
    if not model.groups["local"]:
        return rows + ["尚未识别出自研模块，职责和上下游待确认。"]
    rows.append("职责引用项目地图。按调用、导入和数据流向分别列出上下游，每组保留一处示例。未列出的入口和上下游尚待确认。")
    for node in model.groups["local"]:
        key = node["id"]
        rows.extend(["", "### " + model.labels[key], "", *module_outline(model, node)])
        if flows := model.flows[key]:
            rows.append("- 参与流程 · " + "、".join(model.labels[f] for f in flows))
        details = model.details[key]
        if model.public[key]:
            symbols = [(cls["name"] + "." if cls else "") + fn["name"] for cls, fn in model.public[key]]
            rows.append("- 公开入口 · " + names(symbols))
        for title in ("入口", "上游调用者", "下游调用", "上游访问者", "下游访问",
                      "导入依赖", "被导入", "数据", "传入", "传出", "内部传递"):
            if items := details[title]:
                rows.append(f"- {title} · " + "、".join(items) + " · " + next(iter(items.values())))
    return rows


def documents(data, sections=None):
    """Insert pre-rendered, escaped knowledge lines immediately below each header."""
    model = Model(data)
    project = data["project"] if relative(data["project"]) else "未确认"
    title = f"项目 {code(project)} · 图修订 {code(data['architecture']['stamp'])}"
    docs = {}
    for name, render in zip(NAMES, (architecture, modules, contracts)):
        knowledge = (sections or {}).get(name, [])
        rows = ["# " + name[:-3], "", title, "", *knowledge, *render(model)]
        docs[name] = "\n".join(rows).rstrip() + "\n"
    return docs
