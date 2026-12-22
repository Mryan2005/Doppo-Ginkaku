"""Comparable Python quality signals. Keep source, literals and query text out of reports."""
import ast
from collections import defaultdict
from hashlib import sha256
from pathlib import Path
import json
import os

from pm_api import dotted
from pm_workspace import source_revision, sources

FUNCTIONS = (ast.FunctionDef, ast.AsyncFunctionDef)
BRANCHES = (ast.If, ast.For, ast.AsyncFor, ast.While, ast.ExceptHandler, ast.IfExp,
            ast.comprehension, ast.match_case)
LONG = 60
COMPLEX = 10
MANY_METHODS = 15


def test_path(file):
    path = Path(file)
    return (path.name.startswith("test_") or path.name.endswith("_test.py") or path.name == "conftest.py"
            or bool({"tests", "test"} & set(path.parts[:-1])))


def production(root):
    return sorted(file for file in sources(root) if file.endswith(".py") and not test_path(file))


def fingerprint(value):
    return sha256(value.encode()).hexdigest()


def body(fn):
    statements = fn.body
    if statements and isinstance(statements[0], ast.Expr) and isinstance(
            getattr(statements[0].value, "value", None), str):
        statements = statements[1:]
    return statements


def clone(fn):
    code = body(fn)
    lines = {n.lineno for stmt in code for n in ast.walk(stmt) if isinstance(n, ast.stmt)}
    if len(lines) >= 3:
        return fingerprint("\n".join(ast.dump(stmt) for stmt in code)), sorted(lines)
    return None


def duplicate_count(groups):
    # A duplicated nested function and its enclosing function can share statement lines.
    counted = set()
    for matches in groups.values():
        ordered = sorted(matches, key=lambda m: (-len(m["lines"]), m["file"], m["lines"][0]))
        for other in ordered[1:]:
            counted.update((other["file"], line) for line in other["lines"])
    return len(counted)


def duplicate_lines(root: Path) -> int:
    """Count surplus function-body statement lines, ignoring comments and docstrings."""
    groups = defaultdict(list)
    for file in production(root):
        tree = ast.parse((root / file).read_bytes())
        for node in ast.walk(tree):
            if isinstance(node, FUNCTIONS) and (match := clone(node)):
                groups[match[0]].append({"file": file, "lines": match[1]})
    return duplicate_count(groups)


def inspect_class(node, result):
    methods = sum(isinstance(s, FUNCTIONS) for s in node.body)
    fields = sorted((s.target.id, ast.dump(s.annotation)) for s in node.body
                    if isinstance(s, ast.AnnAssign) and isinstance(s.target, ast.Name))
    if len(fields) >= 3:
        result["classes"].append([node.lineno, fingerprint(str(fields))])
    if methods > MANY_METHODS:
        result["issues"].append(["largeClasses", node.lineno, methods])


def inspect_function(node, result):
    length = node.end_lineno - node.lineno + 1
    branches = 1 + sum(isinstance(n, BRANCHES) for n in ast.walk(node))
    result["functions"].append([node.lineno, clone(node)])
    if branches > COMPLEX:
        result["issues"].append(["complexFunctions", node.lineno, branches])
    if length > LONG:
        result["issues"].append(["longFunctions", node.lineno, length])
    code = body(node)
    if (len(code) == 1 and isinstance(code[0], ast.Return) and isinstance(code[0].value, ast.Call)
            and not node.decorator_list and not node.name.startswith("_")):
        result["issues"].append(["forwarders", node.lineno, node.name])
    if any(dotted(getattr(d, "func", d)).endswith("deprecated") for d in node.decorator_list):
        result["issues"].append(["deprecated", node.lineno, node.name])


def inspect_returns(node, result):
    for field in ("body", "orelse", "finalbody"):
        statements = getattr(node, field, None)
        if isinstance(statements, list):
            for left, right in zip(statements, statements[1:]):
                if isinstance(left, (ast.Return, ast.Raise, ast.Break, ast.Continue)):
                    result["issues"].append(["unreachable", right.lineno, left.lineno])
                    break


def inspect_python(tree):
    result = dict(functions=[], classes=[], issues=[], queries=[])
    for node in ast.walk(tree):
        if isinstance(node, ast.ClassDef):
            inspect_class(node, result)
        if isinstance(node, FUNCTIONS):
            inspect_function(node, result)
        if isinstance(node, ast.Call) and dotted(node.func).split(".")[-1] in ("execute", "executemany"):
            arg = node.args[0] if node.args else None
            if isinstance(arg, ast.Constant) and isinstance(arg.value, str):
                result["queries"].append([node.lineno, fingerprint(" ".join(arg.value.split()))])
        inspect_returns(node, result)
    return result


def cycles(graph):
    """Strongly connected import groups, without recursing through long import chains."""
    seen, order, reverse = finish_order(graph)
    while order:
        key = order.pop()
        if key not in seen:
            continue
        group, pending = [], [key]
        while pending:
            node = pending.pop()
            if node in seen:
                seen.remove(node)
                group.append(node)
                pending.extend(reverse[node])
        if len(group) > 1:
            yield sorted(group)


def finish_order(graph):
    seen, order, reverse = set(), [], defaultdict(list)
    for source, targets in graph.items():
        for target in targets:
            reverse[target].append(source)
        pending = [(source, False)]
        while pending:
            key, done = pending.pop()
            if done:
                order.append(key)
            elif key not in seen:
                seen.add(key)
                pending.append((key, True))
                pending.extend((t, False) for t in graph[key] if t in graph)
    return seen, order, reverse


def collect_findings(file, row, clones, structures, queries, findings):
    facts = row["quality"]
    for line, match in facts["functions"]:
        if match:
            clones[match[0]].append(dict(file=file, line=line, lines=match[1]))
    for field, groups in (("classes", structures), ("queries", queries)):
        for line, key in facts[field]:
            groups[key].append(dict(file=file, line=line))
    for label, line, value in facts["issues"]:
        findings[label].append(dict(file=file, line=line, detail=value))
    for target in row["deps"]:
        if ({"storage", "models", "repositories", "persistence"} & set(Path(file).parts)
                and {"views", "ui", "api", "controllers"} & set(Path(target).parts)):
            findings["layerCandidates"].append(dict(file=file, imports=target))


def summarize_clones(clones, findings):
    duplicate = duplicate_count(clones)
    for group in findings["duplicateBodies"]:
        for item in group:
            item["lines"] = len(item["lines"])
    return duplicate


def signals(rows):
    clones, structures, queries = defaultdict(list), defaultdict(list), defaultdict(list)
    files = {f: r for f, r in rows.items() if f.endswith(".py") and not test_path(f)}
    findings = defaultdict(list)
    total = 0
    for file, row in files.items():
        if row.get("incomplete"):
            findings["unparsed"].append({"file": file})
            continue
        total += row["lines"]
        collect_findings(file, row, clones, structures, queries, findings)
    findings["importCycles"] = list(cycles({file: row["deps"] for file, row in files.items()}))
    for label, groups in (("duplicateBodies", clones), ("duplicateStructures", structures), ("duplicateQueries", queries)):
        findings[label] = [v for v in groups.values() if len(v) > 1]
    duplicate = summarize_clones(clones, findings)
    labels = ("importCycles", "complexFunctions", "longFunctions", "largeClasses", "duplicateBodies",
              "duplicateStructures", "duplicateQueries", "forwarders", "layerCandidates", "unreachable",
              "deprecated", "unparsed")
    metrics = {label: len(findings[label]) for label in labels}
    metrics.update(pythonFiles=len(files), sourceLines=total, duplicateLines=duplicate,
                   duplicatePercent=round(100 * duplicate / total, 2) if total else None)
    return metrics, findings


def add_quality(actions):
    cli = actions.add_parser("quality", help="review Python maintainability changes; signals are advisory")
    choice = cli.add_mutually_exclusive_group()
    choice.add_argument("--baseline", type=Path, help="save a new pre-edit snapshot outside the project")
    choice.add_argument("--before", type=Path, help="compare to a saved snapshot")
    cli.add_argument("--allow", action="append", default=[], help="expected change file or directory, repeatable")
    cli.add_argument("--file", action="append", default=[], help="also include a non-source file in the scope")
    cli.add_argument("--decisions", type=Path, help="optional source-backed rule and reuse evidence for --before")
    cli.add_argument("--limit", type=int, default=6)
    cli.add_argument("--index", action="store_true")
    cli.add_argument("--no-save", action="store_true")


def decision_sites(rows):
    calls = defaultdict(set)
    for file, row in rows.items():
        for key, site in row["sites"]:
            if site["kind"] == "call":
                calls[file, site["line"]].add(key)
    return calls


def decisions(path, rows, changed, prior):
    """Count only declared changes with source locations, and independently linked calls."""
    raw = json.loads(path.read_bytes())
    if not isinstance(raw, dict) or set(raw) != {"rules", "reuse"}:
        raise ValueError("provide rules and reuse lists")
    calls = decision_sites(rows)
    result = {}
    for category in ("rules", "reuse"):
        found = set()
        if not isinstance(raw[category], list):
            raise ValueError("provide rules and reuse lists")
        for entry in raw[category]:
            if not isinstance(entry, dict):
                raise ValueError("expected a decision with requirement, file and line")
            file, line, key = entry.get("file"), entry.get("line"), entry.get("requirement")
            if (not isinstance(file, str) or file not in changed or file not in rows or type(line) is not int
                    or not 1 <= line <= rows[file]["lines"] or not isinstance(key, str) or not key.strip()):
                raise ValueError("decision must cite a requirement and a valid line of a changed source")
            if category == "rules":
                found.add((file, line))
            else:
                target = entry.get("target")
                if not isinstance(target, str) or target not in calls.get((file, line), ()) or target not in prior:
                    raise ValueError("reuse must cite a resolved call to an existing symbol")
                found.add(target)
        result[category] = len(found)
    return result


def definitions(rows):
    symbols = {}
    for row in rows.values():
        for fn in row["functions"]:
            symbols[fn["id"]] = fn["name"]
        for cls in row["classes"]:
            for method in cls["methods"]:
                key = f'{cls["file"]}:{method["line"]}:{method["name"]}'
                symbols[key] = cls["name"] + "." + method["name"]
    return symbols


def valid_percentage(value, lines):
    return type(value) in (int, float) and 0 <= value <= 100 if lines else value is None


def load_baseline(path, snapshot):
    metrics = snapshot["metrics"]
    old = json.loads(path.read_bytes())
    if (not isinstance(old, dict) or any(old.get(k) != snapshot[k] for k in ("schema", "project", "files"))
            or not isinstance(old.get("hashes"), dict)
            or old.get("revision") != source_revision(old["hashes"])
            or not isinstance(old.get("symbols"), dict) or not isinstance(old.get("metrics"), dict)
            or old["metrics"].keys() != metrics.keys() or any(
                not (type(v) is int and v >= 0) for k, v in old["metrics"].items() if k != "duplicatePercent")
            or not valid_percentage(old["metrics"]["duplicatePercent"], old["metrics"]["sourceLines"])):
        raise ValueError("use a quality baseline from this project with the same file scope")
    return old


def check_scope(args, changed, report):
    allowed = [Path(name) for name in args.allow]
    if any(p.is_absolute() or ".." in p.parts or p == Path(".") for p in allowed):
        raise ValueError("use project-relative --allow paths")
    outside = sorted(f for f in changed if not any(Path(f).is_relative_to(base) for base in allowed))
    report.update(outOfScope=outside[:args.limit], outOfScopeCount=len(outside))


def compare_baseline(args, rows, snapshot, report):
    old = load_baseline(args.before, snapshot)
    hashes, metrics = snapshot["hashes"], snapshot["metrics"]
    changed = {k for k in old["hashes"].keys() | hashes.keys() if old["hashes"].get(k) != hashes.get(k)}
    report.update(before=old["metrics"], beforeRevision=old["revision"], changedCount=len(changed),
                  changed=sorted(changed)[:args.limit], delta={
                      k: value - old["metrics"][k] if value is not None and old["metrics"][k] is not None else None
                      for k, value in metrics.items()})
    if args.allow:
        check_scope(args, changed, report)
    if args.decisions:
        prior = {k for k, name in snapshot["symbols"].items() if old["symbols"].get(k) == name}
        report["declared"] = decisions(args.decisions, rows, changed, prior)


def report_examples(details, limit):
    # Bound both the number of findings and the sites per duplicate/cycle group.
    items = []
    for kind, values in details.items():
        for number, value in enumerate(values[:limit]):
            items.append((number, kind, value[:5] if isinstance(value, list) else value))
    return [dict(kind=kind, evidence=value) for _, kind, value in sorted(items)[:limit]]


def flag_incomplete(report, metrics):
    if any(not snapshot["pythonFiles"] or snapshot["unparsed"] for snapshot in (metrics, report.get("before", metrics))):
        report["gap"] = "incomplete Python coverage; verify manually, do not claim a quality improvement"
        for key in report.get("delta", {}):
            if key not in ("pythonFiles", "unparsed"):
                report["delta"][key] = None


def quality_report(root, rows, args, pin, hashes):
    if not 1 <= args.limit <= 50:
        raise ValueError("quality limit must be in 1..50")
    if (args.decisions or args.allow) and not args.before:
        raise ValueError("--decisions and --allow require --before")
    metrics, details = signals(rows)
    snapshot = dict(schema=1, project=sha256(os.fsencode(root)).hexdigest(), revision=pin["revision"],
                    files=pin["files"], hashes=hashes, metrics=metrics, symbols=definitions(rows))
    report = dict(revision=pin["revision"], metrics=metrics, advisory=True)
    if args.baseline:
        if args.no_save or args.baseline.resolve().is_relative_to(root):
            raise ValueError("save a new baseline outside the project, and never in no-save mode")
        with args.baseline.open("x", encoding="utf-8") as output:
            json.dump(snapshot, output, separators=(",", ":"))
        report["baseline"] = "saved"
    if args.before:
        compare_baseline(args, rows, snapshot, report)
    report["examples"] = report_examples(details, args.limit)
    flag_incomplete(report, metrics)
    return report
