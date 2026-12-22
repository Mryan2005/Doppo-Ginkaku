"""Static declarations and distribution metadata. Never import the inspected project."""
import ast
from collections import defaultdict
from email.parser import BytesHeaderParser
import json
import re
from pathlib import Path
import urllib.request

from packaging.requirements import Requirement, InvalidRequirement
from packaging.utils import canonicalize_name as canon
from packaging.version import Version, InvalidVersion

try:
    import tomllib
except ImportError:
    try:
        import tomli as tomllib
    except ImportError:
        tomllib = None


def pin(req):
    pins = [spec.version for spec in req.specifier if spec.operator == "==" and "*" not in spec.version]
    return pins[0] if len(pins) == 1 else ""


def public_release(name, version):
    """Use only explicitly allowed names and exact versions. Never fetch project URLs."""
    url = f"https://pypi.org/pypi/{canon(name)}/{Version(version)}/json"
    with urllib.request.urlopen(url, timeout=6) as response:
        info = json.loads(response.read(4 * 1024 * 1024))["info"]
    if canon(info["name"]) != canon(name) or Version(info["version"]) != Version(version):
        raise ValueError("unexpected PyPI release")
    return info.get("summary") or "", info.get("requires_dist") or []


def optional_entries(project, data):
    for groups in (project.get("optional-dependencies", {}), data.get("dependency-groups", {})):
        for group, items in groups.items():
            for value in items:
                if isinstance(value, str):
                    yield value, "optional:" + group, []


def toml_entries(data, locked):
    if locked:
        for item in data.get("package", []):
            if item.get("source", {}).get("editable") or "virtual" in item.get("source", {}):
                continue
            yield item["name"] + "==" + item["version"], "locked", item.get("dependencies", [])
        return
    project = data.get("project", {})
    for value in project.get("dependencies", []):
        yield value, "declared", []
    yield from optional_entries(project, data)
    for name, value in data.get("tool", {}).get("poetry", {}).get("dependencies", {}).items():
        if name != "python":
            spec = value if isinstance(value, str) else value.get("version", "")
            yield name + poetry_spec(spec), "declared", []


def poetry_spec(value):
    if not value or value == "*":
        return ""
    if value.startswith(("^", "~")) and not value.startswith("~="):
        parts = list(Version(value[1:]).release)
        i = (min(1, len(parts) - 1) if value.startswith("~") else
             next((i for i, n in enumerate(parts) if n), len(parts) - 1))
        return ">=" + value[1:] + ",<" + ".".join(map(str, parts[:i] + [parts[i] + 1]))
    return ("==" if value[0].isdigit() else "") + value


def lock_requirements(deps):
    if isinstance(deps, dict):  # Poetry
        for name, specs in deps.items():
            for value in specs if isinstance(specs, list) else [specs]:
                info = {"version": value} if isinstance(value, str) else value
                yield name + poetry_spec(info.get("version", "")), info.get("markers", "")
    else:  # uv
        for dep in deps:
            yield dep["name"] + ("==" + dep["version"] if dep.get("version") else ""), dep.get("marker", "")


def installed(path):
    with path.open("rb") as stream:
        msg = BytesHeaderParser().parsebytes(stream.read(512 * 1024))
    names = msg.get_all("Import-Name", [])
    for filename in ("top_level.txt", "RECORD"):
        if names:
            break
        file = path.with_name(filename)
        if file.is_file() and not file.is_symlink():
            for line in file.read_text(errors="replace").splitlines():
                name = line.split(",")[0].split("/")[0].split(".")[0] if filename == "RECORD" else line
                if name.isidentifier() and not name.startswith("_"):
                    names.append(name)
    return msg, set(names)


def setup_requirements(path):
    for node in ast.walk(ast.parse(path.read_bytes())):
        if not isinstance(node, ast.Call):
            continue
        if getattr(node.func, "id", getattr(node.func, "attr", "")) != "setup":
            continue
        for kw in node.keywords:
            if kw.arg == "install_requires":
                for item in ast.literal_eval(kw.value):
                    yield item, kw.value.lineno


def read_requirements(path, file, declare, warn):
    for at, line in enumerate(path.read_text(encoding="utf-8-sig").splitlines(), 1):
        line = line.split("#")[0].split(" --hash")[0].strip().rstrip("\\")
        if not line or line.startswith("-"):
            continue
        try:
            declare(line, file, at)
        except InvalidRequirement:
            warn(file, at, "无法识别依赖声明")


def enrich_catalog(declarations, links, allowed, cache, warn):
    for name, version in sorted(allowed):
        entries = [d for d in declarations.get(name, []) if d["version"] == version and not d["url"]]
        if not entries:
            warn("PyPI", 0, f"没有匹配的固定版本，已跳过 {name} {version}")
            continue
        try:
            key = (name, version)
            if key not in cache:
                cache[key] = public_release(*key)
            summary, deps = cache[key]
            for d in entries:
                d["summary"] = d["summary"] or summary[:220]
                d["public"] = True
                links[name].extend((s, "", d["file"], version) for s in deps)
        except (OSError, ValueError, KeyError, TypeError, AttributeError):
            warn("PyPI", 0, f"{name} {version} 公开元数据不可用")


def read_toml(path, file, declare, declarations, links):
    data = tomllib.loads(path.read_text(encoding="utf-8-sig"))
    for raw, kind, deps in toml_entries(data, path.suffix == ".lock"):
        name = declare(raw, file, kind=kind)
        version = declarations[name][-1]["version"]
        for spec, marker in lock_requirements(deps):
            links[name].append((spec, marker, file, version))


def read_catalog(root, paths, allowed, cache, warn):
    declarations = defaultdict(list)
    aliases = defaultdict(set)
    links = defaultdict(list)

    def declare(raw, file, at=0, kind="declared", summary=""):
        req = Requirement(raw)
        name = canon(req.name)
        declarations[name].append(dict(file=file, line=at, name=req.name, spec=str(req.specifier),
                                       marker=str(req.marker or ""), version=pin(req), kind=kind,
                                       summary=str(summary or "")[:220], url=bool(req.url), extras=sorted(req.extras)))
        return name

    for file in paths:
        path = root / file
        try:
            if path.name == "METADATA":
                meta, imports = installed(path)
                name = declare(meta["Name"] + "==" + meta["Version"], file, kind="installed",
                               summary=meta["Summary"])
                for item in imports:
                    aliases[item.split(";")[0].strip().split(".")[0]].add(name)
                links[name].extend((s, "", file, meta["Version"]) for s in meta.get_all("Requires-Dist", []))
            elif path.name == "setup.py":
                for item, line in setup_requirements(path):
                    declare(item, file, line)
            elif path.suffix == ".txt":
                read_requirements(path, file, declare, warn)
            elif tomllib is None:
                warn(file, 0, "当前 Python 需要 tomli 才能读取 TOML")
            else:
                read_toml(path, file, declare, declarations, links)
        except (OSError, ValueError, SyntaxError, TypeError, KeyError, AttributeError, RecursionError):
            warn(file, 0, "部分清单或包信息无法静态解析")
    enrich_catalog(declarations, links, allowed, cache, warn)
    return declarations, aliases, links


def requirement_status(req, entries, file, conditional):
    """Check only concrete sibling pins, never constraints in another subproject."""
    if conditional or req.marker or not req.specifier:
        return "", None
    for d in entries:
        if d["version"] and not d["marker"] and not d["kind"].startswith("optional") and (
            d["file"] == file or Path(d["file"]).parent == Path(file).parent
        ):
            try:
                if not req.specifier.contains(d["version"], prereleases=True):
                    return "conflict", d
            except InvalidVersion:
                pass
    return "", None
