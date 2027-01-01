"""Describe the current implementation from a project-map snapshot. Never run project code."""
from collections import defaultdict, deque
from dataclasses import dataclass
from itertools import islice
import re

from pm_impact import impact
from pm_workspace import test_source
from pm_reading import catalog
from pm_text import Model, flow_steps, static_role
from pm_text_contracts import (code, handle_contract, names, note, prose, relative,
                               request_contract, response_contract, signature, site)
from pm_text_knowledge import knowledge_sections


def production(row):
    file = row["file"]
    return (relative(file) and not test_source(file)
            and not row.get("name", "").split(".")[-1].startswith("test_"))


def sample(items, limit, label):
    yield from items[:limit]
    if len(items) > limit:
        yield f"- 另有 {len(items) - limit} {label}未展开。"


def declaration(fn):
    cls = fn["name"].removesuffix(fn["record"]["name"])
    return signature(fn["record"], cls)


@dataclass
class Case:
    label: str
    actor: str
    scene: str
    observed: str
    source: str
    node: dict | None = None
    root: str | None = None
    trace: dict | None = None

    def wish(self, number):
        return (f"- R{number:03d} · 角色 {self.actor} · 场景与目标 {self.scene} · 已见结果 {self.observed}"
                f" · 来源 {self.source} · 意图及排除项待确认")


def python_stub(fn):
    """Reconstruct the Python calling convention, never the implementation or defaults."""
    record = fn.get("record")
    indent = ""
    owners = fn["name"].split(".")
    for owner in owners[:-1] if record else owners:
        yield f"{indent}class {owner}:"
        indent += "    "
    if not record:
        for field in fn["attributes"]:
            if field["kind"] != "property" and field["type"]:
                yield f"{indent}{field['name']}: {field['type'].replace('…', '...')}"
        yield indent + "..."
        return
    yield from python_function(record, indent)


def python_function(record, indent):
    head = signature(record).strip("`").removeprefix("async ").replace("…", "...")
    kind = record["kind"]
    if kind in ("static", "class"):
        yield f"{indent}@{kind}method"
    if kind in ("instance", "class"):
        receiver = "cls" if kind == "class" else "self"
        while receiver in head.partition("(")[2]:
            receiver = "_" + receiver
        head = head.replace("(", "(" + receiver + ("" if "()" in head else ", "), 1)
    prefix = "async " if record.get("isAsync") else ""
    yield f"{indent}{prefix}def {head}: ..."


@dataclass
class Check:
    action: str
    result: str
    fixture: str = ""
    assertions: tuple = ()


def acceptance(case, tests):
    """A response may have several branches. Never pair a status with an unrelated field."""
    api = (case.node or {}).get("api", {})
    statuses, fields = api.get("statuses", []), api.get("output", [])
    if statuses or fields:
        expected, assertions = [], []
        if statuses:
            expected.append("响应状态覆盖 " + "、".join(f"HTTP {n}" for n in statuses))
            assertions.extend(["statuses = ...  # 各请求实际返回的 HTTP 状态集合",
                               f"self.assertTrue({set_literal(statuses)} <= statuses)"])
        if fields:
            expected.append("各响应的字段并集包含 " + "、".join(fields))
            assertions.extend(["fields = ...  # 各响应的字段并集",
                               f"self.assertTrue({set_literal(fields)} <= fields)"])
        if 204 in statuses:
            expected.append("HTTP 204 响应无正文")
            assertions.extend(["body = ...  # 204 响应的原始字节", "self.assertEqual(body, b'')"])
        return Check(f"分别请求「{case.label.strip('`')}」，记录各次响应。",
                     "，".join(expected) + "。", "隔离外部副作用，按源码所见响应分支准备请求，触发条件和取值待核对。",
                     tuple(assertions))
    if tests:
        _, test, target = tests[0]
        return Check(f"执行已有测试「{test}」，记录实际调用。",
                     f"调用路径包含「{target}」。", "按测试声明准备隔离夹具，仅核对此调用路径，原断言和输入待核实。",
                     ("called = ...  # 按源码位置记录被调函数", f"self.assertIn({target!r}, called)"))
    return Check(f"读取「{case.source.strip('`')}」附近「{case.label.strip('`')}」的声明与关联位置。",
                 case.observed.replace("`", "") + "。")


def set_literal(values):
    return "{" + ", ".join(map(repr, values)) + "}"


def table_fields(node):
    """Keep field names only. Declarations can include defaults and SQL fragments."""
    if all(production(row) for row in node["evidence"]):
        for column in node["columns"]:
            name = column.split()[0]
            if name.isidentifier() and name.upper() not in {"CONSTRAINT", "PRIMARY", "UNIQUE", "CHECK", "FOREIGN"}:
                yield "    字段 " + name


def skeletons(case, fn, check, plan):
    node = case.node or {}
    if "attributes" in node:
        fn = node
    if fn:
        yield from ["```python", *python_stub(fn), "```"]
    elif node.get("handle", {}).get("mode") == "object":
        info = node["handle"]
        params = ", ".join(p.split("=", 1)[0] for p in info["parameters"])
        yield from ["```cpp", f"{info['result']} {info['handler']}({params});", "```"]
    elif node.get("kind") == "table":
        yield from ["```text", "表 " + case.label.strip("`"), *table_fields(node),
                    "    " + case.observed.replace("`", ""), "```"]
    else:
        # Neither an unbound route nor SQL evidence justifies inventing a callable.
        yield from ["```text", f"{case.label} · {case.observed}".replace("`", ""), "```"]
    yield ""
    if fn:
        yield from ["```python", "import unittest", "", f"class Contract{check.removeprefix('check_')}(unittest.TestCase):",
                    '    @unittest.skip("待接入项目的契约检查")', f"    def test_{check}(self):",
                    "        # " + plan.action]
        for row in plan.assertions or ("# " + plan.result, "..."):
            yield "        " + row
        yield "```"
    else:
        yield from ["```text", f"{check}（待接入项目测试框架）",
                    "    " + plan.action, "    核对 " + plan.result, "```"]


def production_classes(node):
    for cls in filter(production, node.get("classes", [])):
        methods = [fn for fn in cls["methods"] if not fn["name"].startswith("test_")]
        if len(methods) != len(cls["methods"]) and (not methods or cls["name"].startswith("Test")):
            continue
        yield dict(cls, methods=methods)


def implementation(data):
    """A single package can contain both application and fixture modules."""
    nodes = [dict(n, classes=list(production_classes(n)),
                  functions=list(filter(production, n.get("functions", []))))
             if n["kind"] == "local" else n for n in data["nodes"]]
    edges = [e for e in data["edges"] if e["kind"] not in ("route", "receiver") or production(e)]
    return dict(data, nodes=nodes, edges=edges)


class Draft(Model):
    """Keep function identities all the way from an entry to a test or a write."""

    def __init__(self, data):
        super().__init__(implementation(data))
        self.object_sites = data["architecture"].get("transfers", [])
        self.records, self.owners = {}, {}
        self.calls = defaultdict(dict)
        self.tests = {}
        for owner, item in catalog(data):
            if item["kind"] == "api" or (item["kind"] in ("method", "function") and "record" in item):
                self.records[item["id"]] = item
                self.owners[item["id"]] = owner
        self.has_tests = False
        for key, item in self.records.items():
            record = item.get("record", {})
            if record.get("testCandidate"):
                self.has_tests = True
            if not record or not production(item):
                continue
            for use in record["uses"]:
                caller = use.get("callerId") or use.get("functionId")
                if use["kind"] == "call" and caller in self.records and production(use):
                    self.calls[caller].setdefault(key, use)

    def modules(self):
        for node in self.groups["local"]:
            definitions = node.get("functions", []) + node.get("classes", [])
            if definitions:
                purpose = note(node) or static_role(self, node)
                yield f"- {self.labels[node['id']]} · {purpose} · {site(definitions[0])}"

    def goal(self, node, info):
        if links := self.flows[node["id"]]:
            return "地图标注 " + "、".join(prose(self.nodes[k]["summary"]) for k in links)
        if meaning := note(node):
            return meaning
        if node["kind"] == "handle":
            return "向接收端传递 " + self.labels[node["id"]]
        action = {"POST": "提交请求", "PUT": "请求更新", "PATCH": "请求局部修改",
                  "DELETE": "请求删除", "GET": "请求读取", "HEAD": "查询响应头", "OPTIONS": "查询可用操作"}
        subject = "通过 " + self.labels[node["id"]] + " " + action[info["method"]]
        if keys := info.get("routeArgs"):
            subject += "，按 " + names(keys) + " 定位资源"
        return subject

    def external_entries(self):
        nodes = self.groups["api"] + self.groups["handle"]
        roots = {key: fn["id"] for key, fn in self.handlers.items()}
        nodes.sort(key=lambda n: (n["kind"] != "api", roots.get(n["id"]) not in self.calls))
        for node in nodes:
            at = node["evidence"][0]
            info = node.get("api") or node["handle"]
            if not production(dict(at, name=info["handler"])):
                continue
            root = roots.get(node["id"])
            observed = "绑定处理函数 " + code(info["handler"])
            if statuses := info.get("statuses"):
                observed += "，源码可见 " + "、".join(f"HTTP {s}" for s in statuses)
            if output := info.get("output"):
                observed += "，响应字段包括 " + names(output)
            yield Case(self.labels[node["id"]], "外部调用方", self.goal(node, info), observed,
                       site(at), node, root, self.trace(root))

    def public_entry(self, root):
        fn, trace = self.records[root], self.trace(root)
        label = code(fn["name"])
        observed = "入口签名为 " + declaration(fn)
        if changes := self.effects[root]:
            observed += "，可见状态修改 " + changes[0]
        if len(trace) > 1:
            observed += "，存在对 " + code(self.records[list(trace)[1]]["name"]) + " 的调用"
        goal = ("地图标注 " + prose(fn["purpose"]) if fn.get("purpose")
                else "通过 " + label + " 使用 " + self.labels[self.owners[root]["id"]] + " 的公开能力")
        return Case(label, "模块调用方", goal, observed, site(fn), None, root, trace)

    def entries(self):
        """Group helpers under the first entry that already explains them."""
        seen = set()
        for case in self.external_entries():
            seen.update(case.trace)
            yield case
        public = [fn["id"] for group in self.public.values() for _, fn in group]
        called = {target for targets in self.calls.values() for target in targets}
        public.sort(key=lambda key: (key not in self.calls, key in called))
        for root in public:
            if root not in seen:
                case = self.public_entry(root)
                seen.update(case.trace)
                yield case

    def trace(self, root):
        """One shortest path to each displayed callee. Siblings are never sequenced."""
        if not root:
            return {}
        parents, queue = {root: None}, deque([root])
        while queue and len(parents) < 6:
            caller = queue.popleft()
            for target, use in sorted(self.calls.get(caller, {}).items(), key=lambda pair: pair[1]["line"]):
                if target not in parents:
                    parents[target] = caller, use
                    queue.append(target)
                    if len(parents) == 6:
                        break
        return parents

    def candidates(self, trace):
        if not self.has_tests:
            return
        seen = set()
        for key in trace:
            if key not in self.tests:
                self.tests[key] = impact(self.records, key, 0, 32)["items"]
            for entry in self.tests[key]:
                hops = entry["hops"]
                if (entry["kind"] != "test" or entry["id"] in seen or "continueAt" in entry
                        or len(hops) > 4 or any(h["kind"] != "call" for h in hops)):
                    continue
                seen.add(entry["id"])
                parts = [code(self.records[h["source"]]["name"]) + " " + site(h) for h in hops]
                target = self.records[key]
                end = code(target["name"]) + " " + site(target)
                yield " → ".join([*parts, end]), parts[0].replace("`", ""), end.replace("`", "")

    def behavior(self, case):
        node, root, trace = case.node, case.root, case.trace
        if trace is None:
            yield "数据定义或操作中，" + case.observed.replace("`", "") + "。"
        elif node:
            info = node.get("api") or node["handle"]
            label = self.labels[node["id"]].strip("`")
            yield f"入口「{label}」由「{code(info['handler']).strip('`')}」处理。"
        else:
            yield f"公开入口按「{declaration(self.records[root]).strip('`')}」接收调用。"
        if root:
            path = []
            key = next(reversed(trace))
            while trace[key]:
                caller, _ = trace[key]
                path.append(f"「{self.records[caller]['name']}」可调用「{self.records[key]['name']}」。")
                key = caller
            yield from reversed(path)

    def interface(self, node):
        key = node["id"]
        yield from contract(node)
        if meaning := note(node):
            yield "- " + meaning
        if flows := self.flows[key]:
            yield "- 关联流程 · " + "、".join(self.labels[k] for k in flows)
        yield from sample(["- 数据传输 · " + t for t in self.transfers[key]], 4, "项传输")

    def call_sites(self, case):
        trace = case.trace
        for key, call in trace.items():
            fn, owner = self.records[key], self.owners[key]
            prefix = "处理函数" if case.node else "公开入口"
            if call:
                caller, use = call
                prefix = f"调用 · {code(self.records[caller]['name'])} {site(use)} →"
            yield f"- {prefix} {self.labels[owner['id']]} · {declaration(fn)} · {site(fn)}"
            if fn.get("purpose"):
                yield "  - 地图说明 · " + prose(fn["purpose"])
            for text in sample(["- 副作用 · " + e for e in self.effects[key]], 3, "处副作用"):
                yield "  " + text
        remaining = {dest for key in trace for dest in self.calls.get(key, {})} - trace.keys()
        if remaining:
            yield f"- 另有 {len(remaining)} 个直接调用目标未展开。"

    def design(self, case, number):
        key = f"R{number:03d}"
        check = "check_" + key
        tests = list(islice(self.candidates(case.trace or {}), 2))
        plan = acceptance(case, tests)
        yield f"### D{number:03d} {key} {case.label}"
        yield ""
        if case.trace is None:
            yield f"- 数据依据 · {case.observed} · {case.source}"
        else:
            if case.node:
                yield from self.interface(case.node)
            yield from self.call_sites(case)
        for path, _, _ in tests:
            yield "- 候选测试 · " + path
        yield ""
        yield "行为与候选验收（未运行）" if plan.fixture else "行为与候选验收（仅核对静态证据，未运行）"
        yield ""
        yield "```pseudocode"
        yield from self.behavior(case)
        yield ""
        yield f"test {check}:"
        if plan.fixture:
            yield "    given:"
            yield "        " + plan.fixture
        yield "    when:"
        yield "        " + plan.action
        yield "    then:"
        yield "        验证" + plan.result
        yield "```"
        yield ""
        yield "源码骨架与候选测试骨架"
        yield ""
        yield from skeletons(case, self.records.get(case.root), check, plan)


def contract(node):
    at = node["evidence"][0]
    info = node.get("api") or node["handle"]
    handler = code(info["handler"])
    if node["kind"] == "api":
        registered = site(dict(at, line=info["registered"]))
        yield f"- 路由 {registered} → {handler} · {site(at)}"
        yield from ("- " + row for row in request_contract(info) if not row.startswith("未确认"))
        yield from ("- " + row for row in response_contract(info))
    else:
        yield f"- 接收端 {handler} · {site(at)}"
        yield from ("- " + row for row in handle_contract(info))


def use_cases(cases):
    names = []
    for number, case in enumerate(cases, 1):
        if case.node and case.trace is not None:
            info = case.node.get("api") or case.node["handle"]
            name = info["handler"].replace(".", "_")
            names.append(f"R{number:03d}_{name}" if name.isidentifier() else f"R{number:03d}")
    if names:
        yield from ["", "**外部用例模型**", "", "```uml", "class 当前系统(System):", "    ...", "",
                    "class 外部调用方(Actor):"]
        yield from ("    参与 " + name for name in names)
        for name in names:
            yield from ["", f"class {name}(UseCase):", "    属于 当前系统"]
        yield "```"


def table_points(model):
    """SQL sites only identify the table and file. Do not attach them to nearby functions."""
    for table in model.groups["table"]:
        roles = {}
        for row in table["evidence"]:
            if production(row):
                roles.setdefault(row["role"], site(row))
        if roles:
            label = model.labels[table["id"]]
            sites = "、".join(f"{prose(role)} {at}" for role, at in roles.items())
            yield Case(label, "数据使用方待确认", "核对数据表 " + label + " 的使用范围",
                       f"表 {label} 可见{prose(next(iter(roles)))}操作或声明", next(iter(roles.values())), table), f"表 {label} · {sites}"


def class_points(model):
    for module in model.groups["local"]:
        for cls in module["classes"]:
            if attrs := cls["attributes"]:
                fields = names(attr["name"] for attr in attrs[:8])
                if len(attrs) > 8:
                    fields += f" 等 {len(attrs)} 项"
                label = code(cls["name"])
                yield Case(label, "模块调用方", "通过 " + label + " 表达数据",
                           f"类 {label} 声明成员 {fields}", site(cls), cls), f"类 {label} · 成员 {fields} · {site(cls)}"


def open_questions(model, entries, points, has_tests):
    if not model.groups["flow"]:
        yield "尚无与本次图修订匹配的业务流程标注，需确认业务目标和分支条件。"
    if not entries:
        yield "未识别到业务入口，需核对启动方式和调用方。"
    elif not entries[0].node:
        yield "未识别到外部接口，公开签名是否为业务入口仍待确认。"
    if not points:
        yield "未识别到数据表或类成员，需核对数据存储与状态变化。"
    if not has_tests:
        yield "未确认与所列入口相关的测试调用，需核对测试位置和断言。"
    yield "权限、失败处理、事务边界和运行结果需结合源码与实测记录核对。"


def requirements(data, cases):
    project = prose(data["project"]) if relative(data["project"]) else "当前项目"
    rows = [f"# {project} 设计稿", "", "**未确认草稿** · 依据静态证据反推，未运行项目或测试。"
            "业务意图和候选验收均待确认，不代表需求确认或设计批准。",
            "", "图修订 " + code(data["architecture"]["stamp"]), "", "## 需求分析（/wish）", "",
            "范围限于源码已见能力。角色和目标属于推断，具体权限、失败体验及排除项需另行核对。", ""]
    if guide := data.get("guide"):
        rows.extend(["项目地图导读 · " + prose(guide["summary"]), ""])
    rows.extend(case.wish(number) for number, case in enumerate(cases, 1))
    return rows


def overview(model, cases, points):
    rows = ["", "## 建模与详细设计（/design）", "",
            "箭头表示静态映射或调用，不确定分支条件和执行顺序。每个入口最多列两条测试线索，"
            "断言、覆盖范围与运行结果均待核对。骨架省略实现和默认值。"]
    rows.extend(use_cases(cases))
    for flow in model.groups["flow"]:
        rows.extend(["", "**业务流程（地图标注）** · " + model.labels[flow["id"]], "",
                     prose(flow["summary"]), "", *flow_steps(model, flow)])
        rows.extend("- 标注副作用 · " + effect for effect in model.effects[flow["id"]])
    modules = list(model.modules())
    if modules:
        rows.extend(["", "**模块职责**", "", *sample(modules, 12, "个模块")])
    if points:
        rows.extend(["", "**数据与状态**", "", "每种表操作列一处源码位置，是否实际执行仍待确认。", "",
                     *sample(["- " + item for _, item in points], 10, "项数据定义或访问")])
    return rows


def knowledge(snapshot):
    sections = knowledge_sections(snapshot.root, snapshot.data, snapshot.annotations)
    notes = dict.fromkeys(row for section in sections.values() for row in section if row.startswith("- "))
    if not notes:
        return []
    conflicts, other = [], []
    for text in notes:
        (conflicts if "差异待核对" in text else other).append(text)
    return ["", "## 项目知识与差异", "", *conflicts, *sample(other, 10, "条项目说明")]


def inventory(data):
    model = Draft(data)
    entries = list(model.entries())
    points = [*table_points(model), *class_points(model)]
    return model, entries, points, entries or [case for case, _ in points]


def business_groups(model, cases):
    """Use explicit map links, or a public declaration at the exact annotated site."""
    public = defaultdict(list)
    for flow in model.groups["flow"]:
        for step in flow["evidence"]:
            public[step["file"], step["line"]].append((flow["id"], step.get("links", [])))
    groups = defaultdict(dict)
    for number, case in enumerate(cases, 1):
        links = ()
        if case.node and case.trace is not None:
            links = model.flows.get(case.node["id"], ())
        elif case.root:
            fn = model.records[case.root]
            matches = public.get((fn["file"], fn["line"]), ())
            links = [k for k, ids in matches if not ids or model.owners[case.root]["id"] in ids]
        # Unannotated cases remain distinct even if their labels or handlers coincide.
        for key in links or (number,):
            groups[key][f"R{number:03d}"] = case
    for key, members in groups.items():
        yield model.nodes.get(key), members


def compact(values, limit=4, separator="、"):
    items = list(dict.fromkeys(values))
    return separator.join(items[:limit]) + (f"（共 {len(items)} 项）" if len(items) > limit else "")


def annotated_facts(flow, facts):
    steps = flow["evidence"]
    facts["流程"].append("地图标注 · " + prose(flow["summary"][:120]).rstrip("。"))
    actions = [prose(step["title"][:60]) for step in steps if not step.get("outcome")]
    if actions:
        facts["流程"].append("已标注的步骤包括" + compact(actions))
    for step in steps:
        for path in step["next"]:
            if path["label"]:
                target = steps[path["to"] - 1]
                facts["规则与例外"].append(f"标注分支「{prose(path['label'][:40])}」对应「{prose(target['title'][:60])}」")
        if step.get("outcome") == "failure":
            facts["规则与例外"].append("标注失败情形 · " + prose(step["role"][:80]))
        elif step.get("outcome") == "success":
            facts["结果"].append("标注成功情形 · " + prose(step["role"][:80]))


def transfer_facts(model, transfers, node, facts, prefix=""):
    for row in transfers.get(node.get("id"), ()):
        obj = model.schemas[row["objectId"]]
        kind, name = row["kind"], code(obj["name"])
        if kind == "request" and obj.get("valueKind") == "path" and obj["name"] in node.get("api", {}).get("routeArgs", []):
            continue
        facts["业务对象"].append(prefix + "传输对象 " + name)
        if kind == "response":
            facts["结果"].append(prefix + "可返回 " + name)
        elif kind in ("write", "delete"):
            target = model.nodes[row["target"]]
            table = "，目标表为 " + model.labels[target["id"]] if target["kind"] == "table" else ""
            action = "写入" if kind == "write" else "删除"
            facts["结果"].append(prefix + "地图标注的" + action + "操作涉及 " + name + table)


def api_facts(api, facts, prefix):
    """Keep request checks, error codes and response fields independent."""
    inputs = [*api.get("routeArgs", ()), *api.get("fields", ()), *api.get("query", ())]
    if inputs:
        facts["业务对象"].append(prefix + "输入字段 " + names(inputs[:5]))
    if required := [k for k in api.get("required", []) if re.fullmatch(r"[\w.-]{1,80}", k)]:
        facts["规则与例外"].append(prefix + "可见缺项检查 " + names(required[:5]))
    for key, title, error in (("规则与例外", "异常响应", True), ("结果", "响应状态", False)):
        statuses = [f"HTTP {s}" for s in api.get("statuses", []) if (s >= 400) == error]
        if statuses:
            facts[key].append(prefix + title + " " + compact(statuses) + ("，具体条件待确认" if error else ""))
    if output := api.get("output"):
        facts["结果"].append(prefix + "各响应的字段并集包括 " + names(output[:5]))


def call_facts(model, case, facts, prefix, classes):
    node = case.node or {}
    info = node.get("api") or node.get("handle", {})
    helpers = [model.records[key]["name"] for key, call in case.trace.items() if call]
    if helpers:
        facts["流程"].append(prefix + "辅助调用线索包括 " + names(helpers[:3]))
    elif handler := info.get("handler"):
        facts["流程"].append(prefix + "由 " + code(handler) + " 接收")
    for key in case.trace:
        if label := classes.get(model.records[key].get("classId")):
            facts["业务对象"].append(prefix + "相关类 " + label + "，业务含义待确认")
        for effect in model.effects.get(key, ()):
            facts["结果"].append(prefix + "可能" + effect)
    if test := next(model.candidates(case.trace), None):
        facts["测试"].append(prefix + code(test[1]) + " 涉及 " + code(test[2]))


def entry_facts(model, case, facts, prefix, classes, transfers):
    node = case.node or {}
    before = len(facts["业务对象"])
    transfer_facts(model, transfers, node, facts, prefix)
    if case.trace is None:
        facts["业务对象"].append(("表 " if node.get("kind") == "table" else "类 ") + case.label)
        facts["流程"].append("仅有数据定义或访问线索，业务流程待确认")
        return
    facts["参与者"].append(case.actor)
    api = node.get("api", {})
    action = "请求 " if api else "收到 " if node.get("handle", {}).get("mode") == "window" else "调用 "
    facts["触发"].append(prefix + action + case.label)
    if api:
        api_facts(api, facts, prefix)
    call_facts(model, case, facts, prefix, classes)
    if case.root and len(facts["业务对象"]) == before:
        # The scanner omits method receivers and masks defaults in this exact declaration.
        args = declaration(model.records[case.root]).partition("(")[2].partition(")")[0].replace("=…", "")
        if len(args) <= 160 and re.match(r"(?:\*, )?(?!self\b|cls\b)[^\W\d]\w*", args):
            facts["业务对象"].append(prefix + "入口参数 " + code(args) + "，业务含义待确认")


def business_transfers(model):
    transfers = defaultdict(list)
    for row in model.object_sites:
        obj = model.schemas[row["objectId"]]
        if production(row) and production(obj) and row["kind"] != "view":
            for key in (row["source"], row["target"], row.get("flowId")):
                if key and model.nodes[key]["kind"] in ("api", "handle", "flow"):
                    transfers[key].append(row)
    return transfers


def flow_facts(model, flow, group, classes, transfers):
    notes, facts = defaultdict(list), defaultdict(list)
    first = next(iter(group.values()))
    if flow:
        title = prose(flow["name"][:80])
        annotated_facts(flow, notes)
        transfer_facts(model, transfers, flow, notes)
    elif first.trace is None:
        title = first.label + " 数据对象线索（流程待确认）"
    else:
        purpose = (first.node or {}).get("ai", {}).get("what") or model.records.get(first.root, {}).get("purpose")
        title = prose(purpose[:80]) + "（地图标注）" if purpose else first.label + "（业务目标待确认）"
    for label, case in group.items():
        prefix = label + " " if len(group) > 1 else ""
        entry_facts(model, case, facts, prefix, classes, transfers)
    return title, notes, facts


def business_model(prepared) -> str:
    """Render only the selected cases, retaining their /wish numbering and source sites."""
    model, _, points, cases = prepared
    if not cases:
        return ""
    classes = {case.node["id"]: case.label for case, _ in points if "attributes" in case.node}
    transfers = business_transfers(model)

    rows = ["## 业务建模（/business-model）",
            "依据静态线索整理。具体角色、业务目标、执行顺序及实际结果待确认。响应状态与字段分别汇总。"]
    for number, (flow, group) in enumerate(business_groups(model, cases), 1):
        title, notes, facts = flow_facts(model, flow, group, classes, transfers)
        rows.extend([f"### B{number:03d} {title}", "**关联需求** " + "、".join(group)])
        for key in ("参与者", "触发", "业务对象", "流程", "规则与例外", "结果"):
            # A long list of annotated branches must not hide a source-backed error response.
            parts = (compact(items[key], separator="。") for items in (notes, facts))
            text = "。".join(filter(None, parts)) or "待确认"
            if key == "规则与例外" and facts["测试"]:
                text += "。静态测试线索（未运行） " + compact(facts["测试"], 2)
            rows.append(f"**{key}** {text}")
        rows.append("**来源** " + "、".join(dict.fromkeys(case.source for case in group.values())))
    return "\n\n".join(rows)


def render(snapshot, prepared=None) -> str:
    prepared = prepared or inventory(snapshot.data)
    model, entries, points, cases = prepared
    if not cases:
        return ""
    rows = requirements(snapshot.data, cases)
    rows.insert(rows.index("## 需求分析（/wish）"), business_model(prepared) + "\n")
    rows.extend(overview(model, cases, points))
    for number, case in enumerate(cases, 1):
        rows.extend(["", *model.design(case, number)])
    rows.extend(knowledge(snapshot))
    has_tests = any(row.startswith("- 候选测试 · ") for row in rows)
    rows.extend(["", "## 待确认", ""])
    rows.extend("- " + text for text in open_questions(model, entries, points, has_tests))
    return "\n".join(rows) + "\n"
