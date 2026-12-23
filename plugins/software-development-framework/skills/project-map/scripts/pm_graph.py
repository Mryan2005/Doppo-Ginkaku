"""One evidence graph for the CLI, exported report and live view."""
from collections import defaultdict, deque
from hashlib import sha256
import json
from pathlib import Path
import sys

from pm_arch import inspect_architecture
from pm_classes import describe_symbols
from pm_reading import add_guide
from pm_index import SourceIndex
from pm_impact import mark_entries
from pm_packages import Requirement, InvalidRequirement, canon, read_catalog, requirement_status
from pm_sources import CLIENTS, NATIVE, OTHER, OTHER_SOURCES, SOURCES, inventory, resolve
from pm_clients import link_clients
from pm_languages import extend_graph, relative_imports

FRAMEWORKS = {"flask", "scrapy", "django", "fastapi", "tornado", "starlette", "twisted",
              "pyqt5", "pyqt6", "pyside2", "pyside6", "pyramid", "sanic", "streamlit",
              "celery", "pytest", "pytorch", "torch", "tensorflow"}
ALIASES = {"bs4": "beautifulsoup4", "PIL": "pillow", "cv2": "opencv-python", "sklearn": "scikit-learn",
           "yaml": "pyyaml", "flask_cors": "flask-cors", "dotenv": "python-dotenv", "jwt": "pyjwt"}
LAYERS = ["界面接口", "业务逻辑", "数据访问", "基础设施"]
KINDS = {"local": "自研包", "framework": "框架", "library": "第三方包", "stdlib": "标准库", "unknown": "待确认",
         "api": "API", "handle": "接口句柄", "flow": "业务流程", "table": "数据表"}


def manifests(files, warn):
    for file in files:
        name = Path(file).name
        if name in OTHER:
            warn(file, 0, f"已识别 {OTHER[name]}，未解析该清单的包版本和间接依赖")
        elif (not file.endswith(SOURCES + CLIENTS + OTHER_SOURCES) or name == "setup.py") and name not in ("RECORD", "top_level.txt"):
            yield file


class Packages:
    """Resolve module and distribution identities once per source snapshot."""

    def __init__(self, index, catalog, aliases, warn):
        self.units = index.units
        self.roots = {p.split("/")[0] for p in self.units}
        self.catalog = catalog
        self.aliases = aliases
        self.warn = warn
        self.nodes = {}
        for key, entries in sorted(catalog.items()):
            if any(d["kind"] != "installed" for d in entries):
                self.dist(key)

    def node(self, key, name, kind, declarations=None):
        if key not in self.nodes:
            self.nodes[key] = dict(id=key, name=name, kind=kind, declarations=declarations or [])
        return self.nodes[key]

    def local(self, path):
        return self.node("local:" + path, path.split("/")[-1], "local")

    def dist(self, key, title=None):
        entries = self.catalog.get(key, [])
        name = entries[0]["name"] if entries else title or key
        return self.node("dist:" + key, name, "framework" if key in FRAMEWORKS else "library", entries)

    def resolve_import(self, module, target, depth, member, line):
        part = target.split(".")[0]
        if part == "__future__":
            return None
        own = None
        if member and member != "*":
            own = resolve(module, ".".join(filter(None, (target, member))), depth, self.units)
        own = own or resolve(module, target, depth, self.units)
        if own:
            return self.local(own)
        if depth or part in self.roots:
            self.warn(module + ".py", line, f"本地导入路径未确认：{target or member}")
            return None
        if part in sys.stdlib_module_names:
            return self.node("stdlib:" + part, part, "stdlib")
        choices = self.aliases.get(part, ())
        if len(choices) > 1:
            self.warn(module + ".py", line, f"{part} 对应多个发行包")
            return self.node("unknown:" + part, part, "unknown")
        key = next(iter(choices), ALIASES.get(part, canon(part)))
        return self.dist(key, part if key == canon(part) else key)

    def imports(self, index, definitions):
        seen = set()
        for module, unit in index.units.items():
            file = module + ".py"
            definitions["local:" + unit].append(file)
            origin = self.local(unit)
            classes, functions = index.declarations(file)
            if functions:
                origin.setdefault("functions", []).extend(functions)
            if classes:
                origin.setdefault("classes", []).extend(classes)
            for target, depth, member, line in index.rows[file]["imports"]:
                dest = self.resolve_import(module, target, depth, member, line)
                if dest is None or dest is origin:
                    continue
                identity = (origin["id"], dest["id"], file, line)
                if identity not in seen:
                    seen.add(identity)
                    yield dict(source=origin["id"], target=dest["id"], kind="import",
                               file=file, line=line, module=target or member)

    def dependency(self, key, raw, condition, file, version):
        try:
            req = Requirement(raw)
        except InvalidRequirement:
            self.warn(file, 0, "无法解析包的依赖条件")
            return None
        # Do not turn every optional test/doc extra into a project dependency.
        if req.marker and "extra" in str(req.marker):
            extras = {x for d in self.catalog[key] for x in d["extras"]}
            if not any(req.marker.evaluate({"extra": x}) for x in extras or {""}):
                return None
        dest = self.dist(canon(req.name), req.name)
        marker = condition or str(req.marker or "")
        state, conflict = requirement_status(req, dest["declarations"], file, marker)
        public = any(d.get("public") and d["file"] == file and d["version"] == version
                     for d in self.catalog[key])
        edge = dict(source="dist:" + key, target=dest["id"], kind="dependency", file=file,
                    line=0, spec=str(req.specifier), version=version, marker=marker, state=state,
                    origin="PyPI" if public else "local")
        if conflict:
            edge.update(actual=conflict["version"], line=conflict["line"], file=conflict["file"])
        return edge

    def dependencies(self, links):
        queue = deque(k[5:] for k in self.nodes if k.startswith("dist:"))
        visited, seen = set(), set()
        while queue:
            key = queue.popleft()
            if key in visited:
                continue
            visited.add(key)
            for spec in links.get(key, []):
                edge = self.dependency(key, *spec)
                if edge is None:
                    continue
                queue.append(edge["target"].removeprefix("dist:"))
                identity = tuple(edge.values())
                if identity not in seen:
                    seen.add(identity)
                    yield edge


def stamp_node(n, refs, outgoing, digests):
    callers = {site["file"] for c in n.get("classes", []) for m in c["attributes"] + c["methods"]
               for site in m["uses"]}
    callers.update(u["file"] for fn in n.get("functions", []) for u in fn["uses"])
    sources = sorted(callers | set(n.get("files", [])) | {e["file"] for e in refs if e["kind"] == "import"}
                     | {e["file"] for e in n.get("evidence", [])})
    brief = [n, refs, outgoing, [(f, digests.get(f)) for f in sources]]
    n["stamp"] = sha256(json.dumps(brief, ensure_ascii=False, sort_keys=True).encode()).hexdigest()[:16]


def summarize_nodes(nodes, edges, definitions, digests):
    outgoing = defaultdict(list)
    incoming = defaultdict(list)
    for e in edges:
        outgoing[e["source"]].append(e)
        incoming[e["target"]].append(e)
    for key, n in nodes.items():
        n["layers"] = [n.pop("level", 3)]
        refs = incoming[key]
        n["declaredOnly"] = not refs and bool(n["declarations"])
        if key in definitions:
            n["files"] = definitions[key]
        n["summary"] = next((d["summary"] for d in n["declarations"] if d["summary"]), "")
        stamp_node(n, refs, outgoing[key], digests)


def graph(root, *, files=None, allowed=(), cache=None, index=None, browser=True):
    root = Path(root).resolve()
    files = inventory(root) if files is None else files
    index = index or SourceIndex(root, files)
    units = index.units
    warnings = []

    def warn(file, line, message):
        warnings.append(dict(file=file, line=line, message=message))

    catalog, aliases, links = read_catalog(root, list(manifests(files, warn)), allowed,
                                           {} if cache is None else cache, warn)
    packages = Packages(index, catalog, aliases, warn)
    nodes, definitions, digests = packages.nodes, defaultdict(list), {}
    edges = list(packages.imports(index, definitions))
    edges.extend(packages.dependencies(links))
    architecture = inspect_architecture(root, files, index, nodes, edges, digests, warn)
    if browser:
        link_clients(root, files, nodes, architecture, definitions, digests, warn)
    mark_entries(nodes.values())
    summarize_nodes(nodes, edges, definitions, digests)
    data = dict(project=root.name, layers=LAYERS, kinds=KINDS, nodes=list(nodes.values()), edges=edges,
                warnings=warnings, files=len(units), nativeFiles=sum(f.endswith(NATIVE) for f in files),
                architecture=architecture)
    # A Python map only adds browser clients proven by DTOs. Native export-only
    # maps keep their existing handle view when there are no implementation files.
    headers_only = nodes and data["nativeFiles"] and all(f.endswith((".h", ".hh", ".hpp", ".hxx")) for f in files)
    if not browser or (not units and not headers_only):
        extend_graph(root, files, data)
        if browser:
            relative_imports(data, [root])
    return data


def explanation_links(data):
    labels = {n["id"]: n["name"] for n in data["nodes"]}
    uses = defaultdict(list)
    deps = defaultdict(set)
    for edge in data["edges"]:
        ref = labels[edge["source"]]
        if edge.get("file"):
            ref += f' · {edge["file"]}:{edge["line"]}'
        uses[edge["target"]].append(ref)
        deps[edge["source"]].add(labels[edge["target"]])
    return uses, deps


def explain_inputs(data):
    """Expose short, bounded facts, without code bodies, private URLs or absolute paths."""
    uses, deps = explanation_links(data)
    for n in data["nodes"]:
        key = n["id"]
        if n["kind"] == "flow":
            continue
        classes = [dict(id=c["id"], name=c["name"], bases=c["bases"],
                        attributeCount=len(c["attributes"]), methodCount=len(c["methods"]),
                        attributes=[a["name"] for a in c["attributes"][:12]],
                        methods=[m["name"] for m in c["methods"][:12]]) for c in n.get("classes", [])]
        yield dict(id=key, stamp=n["stamp"], name=n["name"], kind=KINDS[n["kind"]],
                   **({"classes": classes} if classes else {}),
                   **({"handle": n["handle"]} if "handle" in n else {}),
                   summary=n["summary"], uses=uses[key][:4], depends=sorted(deps[key])[:10],
                   files=n.get("files", [])[:5], evidence=n.get("evidence", [])[:4],
                   declarations=sorted({d["file"] for d in n["declarations"]})[:4])


def note_key(item, used):
    if not isinstance(item, dict) or not all(isinstance(item.get(k), str) and item[k].strip()
                                            for k in ("id", "stamp", "what", "role")):
        raise ValueError("each note requires id, stamp, what and role")
    key = item["id"]
    if key in used or max(len(item["what"]), len(item["role"])) > 400:
        raise ValueError("duplicate note or description longer than 400 characters")
    used.add(key)
    return key


def annotate(data, notes):
    if isinstance(notes, dict):
        from pm_arch import add_business
        from pm_transfer_notes import add_transfers
        add_business(data, notes)
        add_transfers(data, notes)
        add_guide(data, notes)
        notes = notes.get("notes", [])
    if not isinstance(notes, list):
        raise ValueError("notes must be a JSON array")
    nodes = {n["id"]: n for n in data["nodes"]}
    used = set()
    for item in notes:
        key = note_key(item, used)
        if key in nodes and item["stamp"] == nodes[key].get("stamp"):
            describe_symbols(nodes[key], item.get("classes", {}), item.get("members", {}), item.get("functions", {}))
            nodes[key]["ai"] = {k: item[k].strip() for k in ("what", "role")}
            if nodes[key]["kind"] == "table" and isinstance(item.get("room"), str) and item["room"].strip():
                nodes[key]["room"] = item["room"].strip()[:24]
        else:
            data["warnings"].append(dict(file=key, line=0, message="引用或版本已变，已停用旧的 AI 解释"))
