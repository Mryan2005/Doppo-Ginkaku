"""Content-addressed Python/SQL facts for the map. Persist only JSON, never executable trees."""
import ast
from collections import defaultdict, deque
from copy import deepcopy
from hashlib import sha256
import json
import os
from pathlib import Path
import sys
from tempfile import NamedTemporaryFile

from pm_api import contract, routes
from pm_classes import class_contracts
from pm_messages import python_receivers
from pm_quality import inspect_python
from pm_references import References, function_contracts
from pm_sources import index_sources, read_imports, resolve_module
from pm_tables import python_tables, sql_records
from pm_transfers import ObjectReferences


def dependencies(file, imports, units):
    """Resolve both the package and possible imported submodule, including local aliases."""
    targets = set()
    for name, level, member, _ in imports:
        paths = [name]
        if member and member != "*":
            paths.append(".".join(filter(None, (name, member))))
        for path in paths:
            module = resolve_module(file[:-3], path, level, units)
            if module:
                targets.add(module + ".py")
                for folder in Path(module).parents:
                    init = (folder / "__init__").as_posix()
                    if init in units:
                        targets.add(init + ".py")
    return sorted(targets - {file})


def callers(changed, reverse):
    seen = set(changed)
    queue = deque(sorted(seen))
    while queue:
        for file in reverse.get(queue.popleft(), ()):
            if file not in seen:
                queue.append(file)
                seen.add(file)
    return seen


def extract(file, raw, units, measure):
    """Collect file-local contracts once. All cross-file uses are resolved in a second pass."""
    row = dict(sha=sha256(raw).hexdigest(), lines=len(raw.splitlines()), warnings=[], tables=[], ormFields={},
               imports=[], deps=[], classes=[], functions=[], symbols=[], api=[], handles=[], sites=[])
    tree = None

    def warn(_, line, text):
        row["warnings"].append([line, text])

    try:
        if file.endswith(".sql"):
            row["tables"] = list(sql_records(raw.decode("utf-8-sig"), 1))
        else:
            tree = ast.parse(raw)
            if measure:
                row["quality"] = inspect_python(tree)
            row["imports"] = list(read_imports(tree, warn, file))
            row["deps"] = dependencies(file, row["imports"], units)
            row["classes"] = list(class_contracts(tree, file, units))
            row["functions"] = list(function_contracts(tree, file))
            for fn in ast.walk(tree):
                if isinstance(fn, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    row["symbols"].append([file, fn.lineno, fn.name])
                    for method, path, line in routes(fn):
                        row["api"].append([fn.lineno, dict(contract(fn, path, line), method=method, registered=line)])
            row["handles"] = list(python_receivers(tree))
            row["tables"] = list(python_tables(tree, file, warn, raw.decode("utf-8", errors="replace"),
                                               row["ormFields"]))
    except (SyntaxError, UnicodeError, ValueError, RecursionError) as exc:
        row["incomplete"] = True
        warn(file, getattr(exc, "lineno", 0) or 0,
             "无法完整解析 Python 源码" if file.endswith(".py") else "未能读取 SQL 文件")
    return row, tree


def map_directory(root):
    home = Path(os.environ.get("CODEX_HOME") or Path.home() / ".codex").expanduser().resolve()
    key = sha256(os.fsencode(root.resolve())).hexdigest()
    return home / "software-development-framework" / "maps" / key


def index_path(root):
    if os.environ.get("SDF_ISOLATED_REVIEW") == "1":
        raise ValueError("isolated sessions must use a fresh scan without --index")
    path = map_directory(root) / "context.json"
    if path.resolve().is_relative_to(root) or path.is_symlink():
        raise ValueError("keep the local map index outside the project; omit --index for a read-only scan")
    return path


def signature(raw):
    return sha256(json.dumps(raw, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def scanner_version():
    sources = sorted(Path(__file__).resolve().parent.glob("pm_*.py"))
    return signature([sys.version, *[sha256(p.read_bytes()).hexdigest() for p in sources]])


def load_rows(path, version):
    if path.is_file():
        try:
            data = json.loads(path.read_bytes())
            if (data["version"] == version and isinstance(data["rows"], dict)
                    and signature(data["rows"]) == data["checksum"]):
                return data["rows"]
        except (OSError, KeyError, TypeError, ValueError, RecursionError):
            pass  # Corrupt or outdated cache: derive everything again from source.
    return {}


def invalidated_files(names, previous, fingerprints, units):
    removed = previous.keys() - names
    dirty = set(removed)
    reverse = defaultdict(set)
    for file in names:
        old = previous.get(file)
        if not old or old["sha"] != fingerprints.get(file):
            dirty.add(file)
            continue
        # A formerly unresolved import may now bind, even when its caller is unchanged.
        if old["deps"] != dependencies(file, old["imports"], units):
            dirty.add(file)
        for dep in old["deps"]:
            reverse[dep].add(file)
    return dirty, callers(dirty, reverse)


class SourceIndex:
    def __init__(self, root, files, *, fingerprints=None, persist=False, measure=False):
        self.root = root
        files = list(files)
        self.files = frozenset(files)
        self.fingerprints = fingerprints
        self.units = index_sources(files)
        self.rows, self.trees = {}, {}
        self.path = index_path(root) if persist else None
        self.version = scanner_version() if persist else None
        previous = load_rows(self.path, self.version) if persist else {}
        names = {file for file in files if file.endswith((".py", ".sql"))}
        dirty, affected = invalidated_files(names, previous, fingerprints, self.units)
        # Bound the number of live syntax trees on a cold scan of a large repository.
        tree_budget = 2 * 1024 * 1024
        for file in sorted(names):
            if file in affected:
                raw = (root / file).read_bytes()
                row, tree = extract(file, raw, self.units, measure or persist)
                if fingerprints is not None and row["sha"] != fingerprints.get(file):
                    raise ValueError("project changed during the scan; re-run context")
                if tree is not None:
                    tree_budget -= len(raw)
                    self.trees[file] = tree if tree_budget >= 0 else False
                self.rows[file] = row
            else:
                self.rows[file] = previous[file]
        self.stats = dict(parsed=len(names & affected), reused=len(names - affected),
                          affected=len((affected - dirty) & names), removed=len(previous.keys() - names))

    def declarations(self, file):
        # Definitions/link_bases consume private fields and attach mutable reference lists.
        row = self.rows[file]
        classes = deepcopy(row["classes"])
        for cls in classes:
            cls["_origins"] = {k: tuple(v) for k, v in cls["_origins"].items()}
        return classes, deepcopy(row["functions"])

    def references(self, file, definitions):
        row = self.rows[file]
        tree = self.trees.pop(file, None)
        if tree is False:
            raw = (self.root / file).read_bytes()
            if sha256(raw).hexdigest() != row["sha"]:
                raise ValueError("project changed during reference scan")
            tree = ast.parse(raw)
        if tree is None:
            for key, site in row["sites"]:
                if key not in definitions.by_id:
                    raise ValueError("stale map reference; rescan without --index")
                definitions.by_id[key]["uses"].append(site)
        else:
            try:
                References(file, self.units, definitions, row["sites"]).visit(tree)
                if definitions.classes or any(api["routeArgs"] for _, api in row["api"]):
                    ObjectReferences(file, self.units, definitions, row).visit(tree)
            except RecursionError:
                row["warnings"].append([0, "语法树嵌套过深，部分引用未能识别"])

    def save(self):
        if not self.path or not (self.stats["parsed"] or self.stats["removed"]):
            return
        self.path.parent.mkdir(parents=True, mode=0o700, exist_ok=True)
        document = dict(version=self.version, rows=self.rows, checksum=signature(self.rows))
        with NamedTemporaryFile("w", encoding="utf-8", dir=self.path.parent, delete=False) as tmp:
            try:
                json.dump(document, tmp, separators=(",", ":"))
                tmp.close()
                Path(tmp.name).replace(self.path)
            finally:
                Path(tmp.name).unlink(missing_ok=True)
