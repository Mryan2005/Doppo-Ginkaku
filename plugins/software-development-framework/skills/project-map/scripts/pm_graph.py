"""One evidence graph for the CLI, exported report and live view."""
import ast
from collections import defaultdict, deque
from hashlib import sha256
import json
from pathlib import Path
import sys

from pm_classes import class_contracts, describe_symbols
from pm_reading import add_guide
from pm_references import function_contracts
from pm_impact import mark_entries
from pm_packages import Requirement, InvalidRequirement, canon, read_catalog, requirement_status
from pm_sources import NATIVE, OTHER, SOURCES, index_sources, inventory, read_imports, resolve

FRAMEWORKS = {"flask", "scrapy", "django", "fastapi", "tornado", "starlette", "twisted",
              "pyqt5", "pyqt6", "pyside2", "pyside6", "pyramid", "sanic", "streamlit",
              "celery", "pytest", "pytorch", "torch", "tensorflow"}
ALIASES = {"bs4": "beautifulsoup4", "PIL": "pillow", "cv2": "opencv-python", "sklearn": "scikit-learn",
           "yaml": "pyyaml", "flask_cors": "flask-cors", "dotenv": "python-dotenv", "jwt": "pyjwt"}
LAYERS = ["界面接口", "业务逻辑", "数据访问", "基础设施"]
KINDS = {"local": "自研包", "framework": "框架", "library": "第三方包", "stdlib": "标准库", "unknown": "待确认",
         "api": "API", "handle": "接口句柄", "flow": "业务流程", "table": "数据表"}


def graph(root, *, files=None, allowed=(), cache=None):
    root = Path(root).resolve()
    files = inventory(root) if files is None else files
    units = index_sources(files)
    warnings = []
    nodes, edges = {}, []
    seen = set()

    def warn(file, line, message):
        warnings.append(dict(file=file, line=line, message=message))

    manifests = []
    for file in files:
        name = Path(file).name
        if name in OTHER:
            warn(file, 0, "仅提取 JPA 表映射，未分析 Java 包依赖" if name == "pom.xml" else f"已识别 {OTHER[name]}，未分析非 Python 依赖")
        elif (not file.endswith(SOURCES) or name == "setup.py") and name not in ("RECORD", "top_level.txt"):
            manifests.append(file)
    catalog, aliases, links = read_catalog(root, manifests, allowed, {} if cache is None else cache, warn)

    def node(key, name, kind, declarations=None):
        if key not in nodes:
            nodes[key] = dict(id=key, name=name, kind=kind, declarations=declarations or [])
        return nodes[key]

    def local(path):
        return node("local:" + path, path.split("/")[-1], "local")

    def dist(key, title=None):
        entries = catalog.get(key, [])
        name = entries[0]["name"] if entries else title or key
        return node("dist:" + key, name, "framework" if key in FRAMEWORKS else "library", entries)

    for key, entries in sorted(catalog.items()):
        if any(d["kind"] != "installed" for d in entries):
            dist(key)
    local_roots = {p.split("/")[0] for p in units}
    digests = {}
    definitions = defaultdict(list)
    for module, unit in units.items():
        file = module + ".py"
        definitions["local:" + unit].append(file)
        try:
            raw = (root / file).read_bytes()
            digests[file] = sha256(raw).hexdigest()
        except OSError:
            warn(file, 0, "无法读取文件")
            continue
        origin = local(unit)
        # Index definitions before the second pass resolves cross-file uses.
        try:
            tree = ast.parse(raw)
            classes = list(class_contracts(tree, file, units))
            functions = list(function_contracts(tree, file))
        except (SyntaxError, UnicodeError, ValueError, RecursionError) as exc:
            warn(file, getattr(exc, "lineno", 0) or 0, "无法解析 Python 源码，已跳过文件")
            continue
        if functions:
            origin.setdefault("functions", []).extend(functions)
        if classes:
            origin.setdefault("classes", []).extend(classes)
        for target, depth, member, line in read_imports(tree, warn, file):
            part = target.split(".")[0]
            if part == "__future__":
                continue
            own = None
            if member and member != "*":
                own = resolve(module, ".".join(filter(None, (target, member))), depth, units)
            own = own or resolve(module, target, depth, units)
            if own:
                if own == unit:
                    continue
                dest = local(own)
            elif depth or part in local_roots:
                warn(file, line, f"本地导入路径未确认：{target or member}")
                continue
            elif part in sys.stdlib_module_names:
                dest = node("stdlib:" + part, part, "stdlib")
            elif len(aliases.get(part, ())) > 1:
                dest = node("unknown:" + part, part, "unknown")
                warn(file, line, f"{part} 对应多个发行包")
            else:
                key = next(iter(aliases.get(part, ())), ALIASES.get(part, canon(part)))
                dest = dist(key, part if key == canon(part) else key)
            identity = (origin["id"], dest["id"], file, line)
            if identity not in seen:
                seen.add(identity)
                edges.append(dict(source=origin["id"], target=dest["id"], kind="import",
                                  file=file, line=line, module=target or member))
    queue = deque(k[5:] for k in nodes if k.startswith("dist:"))
    visited = set()
    while queue:
        key = queue.popleft()
        if key in visited:
            continue
        visited.add(key)
        for raw, condition, file, version in links.get(key, []):
            try:
                req = Requirement(raw)
            except InvalidRequirement:
                warn(file, 0, "无法解析包的依赖条件")
                continue
            # Do not turn every optional test/doc extra into a project dependency.
            if req.marker and "extra" in str(req.marker):
                extras = {x for d in catalog[key] for x in d["extras"]}
                if not any(req.marker.evaluate({"extra": x}) for x in extras or {""}):
                    continue
            dest = dist(canon(req.name), req.name)
            queue.append(canon(req.name))
            marker = condition or str(req.marker or "")
            state, conflict = requirement_status(req, dest["declarations"], file, marker)
            public = any(d.get("public") and d["file"] == file and d["version"] == version
                         for d in catalog[key])
            edge = dict(source="dist:" + key, target=dest["id"], kind="dependency", file=file,
                        line=0, spec=str(req.specifier), version=version, marker=marker, state=state,
                        origin="PyPI" if public else "local")
            if conflict:
                edge.update(actual=conflict["version"], line=conflict["line"], file=conflict["file"])
            identity = tuple(edge.values())
            if identity not in seen:
                seen.add(identity)
                edges.append(edge)
    from pm_arch import inspect_architecture
    architecture = inspect_architecture(root, files, units, nodes, edges, digests, warn)
    mark_entries(nodes.values())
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
        callers = {site["file"] for c in n.get("classes", []) for m in c["attributes"] + c["methods"]
                   for site in m["uses"]}
        callers.update(u["file"] for fn in n.get("functions", []) for u in fn["uses"])
        sources = sorted(callers | set(definitions[key]) | {e["file"] for e in refs if e["kind"] == "import"}
                         | {e["file"] for e in n.get("evidence", [])})
        brief = [n, refs, outgoing[key], [(f, digests.get(f)) for f in sources]]
        n["stamp"] = sha256(json.dumps(brief, ensure_ascii=False, sort_keys=True).encode()).hexdigest()[:16]
    return dict(project=root.name, layers=LAYERS, kinds=KINDS, nodes=list(nodes.values()), edges=edges,
                warnings=warnings, files=len(units), nativeFiles=sum(f.endswith(NATIVE) for f in files),
                architecture=architecture)


def explain_inputs(data):
    """Expose short, bounded facts, without code bodies, private URLs or absolute paths."""
    labels = {n["id"]: n["name"] for n in data["nodes"]}
    uses = defaultdict(list)
    deps = defaultdict(set)
    for edge in data["edges"]:
        ref = labels[edge["source"]]
        if edge.get("file"):
            ref += f' · {edge["file"]}:{edge["line"]}'
        uses[edge["target"]].append(ref)
        deps[edge["source"]].add(labels[edge["target"]])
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


def annotate(data, notes):
    if isinstance(notes, dict):
        from pm_arch import add_business
        add_business(data, notes)
        add_guide(data, notes)
        notes = notes.get("notes", [])
    if not isinstance(notes, list):
        raise ValueError("notes must be a JSON array")
    nodes = {n["id"]: n for n in data["nodes"]}
    used = set()
    for item in notes:
        if not isinstance(item, dict) or not all(isinstance(item.get(k), str) and item[k].strip()
                                                for k in ("id", "stamp", "what", "role")):
            raise ValueError("each note requires id, stamp, what and role")
        key = item["id"]
        if key in used or max(len(item["what"]), len(item["role"])) > 400:
            raise ValueError("duplicate note or description longer than 400 characters")
        used.add(key)
        if key in nodes and item["stamp"] == nodes[key].get("stamp"):
            describe_symbols(nodes[key], item.get("classes", {}), item.get("members", {}), item.get("functions", {}))
            nodes[key]["ai"] = {k: item[k].strip() for k in ("what", "role")}
            if nodes[key]["kind"] == "table" and isinstance(item.get("room"), str) and item["room"].strip():
                nodes[key]["room"] = item["room"].strip()[:24]
        else:
            data["warnings"].append(dict(file=key, line=0, message="引用或版本已变，已停用旧的 AI 解释"))
