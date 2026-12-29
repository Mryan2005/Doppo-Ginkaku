"""Connect browser call sites to unique, structured HTTP contracts without executing JS."""
from collections import defaultdict
from hashlib import sha256
from pathlib import Path
import re

from pm_sources import CLIENTS

FUNCTIONS = {"function_declaration", "function_expression", "arrow_function", "method_definition"}


def text(node):
    return node.text.decode("utf-8", "replace") if node else ""


def literal(node):
    if node and node.type == "string" and all(c.type == "string_fragment" for c in node.named_children):
        return text(node)[1:-1]
    return ""


def values(node):
    return [c for c in node.named_children if c.type != "comment"] if node else []


def properties(node):
    if not node or node.type != "object":
        return None
    props = {}
    for pair in values(node):
        if pair.type == "pair":
            key = pair.child_by_field_name("key")
            name = literal(key) or (text(key) if key.type == "property_identifier" else "")
            value = pair.child_by_field_name("value")
        elif pair.type == "shorthand_property_identifier":
            name, value = text(pair), pair
        else:
            return None  # A spread could override a method or a body.
        if not name or name in props:
            return None
        props[name] = value
    return props


def fetch_args(args, path):
    opts = properties(args[1]) if len(args) > 1 else {}
    if opts is None:
        return
    method = literal(opts["method"]).upper() if "method" in opts else "GET"
    expr = opts.get("body")
    body = None
    if expr and expr.type == "call_expression" and text(expr.child_by_field_name("function")) == "JSON.stringify":
        parts = values(expr.child_by_field_name("arguments"))
        if len(parts) == 1:
            body = parts[0]
    return (method, path), body


def request(call):
    target = text(call.child_by_field_name("function"))
    args = values(call.child_by_field_name("arguments"))
    path = literal(args[0]) if args else ""
    if not path.startswith("/") or path.startswith("//") or call.has_error:
        return
    path = path.partition("?")[0]
    body = None
    if target == "fetch":
        return fetch_args(args, path)
    elif target in {"axios.post", "axios.put", "axios.patch", "axios.get", "axios.delete"}:
        method = target.split(".")[1].upper()
        if len(args) > 1 and method in {"POST", "PUT", "PATCH"}:
            body = args[1]
    else:
        return
    return (method, path), body


def enclosing(call):
    node = call.parent
    while node and node.type not in FUNCTIONS:
        node = node.parent
    if not node:
        return "", None
    name = node.child_by_field_name("name")
    if not name and node.parent.type == "variable_declarator":
        name = node.parent.child_by_field_name("name")
    return text(name) if name and name.type in ("identifier", "property_identifier") else "", node


def local_payload(body):
    """Resolve only a direct const in this block. Stop at any intervening statement."""
    stmt = body
    while stmt.parent and stmt.parent.type not in ("statement_block", "program"):
        if stmt.type in FUNCTIONS:
            return None
        stmt = stmt.parent
    prev = stmt.prev_named_sibling
    if prev and prev.type == "lexical_declaration" and prev.children[0].type == "const":
        for decl in values(prev):
            if text(decl.child_by_field_name("name")) == text(body):
                return decl.child_by_field_name("value")


def walk(node):
    stack = [node]
    while stack:
        item = stack.pop()
        yield item
        stack.extend(reversed(item.named_children))


def enclosing_scope(node):
    while node.parent and node.type not in FUNCTIONS and node.type != "statement_block":
        node = node.parent
    return node


def client_bindings(tree):
    """Treat conflicting local bindings as unknown, even if they appear after the call."""
    hidden, types = defaultdict(set), defaultdict(list)
    bindings = {"function_declaration": "name", "variable_declarator": "name",
                "required_parameter": "pattern", "optional_parameter": "pattern",
                "assignment_expression": "left", "augmented_assignment_expression": "left"}
    for node in walk(tree.root_node):
        if node.type in bindings:
            value = node.child_by_field_name(bindings[node.type])
            if value and value.type == "identifier":
                hidden[enclosing_scope(node.parent)].add(text(value))
        elif node.type == "import_statement":
            source = literal(node.child_by_field_name("source"))
            for part in walk(node):
                if part.type == "identifier" and not (source == "axios" and text(part) == "axios"):
                    hidden[tree.root_node].add(text(part))
        elif node.type in ("type_alias_declaration", "interface_declaration"):
            definition = node.child_by_field_name("body") or node.child_by_field_name("value")
            fields = {text(prop.child_by_field_name("name")) for prop in values(definition)
                      if prop.type == "property_signature"}
            types[text(node.child_by_field_name("name"))].append(fields)
    return hidden, types


def obscured(node, name, hidden, stop=None):
    while node and node != stop:
        if name in hidden.get(node, ()):
            return True
        node = node.parent
    return False


def matches_payload(body, fn, schema, hidden, types):
    """Require a matching DTO parameter or object keys. Never export the payload itself."""
    if not body:
        return False
    expected = {f["name"] for f in schema["fields"]}
    if body.type == "identifier":
        local = local_payload(body)
        if local:
            body = local
        elif fn and not obscured(body, text(body), hidden, fn):
            for param in values(fn.child_by_field_name("parameters")):
                if text(param.child_by_field_name("pattern")) == text(body):
                    name = text(param.child_by_field_name("type")).lstrip(": ").strip()
                    return name == schema["name"] and types.get(name, [expected]) == [expected]
    fields = properties(body)
    return bool(fields) and fields.keys() == expected


def client_sites(tree, routes, contracts, schemas, *, on_request=None):
    hidden, types = client_bindings(tree)
    for node in walk(tree.root_node):
        if node.type != "call_expression" or not (match := request(node)):
            continue
        route, body = match
        choices = routes.get(route, [])
        client = text(node.child_by_field_name("function")).partition(".")[0]
        if obscured(node, client, hidden):
            continue
        if on_request:
            on_request(choices, node.start_point.row + 1)
        if len(choices) != 1:
            continue
        api = choices[0]
        name, fn = enclosing(node)
        for kind in ("request", "response"):
            ids = contracts.get((api, kind), set())
            if not ids:
                continue
            if len(ids) != 1:
                break
            key = next(iter(ids))
            if kind == "request" and not matches_payload(body, fn, schemas[key], hidden, types):
                break
            yield api, key, kind, name, node.start_point.row + 1


def script_source(file, raw):
    """Keep original offsets in component files. Skip markup, comments and external scripts."""
    if not file.endswith((".vue", ".svelte")):
        return raw
    result = bytearray(re.sub(rb"[^\r\n]+", lambda m: b" " * len(m[0]), raw))
    blocks = re.compile(rb"<!--.*?-->|<script\b([^>]*)>(.*?)</script\s*>", re.S | re.I)
    for match in blocks.finditer(raw):
        if match[1] is not None and not re.search(rb"\bsrc\s*=", match[1]):
            result[match.start(2):match.end(2)] = match[2]
    return bytes(result)


def parse_clients(root, clients, warn, *, modules=False, symbols=False):
    try:
        from tree_sitter import Language, Parser
        import tree_sitter_typescript as ts
    except ImportError:
        warn("JS / TS", 0, "缺少前端解析依赖，已跳过脚本解析。请安装 requirements-map.txt。")
        if not modules:
            return
        parsers = {}
    else:
        parsers = {True: Parser(Language(ts.language_typescript())), False: Parser(Language(ts.language_tsx()))}
    for file in clients:
        try:
            with (root / file).open("rb") as source:
                raw = source.read(2 * 1024 * 1024 + 1)
        except OSError:
            warn(file, 0, "未能读取前端文件")
            continue
        if len(raw) > 2 * 1024 * 1024:
            warn(file, 0, "跳过超过 2 MiB 的前端文件")
            continue
        if not modules and not symbols and b"fetch" not in raw and b"axios" not in raw:
            continue
        if modules and (not parsers or not re.search(rb"\b(?:class|interface|enum|import|export|require)\b", raw)):
            yield file, raw, None
            continue
        tree = parsers[file.endswith((".ts", ".mts", ".cts"))].parse(script_source(file, raw))
        yield file, raw, tree


def api_contracts(nodes, arch):
    contracts = defaultdict(set)
    bodies = {obj["id"] for obj in arch.get("transferObjects", []) if obj.get("fields")}
    for site in arch.get("transfers", []):
        if site["objectId"] in bodies and site["kind"] in ("request", "response"):
            api = site["source" if site["kind"] == "request" else "target"]
            contracts[api, site["kind"]].add(site["objectId"])
    routes = defaultdict(list)
    for key, node in nodes.items():
        if node["kind"] == "api":
            routes[node["api"]["method"], node["api"]["path"]].append(key)
    return routes, contracts


def browser_edge(client, api, key, kind, name, file, line, route):
    send = kind == "request"
    return dict(objectId=key, source=client if send else api, target=api if send else client,
                fromFunction=name if send else "", toFunction="" if send else name,
                kind=kind, label="前端请求" if send else "前端响应",
                detail=route + " · 按接口声明匹配", file=file, line=line)


def link_clients(root, files, nodes, arch, definitions, digests, warn):
    routes, contracts = api_contracts(nodes, arch)
    if not contracts:
        return
    clients = [file for file in files if file.endswith(CLIENTS)]
    if not clients:
        return
    schemas = {o["id"]: o for o in arch["transferObjects"]}
    for file, raw, tree in parse_clients(root, clients, warn):
        client = "local:" + file
        for api, key, kind, name, line in client_sites(tree, routes, contracts, schemas):
            if client not in nodes:
                nodes[client] = dict(id=client, name=Path(file).name, kind="local", level=0,
                                     room="前端调用", declarations=[], evidence=[])
                definitions[client].append(file)
                digests[file] = sha256(raw).hexdigest()
                arch["lines"][file] = len(raw.splitlines())
                arch["stamp"] = sha256((arch["stamp"] + file + digests[file]).encode()).hexdigest()[:16]
            arch["transfers"].append(browser_edge(client, api, key, kind, name, file, line, nodes[api]["name"]))
