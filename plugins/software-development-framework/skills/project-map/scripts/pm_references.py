"""Trace local Python functions and members with statically identifiable bindings."""
import ast
from collections import defaultdict

from pm_api import dotted
from pm_classes import signature
from pm_sources import resolve_module

MUTATORS = {
    "list": {"append", "extend", "insert", "pop", "remove", "reverse", "sort", "clear"},
    "dict": {"update", "setdefault", "pop", "popitem", "clear"},
    "set": {"add", "discard", "remove", "pop", "update", "clear"},
}


def unique(items):
    return items[0] if len(items) == 1 else None


class Bindings(ast.NodeVisitor):
    """Count bindings in one namespace, without importing or executing the module."""

    def __init__(self, body):
        self.counts = defaultdict(int)
        for stmt in body:
            self.visit(stmt)

    def visit_FunctionDef(self, node):
        self.counts[node.name] += 1

    visit_AsyncFunctionDef = visit_ClassDef = visit_FunctionDef

    def visit_Lambda(self, node):
        pass

    visit_ListComp = visit_SetComp = visit_DictComp = visit_GeneratorExp = visit_Lambda

    def visit_Name(self, node):
        if not isinstance(node.ctx, ast.Load):
            self.counts[node.id] += 1

    def visit_alias(self, node):
        self.counts[node.asname or node.name.split(".")[0]] += 1

    def visit_ExceptHandler(self, node):
        if node.name:
            self.counts[node.name] += 1
        self.generic_visit(node)


def function_contracts(tree, file):
    """Keep module-level functions distinct from class members and nested callbacks."""
    functions = [f for f in tree.body if isinstance(f, (ast.FunctionDef, ast.AsyncFunctionDef))]
    if not functions:
        return
    counts = Bindings(tree.body).counts
    for fn in functions:
        yield dict(id=f"function:{file}:{fn.lineno}", name=fn.name, file=file, line=fn.lineno,
                   kind="function", signature=signature(fn, "static"), uses=[],
                   unique=counts[fn.name] == 1, isAsync=isinstance(fn, ast.AsyncFunctionDef))


class Definitions:
    def __init__(self, classes, functions=()):
        self.classes = {c["id"]: c for c in classes}
        self.names = defaultdict(list)
        self.members = defaultdict(list)
        self.by_id, self.containers = {}, {}
        self.functions = defaultdict(dict)
        for fn in functions:
            self.by_id[fn["id"]] = fn
            if fn.pop("unique"):
                self.functions[fn["file"]][fn["name"]] = ("function", fn["id"])
        for c in classes:
            self.names[c["file"], c["name"]].append(c["id"])
            for m in c["attributes"] + c["methods"]:
                m.update(id=f'{c["file"]}:{m["line"]}:{m["name"]}', uses=[])
                self.members[c["id"], m["name"]].append(m)
                self.by_id[m["id"]] = m
                container = m.pop("_container", None) or m.get("type", "").split("[")[0]
                if container in MUTATORS:
                    self.containers[m["id"]] = container
        # Do not infer inheritance from a matching short name or guess multiple dispatch.
        self.parent = {}
        for c in classes:
            if len(c["bases"]) == 1:
                key = c["_origins"].get(c["bases"][0])
                if key and (target := unique(self.names[key])):
                    self.parent[c["id"]] = target

    def named(self, file, name):
        fn = self.functions.get(file, {}).get(name)
        if fn:
            return fn
        key = unique(self.names.get((file, name), []))
        return ("class", key) if key else None

    def member(self, owner, name):
        seen = set()
        while owner and owner not in seen:
            seen.add(owner)
            rows = self.members.get((owner, name))
            if rows:
                return unique(rows)
            owner = self.parent.get(owner)


class SymbolScope(ast.NodeVisitor):
    """Track lexical bindings and resolve calls without running project code."""

    def __init__(self, file, units, definitions, sites=None):
        self.sites = sites
        self.file, self.units, self.defs = file, units, definitions
        self.env, self.fields = {}, {}
        self.argument_bindings = {}
        self.module_paths = defaultdict(set)
        self.scope, self.owner, self.caller = "", None, None
        self.seen = set()

    def resolve_attribute(self, expr):
        path = dotted(expr)
        if path in self.env:
            return self.env[path]
        parent = self.resolve(expr.value)
        if not parent:
            return None
        kind, key = parent
        if kind == "module":
            return self.defs.named(key, expr.attr)
        if kind in ("class", "instance"):
            member = self.defs.member(key, expr.attr)
            if member and "signature" in member:
                return ("method", member["id"])
            return self.fields.get((key, expr.attr))

    def bind_parameters(self, args):
        positional = args.posonlyargs + args.args
        for arg in positional + args.kwonlyargs + [args.vararg, args.kwarg]:
            if arg:
                annotation = self.argument_bindings.get(arg) or self.annotated(arg.annotation)
                self.shadow(arg.arg)
                self.env[arg.arg] = annotation
        if self.caller and positional and self.caller["kind"] not in ("static", "function"):
            kind = "class" if self.caller["kind"] == "class" else "instance"
            self.env[positional[0].arg] = (kind, self.owner)

    def bind_caller(self, node, module_function):
        if self.owner and not self.caller:
            member = self.defs.member(self.owner, node.name)
            self.caller = member if member and node.lineno in (member["line"], member.get("setterLine")) else None
        else:
            self.caller = self.defs.by_id.get(f"function:{self.file}:{node.lineno}") if module_function else None
        if self.caller and self.caller["kind"] == "property":
            self.scope = self.scope[:-2] + (".setter" if self.caller.get("setterLine") == node.lineno else ".getter")

    def shadow(self, name):
        self.env.pop(name, None)
        for path in self.module_paths.get(name, ()):
            self.env.pop(path, None)

    def resolve(self, expr):
        if isinstance(expr, ast.Name):
            return self.env.get(expr.id)
        if isinstance(expr, ast.Attribute):
            return self.resolve_attribute(expr)
        if isinstance(expr, ast.Call):
            if isinstance(expr.func, ast.Name) and expr.func.id == "super" and not expr.args:
                base = self.defs.parent.get(self.owner)
                return ("instance", base) if base else None
            binding = self.resolve(expr.func)
            if binding and binding[0] == "class":
                return ("instance", binding[1])

    def annotated(self, annotation):
        if isinstance(annotation, ast.Constant) and isinstance(annotation.value, str):
            target = self.env.get(annotation.value)
        else:
            target = self.resolve(annotation)
        return ("instance", target[1]) if target and target[0] == "class" else None


class References(SymbolScope):
    """Visit expressions and record their source locations in the active scope."""

    def record(self, member, node, kind):
        if not member:
            return
        key = member["id"], self.scope, node.lineno, kind
        if key in self.seen:
            return
        self.seen.add(key)
        site = dict(file=self.file, line=node.lineno, who=self.scope or "模块顶层", kind=kind)
        if self.caller:
            field = "functionId" if self.caller["kind"] == "function" else "callerId"
            site[field] = self.caller["id"]
        member["uses"].append(site)
        if self.sites is not None:
            self.sites.append((member["id"], site))

    def visit_ImportFrom(self, node):
        source = resolve_module(self.file[:-3], node.module or "", node.level, self.units)
        for alias in node.names:
            name = alias.asname or alias.name
            if alias.name == "*":
                if source:
                    for file, symbol in self.defs.names:
                        if file == source+".py" and not symbol.startswith("_") and "." not in symbol:
                            self.env[symbol] = self.defs.named(file, symbol)
                continue
            target = self.defs.named(source+".py", alias.name) if source else None
            if not target:
                path = ".".join(filter(None, (node.module, alias.name)))
                module = resolve_module(self.file[:-3], path, node.level, self.units)
                if module:
                    target = ("module", module+".py")
            self.env[name] = target

    def visit_Import(self, node):
        for alias in node.names:
            source = resolve_module(self.file[:-3], alias.name, 0, self.units)
            name = alias.asname or alias.name
            if "." in name:
                self.module_paths[name.split(".")[0]].add(name)
            self.env[name] = ("module", source+".py") if source else None

    def visit_ClassDef(self, node):
        key = f"{self.file}:{node.lineno}"
        if key not in self.defs.classes:
            return
        self.env[node.name] = ("class", key)
        old = self.env, self.scope, self.owner, self.caller
        self.env, self.scope, self.owner, self.caller = self.env.copy(), self.defs.classes[key]["name"], key, None
        # Resolve constructor fields even if their users appear earlier in the class.
        methods = [s for s in node.body if isinstance(s, (ast.FunctionDef, ast.AsyncFunctionDef))]
        for stmt in node.body:
            if not isinstance(stmt, (ast.FunctionDef, ast.AsyncFunctionDef)):
                self.visit(stmt)
        for stmt in sorted(methods, key=lambda fn: fn.name != "__init__"):
            self.visit(stmt)
        self.env, self.scope, self.owner, self.caller = old

    def visit_FunctionDef(self, node):
        old = self.env, self.scope, self.owner, self.caller
        self.env = self.env.copy()
        module_function = not self.scope
        if module_function or (self.owner and not self.caller):
            # At call time, global functions defined later in the file can be visible.
            for name, target in self.defs.functions.get(self.file, {}).items():
                self.env.setdefault(name, target)
        # Local bindings shadow globals even in a project containing only classes.
        for name in Bindings(node.body).counts:
            self.shadow(name)
        self.scope = (self.scope+"." if self.scope else "")+node.name+"()"
        self.bind_caller(node, module_function)
        self.bind_parameters(node.args)
        for stmt in node.body:
            self.visit(stmt)
        self.env, self.scope, self.owner, self.caller = old
        self.env[node.name] = self.defs.functions.get(self.file, {}).get(node.name) if not self.scope else None

    visit_AsyncFunctionDef = visit_FunctionDef

    def visit_Name(self, node):
        # Unknown bindings (loop variables, unpacking, with-as, deletion) shadow prior ones.
        if not isinstance(node.ctx, ast.Load):
            self.shadow(node.id)
        else:
            target = self.resolve(node)
            if target and target[0] == "function":
                self.record(self.defs.by_id[target[1]], node, "reference")

    def visit_Lambda(self, node):
        old = self.env, self.scope, self.caller
        self.env, self.scope, self.caller = self.env.copy(), (self.scope or "模块顶层") + ".<lambda>", None
        args = node.args
        for arg in args.posonlyargs + args.args + args.kwonlyargs + [args.vararg, args.kwarg]:
            if arg:
                self.shadow(arg.arg)
        self.visit(node.body)
        self.env, self.scope, self.caller = old

    def visit_ListComp(self, node):
        old, self.env = self.env, self.env.copy()
        for generator in node.generators:
            self.visit(generator.iter)
            self.visit(generator.target)
            for test in generator.ifs:
                self.visit(test)
        if isinstance(node, ast.DictComp):
            self.visit(node.key)
            self.visit(node.value)
        else:
            self.visit(node.elt)
        self.env = old

    visit_GeneratorExp = visit_SetComp = visit_DictComp = visit_ListComp

    def visit_If(self, node):
        self.visit(node.test)
        before = self.env.copy(), self.fields.copy()
        for stmt in node.body:
            self.visit(stmt)
        then_env, then_fields = self.env, self.fields
        self.env, self.fields = before
        for stmt in node.orelse:
            self.visit(stmt)
        # A binding must agree on both paths to survive a conditional assignment.
        self.env = {k: v for k, v in self.env.items() if then_env.get(k) == v}
        self.fields = {k: v for k, v in self.fields.items() if then_fields.get(k) == v}

    def visit_Assign(self, node):
        if node.value:
            self.visit(node.value)
        binding = self.resolve(node.value) or self.annotated(getattr(node, "annotation", None))
        for target in node.targets if isinstance(node, ast.Assign) else [node.target]:
            if isinstance(target, ast.Name):
                self.shadow(target.id)
                self.env[target.id] = binding
                if self.owner and self.scope == self.defs.classes[self.owner]["name"]:
                    self.fields[self.owner, target.id] = binding
            elif isinstance(target, ast.Attribute):
                receiver = self.resolve(target.value)
                if receiver and receiver[1] == self.owner and self.caller and self.caller["name"] == "__init__":
                    self.fields[self.owner, target.attr] = binding
                if node.value:
                    self.visit(target)
            else:
                self.visit(target)

    visit_AnnAssign = visit_Assign

    def visit_Call(self, node):
        target = self.resolve(node.func)
        if target and target[0] == "class":
            self.record(self.defs.member(target[1], "__init__"), node, "call")
        if target and target[0] in ("method", "function"):
            self.record(self.defs.by_id[target[1]], node, "call")
            if isinstance(node.func, ast.Attribute):
                self.visit(node.func.value)
        else:
            receiver = node.func
            if isinstance(node.func, ast.Attribute) and isinstance(node.func.value, ast.Attribute):
                field = node.func.value
                obj = self.resolve(field.value)
                member = self.defs.member(obj[1], field.attr) if obj else None
                container = self.defs.containers.get(member["id"]) if member else None
                if node.func.attr in MUTATORS.get(container, ()):
                    self.record(member, field, "mutate")
                    receiver = field.value
            self.visit(receiver)
        for value in node.args + node.keywords:
            self.visit(value)

    def visit_Attribute(self, node):
        obj = self.resolve(node.value)
        if obj and obj[0] == "module" and isinstance(node.ctx, ast.Load):
            target = self.defs.named(obj[1], node.attr)
            if target and target[0] == "function":
                self.record(self.defs.by_id[target[1]], node, "reference")
        if obj and obj[0] in ("class", "instance"):
            member = self.defs.member(obj[1], node.attr)
            if member and "signature" in member:
                if isinstance(node.ctx, ast.Load):
                    self.record(member, node, "reference")
            else:
                self.record(member, node, "read" if isinstance(node.ctx, ast.Load) else "write")
        self.visit(node.value)

    def visit_AugAssign(self, node):
        if isinstance(node.target, ast.Attribute):
            obj = self.resolve(node.target.value)
            if obj:
                self.record(self.defs.member(obj[1], node.target.attr), node.target, "read")
        self.generic_visit(node)

    def visit_Subscript(self, node):
        obj = self.resolve(node.value)
        if obj and obj[0] == "instance" and isinstance(node.slice, ast.Constant):
            cls = self.defs.classes[obj[1]]
            if "scrapy.Item" in cls["bases"] and isinstance(node.slice.value, str):
                member = self.defs.member(obj[1], node.slice.value)
                self.record(member, node, "read" if isinstance(node.ctx, ast.Load) else "write")
        if isinstance(node.value, ast.Attribute) and not isinstance(node.ctx, ast.Load):
            field = node.value
            receiver = self.resolve(field.value)
            if receiver:
                self.record(self.defs.member(receiver[1], field.attr), node, "mutate")
                self.visit(field.value)
                self.visit(node.slice)
                return
        self.generic_visit(node)
