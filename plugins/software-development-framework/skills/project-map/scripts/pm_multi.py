"""Assemble isolated source graphs. Only explicit bindings cross project boundaries."""
from hashlib import sha256
import json
from pathlib import Path
import sys

from pm_clients import api_contracts, browser_edge, client_sites, parse_clients
from pm_graph import KINDS, LAYERS, annotate, graph
from pm_packages import canon, tomllib
from pm_sources import CLIENTS, inventory


def digest(value):
    return sha256(json.dumps(value, sort_keys=True).encode()).hexdigest()[:16]


def _scoped_ids(key, item, identifier):
    if key == "apiIds":
        return [identifier(k) for k in item]
    if key == "baseIds":
        return {k: identifier(v) for k, v in item.items()}
    return identifier(item)


def scoped(value, project):
    """Qualify graph references, not text, API field names, SQL or type names."""
    def identifier(key):
        return project["id"] + ":" + key

    def filename(file):
        return project["name"] + "/" + file

    id_fields = {"id", "source", "target", "callerId", "functionId", "objectId", "flowId", "apiIds", "baseIds"}

    def convert(obj):
        if isinstance(obj, (list, tuple)):
            return [convert(item) for item in obj]
        if not isinstance(obj, dict):
            return obj
        row = {}
        for key, item in obj.items():
            if key in id_fields:
                row[key] = _scoped_ids(key, item, identifier)
            elif key == "file":
                row[key] = filename(item)
            elif key == "files":
                row[key] = [filename(f) for f in item]
            elif key == "api":
                row[key] = item
            else:
                row[key] = convert(item)
        return row

    return convert(value)


def projects(roots):
    used = set()
    for index, root in enumerate(roots, 1):
        name = root.name or "project"
        while name in used:
            name += f" ({index})"
        used.add(name)
        yield dict(id=f"p{index}", name=name)


def merge_parts(parts, labels):
    arch = dict(symbols=[], lines={}, transferObjects=[], transfers=[])
    result = dict(project="多项目地图", projects=labels, layers=LAYERS, kinds=KINDS, nodes=[], edges=[],
                  architecture=arch, warnings=[], files=0, nativeFiles=0)
    for data, project in zip(parts, labels):
        for node in data["nodes"]:
            item = scoped(node, project)
            item.update(projectId=project["id"], localId=node["id"])
            item["stamp"] = digest([project, node["stamp"]])
            result["nodes"].append(item)
        for key in ("edges", "warnings"):
            result[key].extend(scoped(data[key], project))
        for key in ("files", "nativeFiles"):
            result[key] += data[key]
        original = data["architecture"]
        for key in ("transferObjects", "transfers"):
            arch[key].extend(scoped(original[key], project))
        prefix = project["name"] + "/"
        arch["lines"].update({prefix + f: n for f, n in original["lines"].items()})
        arch["symbols"].extend([prefix + f, line, name] for f, line, name in original["symbols"])
    return result


def _http_evidence(calls, key, file, path, edges, warn):
    evidence = []
    for choices, line in calls:
        evidence.append(dict(file=path, line=line, role="HTTP 请求"))
        if len(choices) != 1:
            if choices:
                warn(file, line, "请求匹配多个接口，未自动连线。请核对路由和服务配置。")
            continue
        target = choices[0]
        edges.append(dict(source=key, target=target, kind="http", file=path, line=line,
                          label="HTTP 调用 · 按方法和路径匹配"))
    return evidence


def browser_links(data, roots, inventories):
    """Match a request to one route across the entire selection, then check DTOs separately."""
    arch = data["architecture"]
    nodes = {n["id"]: n for n in data["nodes"]}
    routes, contracts = api_contracts(nodes, arch)
    schemas = {obj["id"]: obj for obj in arch["transferObjects"]}
    for root, files, project in zip(roots, inventories, data["projects"]):
        clients = [f for f in files if f.endswith(CLIENTS)]
        if not clients:
            continue
        prefix = project["name"] + "/"

        def warn(file, line, message):
            data["warnings"].append(dict(file=prefix + file, line=line, message=message))

        for file, raw, tree in parse_clients(root, clients, warn):
            calls = []
            local = "local:" + file
            key = project["id"] + ":" + local
            path = prefix + file
            sites = list(client_sites(tree, routes, contracts, schemas,
                                      on_request=lambda choices, line: calls.append((choices, line))))
            if not calls:
                continue
            arch["lines"][path] = len(raw.splitlines())
            evidence = _http_evidence(calls, key, file, path, data["edges"], warn)
            for api, obj, kind, name, line in sites:
                arch["transfers"].append(browser_edge(key, api, obj, kind, name, path, line, nodes[api]["name"]))
            data["nodes"].append(dict(id=key, localId=local, name=Path(file).name, kind="local",
                                      projectId=project["id"], room="前端调用", layers=[0], declarations=[],
                                      files=[path], evidence=evidence, declaredOnly=False, summary="前端 HTTP 请求",
                                      stamp=digest([path, sha256(raw).hexdigest(), calls])))


def _package_bindings(labels, roots, inventories):
    by_root = dict(zip(roots, labels))
    bindings = {}
    for root, files, project in zip(roots, inventories, labels):
        if "pyproject.toml" not in files:
            continue
        try:
            tools = tomllib.loads((root / "pyproject.toml").read_text(encoding="utf-8")).get("tool", {})
            for manager, section in (("uv", "sources"), ("poetry", "dependencies")):
                for name, entry in tools.get(manager, {}).get(section, {}).items():
                    path = entry.get("path") if isinstance(entry, dict) else None
                    if not isinstance(path, str) or not path:
                        continue
                    # No remote lookup, package loading or reading outside the requested roots.
                    other = by_root.get((root / path).resolve())
                    if other and other != project:
                        bindings.setdefault((project["id"], "dist:" + canon(name)), set()).add(other["id"])
        except (AttributeError, ValueError, RuntimeError, OSError):
            continue
    return bindings


def local_packages(data, roots, inventories):
    """Require a local path binding to a selected root AND an import of its module."""
    if not tomllib:
        return
    nodes = {n["id"]: n for n in data["nodes"]}
    bindings = _package_bindings(data["projects"], roots, inventories)
    for edge in list(data["edges"]):
        if edge["kind"] != "import":
            continue
        target = nodes[edge["target"]]
        matches = bindings.get((target["projectId"], target["localId"]), ())
        if len(matches) != 1:
            continue
        module = edge["module"].split(".")[0]
        prefix = next(iter(matches)) + ":local:"
        choices = [prefix + path for path in (module, "src/" + module) if prefix + path in nodes]
        if len(choices) == 1:
            data["edges"].append(dict(source=edge["source"], target=choices[0], kind="package-link",
                                      file=edge["file"], line=edge["line"], label="本地包导入 · pyproject.toml"))


def _cross_links(data, notes, nodes, owner):
    arch = data["architecture"]
    links = notes.get("links", []) if isinstance(notes, dict) else []
    if not isinstance(links, list):
        raise ValueError("links must be an array")
    if links and notes.get("architecture") != arch["stamp"]:
        data["warnings"].append(dict(file="AI", line=0, message="项目快照已变，已停用旧的跨项目连线"))
        links = []
    for item in links:
        if not isinstance(item, dict) or set(item) != {"source", "target", "file", "line", "label"}:
            raise ValueError("each cross-project link needs source, target, file, line and label")
        source, target, file, line, label = (item[k] for k in ("source", "target", "file", "line", "label"))
        if (not all(isinstance(s, str) for s in (source, target, file, label)) or
                source not in nodes or target not in nodes or not label.strip() or len(label) > 160 or
                nodes[source]["projectId"] == nodes[target]["projectId"] or type(line) is not int or
                not 0 < line <= arch["lines"].get(file, 0) or owner(item) != nodes[source]["projectId"]):
            raise ValueError("invalid cross-project endpoints, label or source location")
        data["edges"].append(dict(item, kind="cross"))


def finish(data, notes):
    arch = data["architecture"]
    labels = {p["id"]: p["name"] for p in data["projects"]}
    owners = {name: key for key, name in labels.items()}

    def owner(row):
        return owners[row["file"].split("/", 1)[0]]

    if notes is not None:
        annotate(data, notes)
    for obj in arch["transferObjects"]:
        obj["projectId"] = owner(obj)
    nodes = {n["id"]: n for n in data["nodes"]}
    for node in nodes.values():
        if node["kind"] == "flow":
            node["projectId"] = owner(node["evidence"][0])
        node["projectName"] = labels[node["projectId"]]
        node["roomName"] = node["room"]
        node["room"] = node["projectName"] + " · " + node["roomName"]
    _cross_links(data, notes, nodes, owner)
    for edge in data["edges"]:
        if nodes[edge["source"]]["projectId"] != nodes[edge["target"]]["projectId"]:
            edge["crossProject"] = True


class MultiSnapshot:
    """Keep per-root scans independent and publish a new combined snapshot atomically."""
    def __init__(self, roots, allowed=(), notes=None):
        if len(set(roots)) != len(roots):
            raise ValueError("duplicate project directory")
        self.roots, self.allowed, self.notes = roots, allowed, notes
        self.fixed = json.load(sys.stdin) if notes == "-" else None
        self.revision, self.parts, self.cache = 0, {}, {}
        self.fingerprint = None
        self.refresh()

    def _scan_parts(self, inventories):
        parts = {}
        for root, files in zip(self.roots, inventories):
            if root in self.parts and self.parts[root][0] == files:
                parts[root] = self.parts[root]
            else:
                parts[root] = files, graph(root, files=files, allowed=self.allowed, cache=self.cache, browser=False)
        return parts

    def refresh(self):
        if any(not root.is_dir() for root in self.roots):
            raise ValueError("project directory is unavailable")
        excluded = set(self.roots)
        inventories = [inventory(root, exclude=excluded) for root in self.roots]
        note_text = Path(self.notes).read_text(encoding="utf-8") if self.notes and self.notes != "-" else ""
        if (inventories, note_text) == self.fingerprint:
            return
        parts = self._scan_parts(inventories)
        labels = list(projects(self.roots))
        graphs = [part for _, part in parts.values()]
        data = merge_parts(graphs, labels)
        browser_links(data, self.roots, inventories)
        local_packages(data, self.roots, inventories)
        data["architecture"]["stamp"] = digest([labels, [part["architecture"]["stamp"] for part in graphs],
                                                [n["stamp"] for n in data["nodes"]], data["edges"]])
        finish(data, json.loads(note_text) if note_text else self.fixed)
        self.data, self.parts = data, parts
        self.fingerprint = inventories, note_text
        self.revision += 1
