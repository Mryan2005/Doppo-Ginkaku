"""Describe Python class contracts without importing modules or exposing initializer values."""
import ast
import re

from pm_api import dotted
from pm_sources import resolve_module


def typename(expr, depth=0):
    """Only type syntax is displayed. Drop literal values, metadata and arbitrary expressions."""
    if expr is None:
        return ""
    if depth > 8:
        return "…"

    if isinstance(expr, (ast.Name, ast.Attribute)):
        return dotted(expr).lstrip(".")
    if isinstance(expr, ast.Constant):
        if expr.value is None:
            return "None"
        if isinstance(expr.value, str) and re.fullmatch(r"[\w.]+", expr.value):
            return expr.value
    if isinstance(expr, ast.Subscript):
        return _generic_type(expr, depth + 1)
    if isinstance(expr, ast.BinOp) and isinstance(expr.op, ast.BitOr):
        return typename(expr.left, depth + 1) + " | " + typename(expr.right, depth + 1)
    return "…"


def _generic_type(expr, depth):
    base = typename(expr.value, depth)
    args = expr.slice.elts if isinstance(expr.slice, ast.Tuple) else [expr.slice]
    if base.split(".")[-1] == "Literal":
        return base + "[…]"
    if base.split(".")[-1] == "Annotated" and args:
        return typename(args[0], depth)
    return base + "[" + ", ".join(typename(arg, depth) for arg in args) + "]"


def signature(fn, kind):
    """Preserve argument order, optionality, variadics and explicit types."""
    args = fn.args

    def label(arg, optional=False):
        annotation = typename(arg.annotation)
        return arg.arg + (": " + annotation if annotation else "") + ("=…" if optional else "")

    positional = args.posonlyargs + args.args
    skip = int(kind != "static" and bool(positional))
    parts = []
    for i, arg in enumerate(positional[skip:], skip):
        parts.append(label(arg, i >= len(positional) - len(args.defaults)))
        if i + 1 == len(args.posonlyargs):
            parts.append("/")
    if args.vararg:
        parts.append("*" + label(args.vararg))
    elif args.kwonlyargs:
        parts.append("*")
    parts.extend(label(arg, default is not None) for arg, default in zip(args.kwonlyargs, args.kw_defaults))
    if args.kwarg:
        parts.append("**" + label(args.kwarg))
    returns = typename(fn.returns)
    return fn.name + "(" + ", ".join(parts) + ")" + (" -> " + returns if returns else "")


def targets(node):
    if isinstance(node, (ast.Tuple, ast.List)):
        for item in node.elts:
            yield from targets(item)
    else:
        yield node


def assignments(statements):
    """Inspect direct assignments and control flow, never cross into a different local scope."""
    for stmt in statements:
        if isinstance(stmt, (ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef, ast.Lambda)):
            continue
        if isinstance(stmt, (ast.Assign, ast.AnnAssign)):
            for target in stmt.targets if isinstance(stmt, ast.Assign) else [stmt.target]:
                for field in targets(target):
                    yield field, getattr(stmt, "annotation", None), stmt.value
        else:
            yield from assignments(child for child in ast.iter_child_nodes(stmt) if not isinstance(child, ast.expr))


def _attribute(attributes, key, line, kind, annotation=None, value=None):
    item = attributes.setdefault((kind, key), dict(name=key, line=line, kind=kind, type=""))
    if annotation and not item["type"]:
        item["type"] = typename(annotation)
    if isinstance(value, (ast.List, ast.Dict, ast.Set)):
        item["_container"] = type(value).__name__.lower()


def _class_fields(cls, dataclass, attributes):
    for field, annotation, value in assignments(cls.body):
        if not isinstance(field, ast.Name):
            continue
        if field.id == "__slots__":
            for slot in getattr(value, "elts", [value]):
                if isinstance(slot, ast.Constant) and isinstance(slot.value, str) and slot.value.isidentifier():
                    _attribute(attributes, slot.value, slot.lineno, "instance")
        elif not (field.id.startswith("__") and field.id.endswith("__")):
            typ = typename(annotation).split("[")[0].split(".")[-1]
            if dataclass and typ in ("InitVar", "KW_ONLY"):
                continue
            instance = annotation and typ != "ClassVar" and (dataclass or value is None)
            _attribute(attributes, field.id, field.lineno, "instance" if instance else "class", annotation, value)


def _receiver_fields(fn, kind, attributes):
    positional = fn.args.posonlyargs + fn.args.args
    if kind == "static" or not positional:
        return
    receiver = positional[0].arg
    for field, annotation, value in assignments(fn.body):
        if isinstance(field, ast.Attribute) and isinstance(field.value, ast.Name) and field.value.id == receiver:
            _attribute(attributes, field.attr, field.lineno, kind, annotation, value if fn.name == "__init__" else None)


def _method(fn, methods, attributes):
    decorators = {dotted(d).split(".")[-1] for d in fn.decorator_list}
    kind = "static" if "staticmethod" in decorators else "class" if "classmethod" in decorators else "instance"
    prop = attributes.get(("property", fn.name))
    if decorators & {"property", "cached_property"}:
        _attribute(attributes, fn.name, fn.lineno, "property", fn.returns)
    elif prop and "setter" in decorators:
        prop["setterLine"] = fn.lineno
    elif not (prop and "deleter" in decorators):
        methods.append(dict(name=fn.name, line=fn.lineno, kind=kind,
                            isAsync=isinstance(fn, ast.AsyncFunctionDef), signature=signature(fn, kind)))
    _receiver_fields(fn, kind, attributes)


def class_contract(cls, file, name):
    attributes, methods = {}, []
    dataclass = any(dotted(d.func if isinstance(d, ast.Call) else d).split(".")[-1] == "dataclass"
                    for d in cls.decorator_list)

    _class_fields(cls, dataclass, attributes)
    for fn in cls.body:
        if isinstance(fn, (ast.FunctionDef, ast.AsyncFunctionDef)):
            _method(fn, methods, attributes)

    # Assignments through a property's setter do not declare a second instance field.
    for kind, key in list(attributes):
        if kind == "property":
            attributes.pop(("instance", key), None)
    return dict(id=f"{file}:{cls.lineno}", file=file, line=cls.lineno, name=name,
                bases=[typename(base) for base in cls.bases],
                attributes=sorted(attributes.values(), key=lambda a: a["line"]), methods=methods)


def class_contracts(scope, file, units, prefix=""):
    bindings = {}
    for stmt in scope.body:
        if isinstance(stmt, ast.ImportFrom) and stmt.module:
            source = resolve_module(file[:-3], stmt.module, stmt.level, units)
            for alias in stmt.names:
                bindings[alias.asname or alias.name] = (source + ".py", alias.name) if source else None
        if not isinstance(stmt, ast.ClassDef):
            continue
        name = prefix + stmt.name
        record = class_contract(stmt, file, name)
        record["_origins"] = {base: bindings[base] for base in record["bases"] if bindings.get(base)}
        yield record
        yield from class_contracts(stmt, file, units, name + ".")
        bindings[stmt.name] = (file, name)


def link_bases(classes):
    """Only link named bases traced to a unique definition inside this package."""
    definitions = {}
    for cls in classes:
        definitions.setdefault((cls["file"], cls["name"]), []).append(cls["id"])
    for cls in classes:
        for base, source in cls.pop("_origins").items():
            matches = definitions.get(source, [])
            if len(matches) == 1 and matches[0] != cls["id"]:
                cls.setdefault("baseIds", {})[base] = matches[0]


def describe_symbols(node, classes, members, functions):
    def apply(label, records, notes):
        if not isinstance(notes, dict):
            raise ValueError(f"{label} must map IDs to purpose descriptions")
        known = {record["id"]: record for record in records}
        for key, purpose in notes.items():
            if key not in known or not isinstance(purpose, str) or not purpose.strip() or len(purpose) > 400:
                raise ValueError(f"each {label} entry needs a matching ID and 1-400 characters")
            known[key]["purpose"] = purpose.strip()

    records = node.get("classes", [])
    apply("functions", node.get("functions", []), functions)
    apply("classes", records, classes)
    apply("members", (m for c in records for m in c["attributes"] + c["methods"]), members)
