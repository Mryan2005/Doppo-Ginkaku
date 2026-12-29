"""Locate a definition in one file, with the map's static evidence and an optional pinned body."""
import ast
from hashlib import sha256
from io import BytesIO, TextIOWrapper
from tokenize import detect_encoding

from pm_classes import signature, typename
from pm_graph import graph
from pm_reading import catalog
from pm_sources import add_file
from pm_ts_symbols import call_candidates, script_matches


def check_query(args, fingerprints):
    if args.path not in fingerprints:
        raise ValueError("use a recognized project-relative source file without symlinks; check the path or use --file")
    if not args.name.strip() or (args.line is not None and args.line < 1):
        raise ValueError("expected a nonempty name and a positive declaration line")
    if args.start < 0 or not 1 <= args.limit <= 50:
        raise ValueError("expected nonnegative start and limit in 1..50")
    if (args.body or args.line) and not args.expect:
        raise ValueError("use --expect with the revision from symbol or context before selecting a line or body")


def definitions(node, prefix=""):
    """Keep lexical names for nested callbacks even where the map has no reference record."""
    if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
        name = prefix + node.name
        yield name, node
        prefix = name + "."
    for child in ast.iter_child_nodes(node):
        if not isinstance(child, ast.expr):
            yield from definitions(child, prefix)


def describe(name, node, entry, lines):
    record = entry.get("record", {})
    start = node.decorator_list[0].lineno if node.decorator_list else node.lineno
    # A parenthesized decorator's expression can start several lines after its @.
    while node.decorator_list and start > 1 and not lines[start - 1].lstrip().startswith("@"):
        start -= 1
    item = dict(name=name, line=node.lineno, startLine=start, endLine=node.end_lineno)
    if entry:
        item["id"] = entry["id"]
    if isinstance(node, ast.ClassDef):
        bases = ", ".join(typename(base) for base in node.bases)
        item.update(kind="class", signature="class " + node.name + ("(" + bases + ")" if bases else ""))
    else:
        label = record.get("signature") or signature(node, "static")
        if isinstance(node, ast.AsyncFunctionDef):
            label = "async " + label
        item.update(kind=entry.get("kind", "function"), signature=label)
    return item


def read_target(index, file, tree):
    raw = (index.root / file).read_bytes()
    if sha256(raw).hexdigest() != index.fingerprints[file]:
        raise ValueError("project changed during the scan; re-run symbol")
    encoding, _ = detect_encoding(BytesIO(raw).readline)
    with TextIOWrapper(BytesIO(raw), encoding=encoding, newline="") as source:
        return tree or ast.parse(raw), source.readlines()


def matching_definitions(data, file, query, tree, lines):
    entries = {obj["line"]: obj for _, obj in catalog(data) if obj.get("file") == file and (
        obj["kind"] in ("class", "method", "function") or obj.get("record", {}).get("kind") == "property")}
    for name, node in definitions(tree):
        if query in (name, node.name):
            entry = entries.get(node.lineno, {})
            yield describe(name, node, entry, lines), entry.get("record", {})


def select(report, matches, line, page):
    choices = [entry for entry in matches if line is None or entry[0]["line"] == line]
    if not matches:
        report["gap"] = "未定位到定义。核对路径、大小写、所属类和实际定义位置。"
    elif len(choices) != 1:
        report.update(total=len(matches), candidates=[item for item, _ in matches[page]],
                      gap="核对限定名或用 --line 指定候选声明行并带上 --expect。同一行仍有歧义时回查源码。")
    else:
        report["selected"], evidence = choices[0]
        return evidence


def symbol_report(root, args, revision, fingerprints, index):
    file = args.path
    report = dict(revision=revision, file=file, start=args.start,
                  coverage="仅含静态线索，未命中仍需核对动态注册、别名和测试。")
    page = slice(args.start, args.start + args.limit)
    if index:
        return python_report(index, args, report, page)
    if not file.endswith((".ts", ".tsx", ".mts", ".cts")):
        return dict(report, gap="仅支持 Python、TS 和 TSX 定义。用语言工具查找引用，或在目标文件按名称检索。")
    parsed = script_matches(root, file, args.name, fingerprints[file], report)
    if not parsed:
        return report
    matches, raw, tree = parsed
    extent = select(report, matches, args.line, page)
    if extent is None:
        return report
    if args.body:
        return dict(report, body=raw[extent].decode("utf-8"))
    calls = list(call_candidates(tree, args.name.split(".")[-1]))
    return dict(report, total=len(calls), candidateCallLines=calls[page],
                gap="仅列同文件的同名调用，绑定未确认。用 TypeScript 查找引用核对跨文件调用和别名。")


def python_report(index, args, report, page):
    file = args.path
    # The graph consumes fresh trees while resolving references. Retain only the requested one.
    tree = index.trees.get(file)
    files = None
    if args.body:
        files = {}
        add_file(index.root, index.root / file, files)
    data = graph(index.root, files=files, index=index)
    report["warnings"] = len(data["warnings"])
    if index.rows[file].get("incomplete"):
        return dict(report, gap="Python 解析不完整。核对语法和解释器版本，在目标文件按名称检索。")
    tree, lines = read_target(index, file, tree)
    matches = list(matching_definitions(data, file, args.name, tree, lines))
    record = select(report, matches, args.line, page)
    if record is None:
        return report
    item = report["selected"]
    if args.body:
        return dict(report, body="".join(lines[item["startLine"] - 1:item["endLine"]]))
    if item["kind"] == "class":
        report["via"] = "__init__"
        record = next((m for m in record.get("methods", []) if m["name"] == "__init__"), {})
    sites = record.get("uses", [])
    if not sites:
        report["gap"] = "未解析到静态引用。按符号名和导入路径回查使用方。"
    return dict(report, total=len(sites), sites=sites[page])
