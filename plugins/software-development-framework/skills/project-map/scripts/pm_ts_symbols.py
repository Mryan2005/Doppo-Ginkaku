"""TypeScript and TSX declaration ranges. Call names alone cannot prove a binding."""
from hashlib import sha256

from pm_clients import parse_clients, text, values, walk

KINDS = {"class_declaration": "class", "abstract_class_declaration": "class", "interface_declaration": "interface",
         "enum_declaration": "enum", "type_alias_declaration": "type", "function_declaration": "function",
         "generator_function_declaration": "function", "function_signature": "function",
         "method_definition": "method", "method_signature": "method", "abstract_method_signature": "method"}
NAMES = {"identifier", "type_identifier", "property_identifier", "private_property_identifier"}


def annotation(node, field):
    value = node.child_by_field_name(field)
    if not value:
        return ""
    # Never include a literal type, comment, initializer or a large inline type in the preview.
    simple = {"type_annotation", "type_identifier", "predefined_type", "generic_type", "type_arguments",
              "array_type", "union_type", "intersection_type", "nested_type_identifier", "identifier"}
    if value.end_byte - value.start_byte > 100 or any(part.type not in simple for part in walk(value)):
        return ": …"
    return " ".join(text(value).split())


def modifiers(node):
    prefix = "".join(c.type + " " for c in node.children if c.type in ("async", "static", "get", "set"))
    # A field's static modifier belongs to the declaration, async belongs to its initializer.
    if node.parent.type == "public_field_definition" and any(c.type == "static" for c in node.parent.children):
        prefix = "static " + prefix
    return prefix + ("*" if any(c.type == "*" for c in node.children) else "")


def signature(node, name):
    params = []
    for param in values(node.child_by_field_name("parameters")):
        pattern = param.child_by_field_name("pattern")
        arg = text(pattern) if pattern and pattern.type == "identifier" else "…"
        if param.type == "optional_parameter":
            arg += "?"
        params.append(arg + annotation(param, "type") + ("=…" if param.child_by_field_name("value") else ""))
    if single := node.child_by_field_name("parameter"):
        params.append(text(single) if single.type == "identifier" else "…")
    return modifiers(node) + name + "(" + ", ".join(params) + ")" + annotation(node, "return_type")


def extent(node):
    # Include export and decorators but never adjacent declarations on the same line.
    if node.type == "variable_declarator" and len(values(node.parent)) == 1:
        node = node.parent
    if node.parent.type == "export_statement":
        node = node.parent
    start, previous = node, node.prev_named_sibling
    while previous and previous.type in ("decorator", "comment"):
        if previous.type == "decorator":
            start = previous
        previous = previous.prev_named_sibling
    return start, node


def qualified_name(node, name):
    parts = [name]
    owner = node.parent
    while owner:
        if owner.type == "internal_module":
            namespace = owner.child_by_field_name("name")
            if namespace:
                parts.append(".".join(text(n) for n in walk(namespace) if n.type in NAMES))
        elif owner.type in KINDS or owner.type in ("variable_declarator", "public_field_definition"):
            parent = owner.child_by_field_name("name")
            if parent and parent.type in NAMES:
                parts.append(text(parent))
        owner = owner.parent
    return ".".join(reversed(parts))


def declarations(tree, query):
    short = query.split(".")[-1]
    for node in walk(tree.root_node):
        kind, fn = KINDS.get(node.type), node
        if node.type in ("variable_declarator", "public_field_definition"):
            fn = node.child_by_field_name("value")
            if not fn or fn.type not in ("arrow_function", "function_expression", "generator_function"):
                continue
            kind = "function" if node.type == "variable_declarator" else "method"
        if not kind:
            continue
        name = node.child_by_field_name("name")
        if not name or name.type not in NAMES or text(name) != short:
            continue
        full = qualified_name(node, short)
        if query not in (short, full):
            continue
        label = signature(fn, short) if kind in ("method", "function") else kind + " " + short
        start, end = extent(node)
        item = dict(name=full, kind=kind, signature=label, line=name.start_point.row + 1,
                    startLine=start.start_point.row + 1, endLine=end.end_point.row + 1)
        yield item, slice(start.start_byte, end.end_byte)


def call_candidates(tree, name):
    for node in walk(tree.root_node):
        if node.type not in ("call_expression", "new_expression"):
            continue
        fn = node.child_by_field_name("function" if node.type == "call_expression" else "constructor")
        if fn and fn.type == "member_expression":
            fn = fn.child_by_field_name("property")
        if fn and fn.type in NAMES and text(fn) == name:
            yield fn.start_point.row + 1


def script_matches(root, file, query, fingerprint, report):
    warnings = []
    parsed = next(parse_clients(root, [file], lambda _, line, msg: warnings.append(msg), symbols=True), None)
    if not parsed:
        report["gap"] = warnings[0] + " 用 TypeScript 语言工具核对定义和引用。"
        return None
    _, raw, tree = parsed
    if sha256(raw).hexdigest() != fingerprint:
        raise ValueError("project changed during the scan; re-run symbol")
    if tree.root_node.has_error:
        report["gap"] = "语法树不完整。用 TypeScript 语言工具核对定义和引用。"
        return None
    return list(declarations(tree, query)), raw, tree
