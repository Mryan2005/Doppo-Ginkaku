"""Cite local material without treating a design target as observed behavior."""
from collections import defaultdict
from hashlib import sha256
from pathlib import Path
import re

from pm_api import METHODS
from pm_text import NAMES
from pm_text_contracts import code, prose, site
from pm_workspace import sources

SECTIONS = ("architecture", "modules", "contracts")
KINDS = {"document": "项目文档", "design": "已确认设计", "map": "地图说明"}
ROUTE = re.compile(r"\b(" + "|".join(sorted(METHODS)) + r")\s+(/[\w./{}:<>\-]*)(?=$|[\s。；，,|\x60)])")
STATUS = re.compile(r"(?<![a-zA-Z])HTTP\s+([1-5][0-9]{2})(?![0-9])", re.I)


def sentence(value):
    if not isinstance(value, str) or not 0 < len(value.strip()) <= 400:
        raise ValueError("knowledge needs a short, nonempty description")
    return prose(value)


def cite(item, files):
    name, line = item.get("file"), item.get("line")
    if (not isinstance(name, str) or type(line) is not int or not 1 <= line <= files.get(name, 0)):
        raise ValueError("knowledge needs a tracked project file and a valid line")
    return code(f"{name}:{line}")


def document(root, item, cache):
    name = item.get("file")
    if not isinstance(name, str) or Path(name).suffix.lower() not in (".md", ".mdx", ".rst", ".txt"):
        raise ValueError("knowledge needs a project document")
    if name not in cache:
        path = root / name
        if (Path(name).is_absolute() or ".." in Path(name).parts or Path(name).as_posix() != name
                or path.resolve() != path or not path.is_file()):
            raise ValueError("expected a regular project-relative document")
        raw = path.read_bytes()
        cache[name] = (sha256(raw).hexdigest(), len(raw.splitlines()))
    digest, count = cache[name]
    if item.get("sha256") != digest:
        raise ValueError("document changed; recheck knowledge before exporting")
    return cite(item, {name: count})


def statement(root, item, lines, cache):
    kind = item.get("kind")
    if not isinstance(kind, str) or kind not in KINDS:
        raise ValueError("unknown knowledge kind")
    if kind == "design" and item.get("confirmed") is not True:
        raise ValueError("only explicitly confirmed designs may be used")
    site = cite(item, lines) if kind == "map" else document(root, item, cache)
    claim = f"{KINDS[kind]} {site}　{sentence(item.get('text'))}"
    if "difference" not in item:
        return claim
    current = item["difference"]
    if not isinstance(current, dict):
        raise ValueError("a difference needs the current source reference and behavior")
    return (f"**差异待核对**　{claim}\n"
            f"  - 当前源码 {cite(current, lines)}　{sentence(current.get('text'))}")


def contract_sources(root):
    """Read only README and ordinary project documentation. Never echo arbitrary lines."""
    for name in sorted(sources(root, scopes=(Path("docs"), Path("README.md")), extra=(".md",))):
        path = root / name
        if path.suffix != ".md" or path.name in NAMES:
            continue
        if re.search(r"(?i)design|draft|proposal|设计|草稿|提案", name):
            continue
        with path.open(encoding="utf-8-sig", errors="replace") as f:
            for number, line in enumerate(f, 1):
                routes = ROUTE.findall(line)
                codes = STATUS.findall(line)
                if len(routes) == len(codes) == 1:
                    yield " ".join(routes[0]), int(codes[0]), code(f"{name}:{number}")


def contract_comparison(root, data):
    """Compare a uniquely resolved method/path with explicit HTTP codes, never business codes."""
    apis = defaultdict(list)
    for node in data["nodes"]:
        if node["kind"] == "api":
            apis[node["name"]].append(node)
    if not apis:
        return
    for route, expected, doc in contract_sources(root):
        candidates = apis.get(route, ())
        if len(candidates) != 1:
            continue
        node = candidates[0]
        actual = node["api"].get("statuses", [])
        claim = f"项目文档 {doc}　{code(route)} 提及 HTTP {expected}。"
        if not actual:
            yield claim + "源码未确认状态码。"
        elif expected not in actual:
            evidence = site(node["evidence"][0])
            codes = "、".join(f"HTTP {status}" for status in actual)
            yield f"**差异待核对**　{claim}\n  - 当前源码 {evidence}　静态识别到 {codes}，需核对其他响应分支。"
        else:
            yield claim + "处理函数包含该状态码。"


def knowledge_sections(root, data, annotations):
    sections = {key: [] for key in SECTIONS}
    cache = {}
    items = annotations.get("knowledge", []) if isinstance(annotations, dict) else []
    if not isinstance(items, list):
        raise ValueError("knowledge must be a list")
    if items and annotations.get("architecture") != data["architecture"]["stamp"]:
        raise ValueError("source changed; recheck knowledge before exporting")
    for item in items:
        if not isinstance(item, dict) or item.get("scope") not in SECTIONS:
            raise ValueError("knowledge needs a scope: architecture, modules or contracts")
        sections[item["scope"]].append(statement(root, item, data["architecture"]["lines"], cache))
    for warning in data.get("warnings", []):
        sections["architecture"].append(f"待核对 {site(warning)}　{prose(warning['message'])}")
    sections["contracts"].extend(contract_comparison(root, data))
    return {name: section_lines(entries) for name, entries in zip(NAMES, sections.values())}


def section_lines(entries):
    if not entries:
        return []
    return ["## 项目知识与差异", "", *("- " + text for text in dict.fromkeys(entries)), ""]
