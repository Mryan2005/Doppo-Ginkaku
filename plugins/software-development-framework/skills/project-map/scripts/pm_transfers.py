"""Trace structured Python objects and explicit route parameters across boundaries."""
import ast
from collections import Counter, defaultdict, deque

from pm_api import dotted, literal
from pm_classes import typename
from pm_references import References
from pm_transfer_notes import KINDS


def dependency(expr):
    """FastAPI injects dependencies separately from the request body."""
    return isinstance(expr, ast.Call) and dotted(expr.func).split(".")[-1] in ("Depends", "Security")


def path_parameter(arg, default):
    """Exclude parameters explicitly bound to other FastAPI sources."""
    annotation = arg.annotation
    markers = [default]
    if (isinstance(annotation, ast.Subscript) and dotted(annotation.value).split(".")[-1] == "Annotated"
            and isinstance(annotation.slice, ast.Tuple)):
        markers.extend(annotation.slice.elts[1:])
    for marker in markers:
        if not isinstance(marker, ast.Call):
            continue
        kind = dotted(marker.func).split(".")[-1]
        if kind in ("Depends", "Security", "Query", "Header", "Body", "Cookie", "Form", "File"):
            return False
        if kind == "Path" and any(kw.arg == "alias" and literal(kw.value) != arg.arg for kw in marker.keywords):
            return False
    return True


class ObjectReferences(References):
    """Reuse the scanner's name bindings on the same AST, isolated from stamped references."""

    def __init__(self, file, units, definitions, row):
        super().__init__(file, units, definitions)
        self.routes = defaultdict(set)
        for line, api in row["api"]:
            self.routes[line].update(api["routeArgs"])
        self.facts = row["objects"] = dict(inputs=[], calls=[], returns=[], paths=[])
        self.declared = self.ignored = self.awaited = None

    def record(self, member, node, kind):
        # The ordinary References pass already attached member uses.
        pass

    def visit_ExceptHandler(self, node):
        # Exception and pattern captures store names as strings, without a Name(Store) node.
        name = getattr(node, "name", None) or getattr(node, "rest", None)
        if name:
            self.shadow(name)
        self.generic_visit(node)

    visit_MatchAs = visit_MatchStar = visit_MatchMapping = visit_ExceptHandler

    def annotated(self, annotation):
        if isinstance(annotation, ast.Subscript):
            base = dotted(annotation.value).split(".")[-1]
            if base == "Annotated" and isinstance(annotation.slice, ast.Tuple):
                if any(dependency(item) for item in annotation.slice.elts[1:]):
                    return None
                return self.annotated(annotation.slice.elts[0])
            if base == "Optional":
                return self.annotated(annotation.slice)
        if isinstance(annotation, ast.BinOp) and isinstance(annotation.op, ast.BitOr):
            for one, other in ((annotation.left, annotation.right), (annotation.right, annotation.left)):
                if isinstance(other, ast.Constant) and other.value is None:
                    return self.annotated(one)
        return super().annotated(annotation)

    def resolve(self, expr):
        awaited = isinstance(expr, ast.Await)
        if awaited:
            expr = expr.value
        if not isinstance(expr, ast.Call) or dotted(expr.func) == "super":
            return super().resolve(expr)
        target = self.resolve(expr.func)
        if target and target[0] == "class":
            return "instance", target[1]
        if target and target[0] in ("function", "method"):
            if awaited or not self.defs.by_id[target[1]]["isAsync"]:
                return "result", target[1]

    def visit_Await(self, node):
        old, self.awaited = self.awaited, node.value
        self.visit(node.value)
        self.awaited = old

    def visit_FunctionDef(self, node):
        old, self.declared = self.declared, self.annotated(node.returns)
        if node.lineno in self.routes:
            args = node.args
            positional = args.posonlyargs + args.args
            defaults = [None] * (len(positional) - len(args.defaults)) + args.defaults
            for arg, default in zip(positional + args.kwonlyargs, defaults + args.kw_defaults):
                if dependency(default) or arg.arg in ("self", "cls"):
                    continue
                binding = self.annotated(arg.annotation)
                if binding:
                    self.facts["inputs"].append([node.lineno, arg.lineno, binding[1], arg.arg])
                elif arg.arg in self.routes[node.lineno] and path_parameter(arg, default):
                    key = f"path:{self.file}:{node.lineno}:{arg.arg}"
                    self.argument_bindings[arg] = ("path", key)
                    self.facts["paths"].append([node.lineno, arg.lineno, key, arg.arg, typename(arg.annotation)])
        super().visit_FunctionDef(node)
        self.declared = old

    visit_AsyncFunctionDef = visit_FunctionDef

    def visit_Expr(self, node):
        # A bare call discards its result. Its arguments can still carry objects.
        old = self.ignored
        self.ignored = node.value.value if isinstance(node.value, ast.Await) else node.value
        self.visit(node.value)
        self.ignored = old

    def visit_Call(self, node):
        dest = self.resolve(node.func)
        if self.caller and dest and dest[0] in ("function", "method"):
            if self.defs.by_id[dest[1]]["isAsync"] and node is not self.awaited:
                self.generic_visit(node)
                return
            values = node.args + [kw.value for kw in node.keywords if kw.arg]
            args = [binding for expr in values if (binding := self.resolve(expr))
                    and (binding[0] in ("instance", "result")
                         or binding[0] == "path" and isinstance(expr, ast.Name))]
            if args or node is not self.ignored:
                self.facts["calls"].append([self.caller["id"], dest[1], node.lineno, args, node is not self.ignored])
        self.generic_visit(node)

    def visit_Return(self, node):
        if self.caller and node.value is not None:
            value = self.resolve(node.value)
            if not value and isinstance(node.value, (ast.Name, ast.Call, ast.Await, ast.Attribute)):
                value = self.declared
            if value and value[0] in ("instance", "result"):
                self.facts["returns"].append([self.caller["id"], node.lineno, value])
        self.generic_visit(node)


def declared_fields(cls, columns):
    fields = {}
    for attr in cls["attributes"]:
        name, typ = attr["name"], attr["type"]
        if (not typ or name.startswith("_") or attr["kind"] == "property"
                or typ.split("[")[0].split(".")[-1] in ("ClassVar", "InitVar", "KW_ONLY")):
            continue
        if typ.startswith("Mapped[") and typ.endswith("]"):
            typ = typ[7:-1]
        fields[name] = typ
    for name, typ in columns.items():
        fields.setdefault(name, typ)
    return fields


def schemas(index, definitions):
    """Only field declarations and explicit table mappings, never row values or defaults."""
    tables = {f"{file}:{line}": name for file, row in index.rows.items()
              for name, op, line, *_ in row["tables"] if op == "ORM 映射"}
    declared = {key: declared_fields(cls, index.rows[cls["file"]]["ormFields"].get(str(cls["line"]), {}))
                for key, cls in definitions.classes.items()}
    result = {}
    for key, cls in definitions.classes.items():
        ancestors = {}
        parent = key
        while parent and parent not in ancestors:
            ancestors[parent] = declared[parent]
            parent = definitions.parent.get(parent)
        fields = {}
        for own in reversed(ancestors.values()):
            fields.update(own)
        if fields:
            obj = dict(id="python:" + key, name=cls["name"], file=cls["file"], line=cls["line"],
                       fields=[dict(name=name, type=typ) for name, typ in fields.items()])
            if key in tables:
                obj["table"] = tables[key]
            result[key] = obj
    return result


def boundaries(nodes):
    functions, routes = {}, defaultdict(list)
    for key, n in nodes.items():
        if n["kind"] == "api":
            at = n["evidence"][0]
            routes[at["file"], at["line"]].append(key)
        for fn in n.get("functions", []):
            functions[fn["id"]] = key, fn["file"], fn["line"], fn["name"]
        for cls in n.get("classes", []):
            for m in cls["methods"]:
                functions[m["id"]] = key, cls["file"], m["line"], cls["name"] + "." + m["name"]
    counts = Counter((key, name) for key, _, _, name in functions.values())
    endpoints, handlers = {}, {}
    for ident, (key, file, at, name) in functions.items():
        if counts[key, name] > 1:
            name = file[:-3].replace("/", ".") + "." + name
        endpoints[ident] = key, name
        handlers[file, at] = ident

    return functions, endpoints, routes, handlers


def returned_objects(facts, objects):
    # Resolve chains such as a handler returning service.save(dto). Never infer
    # a return from the presence of a call or from its argument types.
    results, delegates = defaultdict(set), defaultdict(list)
    pending = deque()
    for _, row in facts:
        for caller, _, (kind, key) in row["returns"]:
            if kind == "result":
                delegates[key].append(caller)
            elif key in objects:
                pending.append((caller, key))
    while pending:
        caller, key = pending.popleft()
        if key not in results[caller]:
            results[caller].add(key)
            pending.extend((other, key) for other in delegates[caller])
    return {caller: sorted(keys) for caller, keys in results.items()}


def call_transfers(row, endpoints, results):
    for caller, dest, line, args, consumed in row["calls"]:
        a, b = endpoints.get(caller), endpoints.get(dest)
        for kind, ref in args:
            keys = results.get(ref, ()) if kind == "result" else [ref]
            for key in keys:
                yield key, a, b, "argument", line
        if consumed:
            for key in results.get(dest, ()):
                yield key, b, a, "return", line


def route_transfers(file, row, endpoints, results, functions, handlers, routes):
    for at, line, key, param in row["inputs"]:
        handler = endpoints.get(handlers.get((file, at)))
        for api in routes[file, at]:
            yield key, (api, ""), handler, "request", line, param
    for caller, line, (kind, ref) in row["returns"]:
        if caller not in functions:
            continue
        for api in routes.get((file, functions[caller][2]), ()):
            keys = results.get(ref, ()) if kind == "result" else [ref]
            for key in keys:
                yield key, endpoints[caller], (api, ""), "response", line, ""


def path_inputs(file, paths, routes, handlers, endpoints, nodes, structured):
    for at, line, key, name, typ in paths:
        handler = endpoints.get(handlers.get((file, at)))
        if not handler:
            continue
        for api in routes[file, at]:
            if api not in structured and name in nodes[api]["api"]["routeArgs"]:
                obj = dict(id=key, name=name, file=file, line=line,
                           valueKind="path", valueType=typ or "未标注")
                yield obj, api, handler


class Transfers:
    """Collect each directed, source-backed transfer once."""

    def __init__(self, objects):
        self.objects = objects
        self.rows, self.used, self.seen = [], {}, set()

    def add(self, key, start, end, kind, file, line, param=""):
        if key not in self.objects or not start or not end or start == end:
            return
        identity = key, start, end, kind, file, line, param
        if identity in self.seen:
            return
        self.seen.add(identity)
        obj = self.used[key] = self.objects[key]
        label = KINDS[kind]
        detail = label + " " + obj["name"] + (" · " + param if param else "")
        self.rows.append(dict(objectId=obj["id"], source=start[0], target=end[0],
                         fromFunction=start[1], toFunction=end[1], kind=kind, label=label,
                         detail=detail[:120], file=file, line=line))


def transfer_data(index, definitions, nodes):
    objects = schemas(index, definitions)
    if not objects and not any(row.get("objects", {}).get("paths") for row in index.rows.values()):
        return [], []
    functions, endpoints, routes, handlers = boundaries(nodes)
    facts = [(file, row["objects"]) for file, row in index.rows.items() if "objects" in row]
    results = returned_objects(facts, objects)

    transfers = Transfers(objects)
    for file, row in facts:
        structured = set()
        for key, a, b, kind, at, param in route_transfers(file, row, endpoints, results, functions, handlers, routes):
            transfers.add(key, a, b, kind, file, at, param)
            if key in objects and a and b:
                structured.add(a[0] if kind == "request" else b[0])
        for obj, api, handler in path_inputs(file, row["paths"], routes, handlers, endpoints, nodes, structured):
            objects[obj["id"]] = obj
            transfers.add(obj["id"], (api, ""), handler, "request", file, obj["line"])
        for key, a, b, kind, at in call_transfers(row, endpoints, results):
            transfers.add(key, a, b, kind, file, at)
    return list(transfers.used.values()), transfers.rows
