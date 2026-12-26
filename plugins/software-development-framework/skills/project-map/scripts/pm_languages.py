"""File-level facts for multi-root maps. Never load a build, run a compiler or follow an import."""
from bisect import bisect_left
from hashlib import sha256
import os
from pathlib import Path
import re

from pm_api import METHODS
from pm_clients import client_bindings, literal, obscured, parse_clients, text, values, walk
from pm_sources import CLIENTS, NATIVE

EXTENSIONS = {".java": "Java", ".kt": "Kotlin", ".kts": "Kotlin", ".go": "Go",
              ".cs": "C#", ".rs": "Rust", ".php": "PHP", ".swift": "Swift",
              ".rb": "Ruby", ".dart": "Dart", **dict.fromkeys(NATIVE, "C/C++"),
              **dict.fromkeys(CLIENTS, "JavaScript"), **dict.fromkeys((".ts", ".tsx", ".cts", ".mts"), "TypeScript"),
              ".vue": "Vue", ".svelte": "Svelte"}
LANGUAGES = {**EXTENSIONS, ".py": "Python", ".sql": "SQL"}
NAME = r"[^\W\d]\w*"
TYPES = {"Java": "class|interface|record|enum", "Kotlin": "class|interface|object",
         "C#": "class|interface|enum|struct|record", "C/C++": "class|struct|enum|union",
         "Rust": "struct|enum|trait", "PHP": "class|trait|interface|enum",
         "Swift": "class|struct|protocol|enum|actor", "Ruby": "class|module",
         "Dart": "class|enum|mixin"}
IMPORTS = {"Java": r"\bimport\s+(?:static\s+)?([\w.*]+)", "Kotlin": r"\bimport\s+([\w.*]+)",
           "Swift": r"\bimport\s+([\w.]+)", "C#": r"\busing\s+(?:static\s+)?([\w.]+)\s*;",
           "Rust": r"\buse\s+([\w:]+)", "PHP": r"\buse\s+([\w\\]+)",
           "Dart": r"\bimport\s+(~)", "Ruby": r"\brequire(?:_relative)?\s*\(?\s*(~)",
           "C/C++": r"^[ \t]*#\s*include\s*(~|<[\w./+-]+>)"}
# Only literal route registrations with a known verb. Unresolved prefixes are not stripped.
ROUTES = {
    "Go": r"\bhttp\.(?:HandleFunc|Handle)\s*\(\s*(~)\s*,",
    "C#": r"\bapp\.Map(Get|Post|Put|Patch|Delete)\s*\(\s*(~)\s*,",
    "Rust": r"#\s*\[\s*(?:actix_web::)?(get|post|put|patch|delete)\s*\(\s*(~)\s*\)\s*\]",
    "PHP": r"\bRoute::(get|post|put|patch|delete)\s*\(\s*(~)\s*,",
    "Ruby": r"^[ \t]*(get|post|put|patch|delete)\s+(~)\s*(?:do\b|,|=>|$)",
}
SPRING = r"@(Get|Post|Put|Patch|Delete)Mapping\s*\(\s*(?:(?:path|value)\s*=\s*)?(~)\s*\)"
# The token scan hides literals before looking for declarations. Keep their locations
# separately, so an import or route cannot be inferred from quoted example code.
QUOTED = r'''"""[\s\S]*?(?:"""|\Z)|"(?:\\[\s\S]|[^"\\])*"|'(?:\\[\s\S]|[^'\\])*'|`[^`]*`'''
C_TOKENS = re.compile(r"//[^\n]*|/\*[\s\S]*?(?:\*/|\Z)|" + QUOTED)
PHP_TOKENS = re.compile(r"#[^\n]*|" + C_TOKENS.pattern)
RUBY_TOKENS = re.compile(r"\#[^\n]*|" + QUOTED)


def masked(code, language):
    strings = {}

    def hide(m):
        token = m[0]
        if token[0] in "'\"`" and "\n" not in token and len(token) <= 300 and "\\" not in token:
            strings[m.start()] = token[1:-1]
            return "~" + " " * (len(token) - 1)
        return re.sub(r"[^\n]+", lambda part: " " * len(part[0]), token)

    tokens = {"Ruby": RUBY_TOKENS, "PHP": PHP_TOKENS}.get(language, C_TOKENS)
    return tokens.sub(hide, code), strings


def declarations(code, lang, line):
    if lang == "Go":
        pattern = rf"\btype\s+({NAME})\s+(?:struct|interface)\b"
    elif lang == "C/C++":
        pattern = rf"\b(?:class|struct|enum(?:\s+class)?|union)\s+({NAME})\s*(?=[:;{{])"
    else:
        pattern = rf"\b(?:{TYPES[lang]})\s+({NAME})"
    for match in re.finditer(pattern, code):
        if match[1] in {"func", "var", "let", "class", "struct"}:
            continue
        yield "class", match[1], line(match.start())
    if lang == "Go":
        for m in re.finditer(r"\bimport\s+(\([^)]*\)|(?:[\w.]+\s+)?~)", code):
            for part in re.finditer("~", m[1]):
                yield "literal", m.start(1) + part.start(), line(m.start(1) + part.start())
    else:
        for m in re.finditer(IMPORTS[lang], code, re.M):
            yield ("literal", m.start(1), line(m.start(1))) if m[1] == "~" else ("import", m[1], line(m.start(1)))


def routes(code, lang, strings, line):
    prefix = ""
    if lang in ("Java", "Kotlin"):
        pattern = SPRING
        if "@RequestMapping" in code:
            base = re.search(r"@RequestMapping\s*\(\s*(?:(?:value|path)\s*=\s*)?(~)\s*\)", code)
            classes = list(re.finditer(r"\bclass\s+\w+", code))
            if not base or len(classes) != 1 or base.start() > classes[0].start() or code.count("@RequestMapping") != 1:
                return
            prefix = strings.get(base.start(1))
            if not prefix or "$" in prefix:
                return
    elif lang in ROUTES:
        pattern = ROUTES[lang]
        if lang == "PHP" and re.search(r"\bRoute::(?:prefix|group)\b|->group\s*\(", code):
            return
        if lang == "Ruby" and re.search(r"^[ \t]*(?:namespace|scope|prefix)\b", code, re.M):
            return
    else:
        return
    for m in re.finditer(pattern, code, re.M):
        path = strings.get(m.start(m.lastindex), "")
        if lang == "Go":
            method, _, path = path.partition(" ")
        else:
            method = m[1].upper()
        if prefix:
            path = "/" + prefix.strip("/") + "/" + path.lstrip("/")
        yield "route", (method, path), line(m.start())


def facts(raw, lang):
    source = raw.decode("utf-8-sig")
    code, strings = masked(source, lang)
    breaks = [m.start() for m in re.finditer("\n", code)]

    def line(at):
        return bisect_left(breaks, at) + 1

    for kind, name, at in declarations(code, lang, line):
        if kind == "literal":
            kind, name = "import", strings.get(name, "")
        yield kind, name, at
    yield from routes(code, lang, strings, line)


def express_apps(tree, hidden):
    express, apps = set(), set()
    for node in values(tree.root_node):
        if node.type == "import_statement" and literal(node.child_by_field_name("source")) == "express":
            clause = next((v for v in values(node) if v.type == "import_clause"), None)
            express.update(text(v) for v in values(clause) if v.type == "identifier")
        if node.type in ("lexical_declaration", "variable_declaration"):
            for decl in values(node):
                value = decl.child_by_field_name("value")
                if value and value.type == "call_expression":
                    name = text(decl.child_by_field_name("name"))
                    fn = text(value.child_by_field_name("function"))
                    args = values(value.child_by_field_name("arguments"))
                    if fn == "require" and not obscured(node, fn, hidden) and len(args) == 1 and literal(args[0]) == "express":
                        express.add(name)
                    if fn in express and not args:
                        apps.add(name)
    return apps


def call_facts(node, apps, hidden):
    at = node.start_point.row + 1
    fn = text(node.child_by_field_name("function"))
    args = values(node.child_by_field_name("arguments"))
    if fn == "import" or (fn == "require" and not obscured(node, fn, hidden)):
        yield "import", literal(args[0]) if len(args) == 1 else "", at
    owner, _, method = fn.partition(".")
    if (owner in apps and len(args) >= 2 and node.parent.type == "expression_statement"
            and node.parent.parent.type == "program"):
        yield "route", (method.upper(), literal(args[0])), at


def js_facts(tree, *, imports_only=False):
    """Share actual import nodes with the regression planner, including literal lazy loads."""
    hidden = client_bindings(tree)[0] if b"require" in tree.root_node.text else {}
    apps = set() if imports_only else express_apps(tree, hidden)
    for node in walk(tree.root_node):
        at = node.start_point.row + 1
        if node.type in ("class_declaration", "abstract_class_declaration", "interface_declaration", "enum_declaration"):
            yield "class", text(node.child_by_field_name("name")), at
        elif node.type in ("import_statement", "export_statement", "import_require_clause"):
            if source := node.child_by_field_name("source"):
                yield "import", literal(source), at
        elif node.type == "call_expression" and not node.has_error:
            yield from call_facts(node, apps, hidden)


def add_route(data, owner, file, method, path, line):
    if method not in METHODS or not re.fullmatch(r"/(?!/)[\w./:{}-]{0,249}", path):
        return
    key = f"api:{file}:{line}:{method}"
    count = owner.setdefault("_registrations", {})
    count[key] = count.get(key, 0) + 1
    if count[key] > 1:
        key += ":" + str(count[key])
    api = dict(method=method, path=path, handler="", registered=line, routeArgs=re.findall(r"\{(\w+)\}", path),
               fields=[], types={}, required=[], query=[], headers=[], statuses=[], output=[])
    data["nodes"].append(dict(id=key, name=method+" "+path, kind="api", room="API", layers=[0],
                              api=api, evidence=[dict(file=file, line=line, role="路由注册")], declarations=[],
                              declaredOnly=False, summary="", stamp=owner["stamp"]))
    data["edges"].append(dict(source=key, target=owner["id"], kind="route", file=file, line=line, label="路由注册"))


def add_module(data, file, raw, records):
    arch = data["architecture"]
    lang = EXTENSIONS[Path(file).suffix]
    stamp = sha256(raw).hexdigest()[:16]
    key = "local:" + file
    node = dict(id=key, name=Path(file).name, kind="local", language=lang, room=lang + " 模块",
                layers=[3], files=[file], evidence=[], declarations=[], declaredOnly=False,
                summary=lang + " 源文件", stamp=stamp)
    arch["lines"][file] = len(raw.splitlines())
    classes = set()
    for kind, item, line in records:
        if kind == "class" and item and (item, line) not in classes:
            classes.add((item, line))
            cls = dict(id=f"class:{file}:{line}:{item}", file=file, line=line, name=item,
                       bases=[], methods=[], attributes=[])
            node.setdefault("classes", []).append(cls)
        elif kind == "import" and "://" not in item and re.fullmatch(r"(?!/|[a-zA-Z]:[\\/]|\\\\)[\w@.:/*+<>\\-]{1,200}", item):
            node["evidence"].append(dict(file=file, line=line, role="导入 · "+item, module=item))
        elif kind == "route":
            add_route(data, node, file, *item, line)
    node.pop("_registrations", None)
    data["nodes"].append(node)
    if not file.endswith(NATIVE):
        data["files"] += 1
    arch["stamp"] = sha256((arch["stamp"] + file + stamp).encode()).hexdigest()[:16]


def extend_graph(root, files, data):
    def warn(file, line, message):
        data["warnings"].append(dict(file=file, line=line, message=message))

    data["languages"] = sorted({LANGUAGES[ext] for file in files if (ext := Path(file).suffix) in LANGUAGES})
    clients = []
    for file in files:
        if file.endswith(CLIENTS):
            clients.append(file)
            continue
        lang = EXTENSIONS.get(Path(file).suffix)
        if not lang:
            continue
        try:
            with (root / file).open("rb") as stream:
                raw = stream.read(2 * 1024 * 1024 + 1)
            if len(raw) > 2 * 1024 * 1024:
                warn(file, 0, "跳过超过 2 MiB 的模块识别")
                continue
            add_module(data, file, raw, facts(raw, lang))
        except (OSError, UnicodeError):
            warn(file, 0, "未能读取模块源码")
    if clients:
        for file, raw, tree in parse_clients(root, clients, warn, modules=True):
            add_module(data, file, raw, js_facts(tree) if tree else ())


def import_variants(file, name):
    """Possible local paths, relative to the importer. Never follow a path outside the inventory."""
    if file.endswith(NATIVE) and name.endswith(NATIVE):
        return [name]
    if file.endswith(".dart") and name.endswith(".dart") and ":" not in name:
        return [name]
    if file.endswith(CLIENTS) and name.startswith(("./", "../")):
        if name.endswith(CLIENTS):
            return [name]
        return [name + mid + ext for mid in ("", "/index") for ext in CLIENTS]
    return []


def relative_imports(data, roots):
    """Resolve against the selected inventory only, without opening referenced files."""
    folders = {p["id"]: root for p, root in zip(data.get("projects", []), roots)}
    index = {folders.get(n.get("projectId"), roots[0]) / n.get("localId", n["id"])[6:]: n
             for n in data["nodes"] if n.get("language")}
    for path, node in index.items():
        for site in node["evidence"]:
            name = site.get("module", "")
            variants = import_variants(path.name, name)
            targets = [index[p] for v in variants if (p := Path(os.path.normpath(path.parent / v))) in index]
            if len(targets) == 1 and targets[0] is not node:
                data["edges"].append(dict(source=node["id"], target=targets[0]["id"], kind="import", module=name,
                                          file=site["file"], line=site["line"], label="相对路径导入"))
