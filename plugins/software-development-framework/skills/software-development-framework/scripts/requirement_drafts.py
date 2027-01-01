#!/usr/bin/env python3
"""Save and find the two Markdown drafts belonging to one requirement."""
from functools import lru_cache
import re

from design_file import read_markdown
from draft_index import INDEX, component, store
from project_state import project_parser
from review_io import digest, json_command, run_cli


STATUS = {"confirmed": "已确认", "pending": "待确认", "excluded": "排除", "deferred": "暂缓"}
KIND = {"outcome": "结果", "guard": "约束", "suggestion": "建议", "inference": "推断"}
FIELDS = {"target": "对象", "entry": "入口", "artifact": "产物", "baseline": "基线",
          "aspect": "方面", "keep": "保留", "depends_on": "依赖", "protects": "保护", "supersedes": "替代"}
ID = re.compile(r"(?<![\w.-])R[0-9]{3,}(?![\w.-])")
ROW = re.compile(r"^\s*[-*+]\s+(R[0-9]{3,})(?:\s|[：:·])")
PHASE = {"## 需求分析（/wish）": "wish", "## 需求分析": "wish", "## /wish": "wish",
         "## 建模与详细设计（/design）": "design", "## 详细设计": "design", "## /design": "design"}


def literal(value):
    """Quote user text as data, including multiline input resembling fences/headings."""
    if "\x00" in value:
        raise ValueError("expected plain Markdown text")
    return re.sub(r"([\\`*_{}\[\]<>~#|])", r"\\\1", value)


def wish(item):
    blocks = [f"# {literal(item['id'])} · 需求分析",
              STATUS[item["status"]] + " · " + KIND[item.get("kind", "outcome")]]
    for field, label in (("text", "需求与约束"), ("source", "原话与来源")):
        blocks.append("## " + label + "\n\n" + "\n".join("> " + literal(line) for line in item[field].splitlines()))
    context = {**item, **item.get("focus", {})}
    for key, label in FIELDS.items():
        if value := context.get(key):
            text = "、".join(value) if isinstance(value, list) else value
            blocks.append(f"**{label}** " + literal(text).replace("\n", "\n> "))
    return ("\n\n".join(blocks) + "\n").encode()


def headings(text):
    from design_markdown import HEADING, markdown_parts
    for line, info, value in markdown_parts(text):
        if info is None and (match := HEADING.match(value)):
            yield line - 1, len(value.lstrip().split(maxsplit=1)[0]), match[1]


def distribute(text, keys, boundaries):
    """Copy only whole source slices, sharing common text and explicit joint sections."""
    lines = text.splitlines(keepends=True)
    result = {k: [] for k in sorted(keys)}
    previous, owners = 0, keys
    for start, targets in [*boundaries, (len(lines), ())]:
        block = "".join(lines[previous:start])
        for key in owners:
            result[key].append(block)
        previous, owners = start, targets
    return {key: "".join(blocks).encode() for key, blocks in result.items()}


def design_parts_by_id(text, coverage, cases=None):
    from review_design_logic import contains_identifier
    keys = set(coverage)
    if len(keys) == 1:
        return {next(iter(keys)): text.encode()}
    stack, seen, boundaries = [], set(), []
    for number, depth, heading in headings(text):
        while stack and stack[-1][0] >= depth:
            stack.pop()
        owners = {key for key, section in coverage.items() if contains_identifier(heading, section)}
        seen.update(owners)
        if cases:
            owners.update(cases.get(number, ()))
        if not owners:
            owners = stack[-1][1] if stack else keys
        stack.append((depth, owners))
        boundaries.append((number, owners))
    if seen != keys:
        raise ValueError("设计小节与需求映射不完整，未拆分")
    return distribute(text, keys, boundaries)


def wish_parts_by_id(text, keys):
    from design_markdown import markdown_parts
    boundaries, seen, active = [], set(), False
    for line, info, value in markdown_parts(text):
        if info is not None:
            continue
        match = ROW.match(value)
        if match and match[1] in keys:
            seen.add(match[1])
            boundaries.append((line - 1, (match[1],)))
            active = True
        elif active and value.strip() and not value[0].isspace():
            boundaries.append((line - 1, keys))
            active = False
    if seen != keys:
        raise ValueError("需求条目不完整，请先核对原稿")
    return distribute(text, keys, boundaries)


def reviewed_designs(packet, analysis=None):
    from design_markdown import design_index, design_parts
    sections = {row["id"]: packet["coverage"][row["id"]]["section"]
                for row in packet["requirements"] if row["status"] == "confirmed"}
    text = packet["design"].removeprefix(analysis or "")
    if len(sections) == 1:
        return {next(iter(sections)): text.encode()}
    # A single test may be the reviewed acceptance evidence for several requirements.
    tests = {}
    for key in sections:
        for case in packet["coverage"][key]["tests"]:
            tests.setdefault(case, set()).add(key)
    cases = {}
    for _, parts in design_index(design_parts(text))[0]:
        cases[parts[0].start - 1] = {key for part in parts for name in part.cases or {} for key in tests.get(name, ())}
    return design_parts_by_id(text, sections, cases)


def unchanged(project, checkpoint):
    from requirement_history import read_checkpoint, task_directory
    from requirement_graph import items_by_id
    current = items_by_id(checkpoint["items"])

    @lru_cache(maxsize=2)
    def history(revision):
        directory = task_directory(project, checkpoint["task"])
        return items_by_id(read_checkpoint(directory, revision)["items"])

    return lambda key, rev: rev == checkpoint["revision"] or history(rev).get(key) == current[key]


def save_design(project, checkpoint, packet, name, analysis, groups, before_write):
    designs = reviewed_designs(packet, analysis)
    if analysis is not None:
        if not packet["design"].startswith(analysis):
            raise ValueError("analysis differs from the reviewed bytes")
        wishes = wish_parts_by_id(analysis, set(designs))
    else:
        wishes = {item["id"]: wish(item) for item in packet["requirements"]}
    documents = {key: {"wish": raw} for key, raw in wishes.items()}
    for key, text in designs.items():
        documents[key]["design"] = text
    export = (name, packet["design"].encode()) if isinstance(name, str) else None
    _, hashes = store(project, checkpoint["task"], checkpoint["revision"], documents,
                      module_map(groups, documents), export, unchanged(project, checkpoint), before_write)
    result = dict(design_file=name if export else next(iter(hashes)), design_revision=checkpoint["revision"])
    if len(hashes) > 1:
        result["design_files"] = hashes
    return result


def module_map(groups, keys):
    result = {}
    for group in groups:
        name, _, ids = group.partition("=")
        component(name)
        for key in ids.split(","):
            if key not in keys or key in result:
                raise ValueError(f"unknown or repeated module assignment: {key}")
            result[key] = name
    return result


def legacy_parts(raw):
    """Only explicitly selected, unambiguous, already numbered documents can be copied."""
    from design_markdown import markdown_parts
    text = raw.decode("utf-8")
    if "\0" in text or text.lstrip("\ufeff \r\n\t").startswith("%PDF-"):
        raise ValueError("expected plain Markdown")
    parts = [(i - 1, line) for i, info, line in markdown_parts(text) if info is None]
    phases = [(i, PHASE[line.strip()]) for i, line in parts if line.strip() in PHASE]
    if [phase for _, phase in phases] != ["wish", "design"]:
        raise ValueError("请先指定唯一的 /wish 和 /design 边界，未改动旧稿")
    first, end = phases[0][0], phases[1][0]
    ids = []
    for i, line in parts:
        if first < i < end:
            if line.strip() == "### 需求分析检查":
                break
            if match := ROW.match(line):
                ids.append(match[1])
            elif re.match(r"^(?:[-*+]|\d+[.)、])\s", line):
                raise ValueError(f"第 {i + 1} 行的需求编号不明确，未拆分")
    analysis = "".join(text.splitlines(keepends=True)[:end])
    design = text[len(analysis):]
    assigned = []
    for number, _, heading in headings(design):
        owners = ID.findall(heading)
        if not owners and re.match(r"D\d+(?![\w.-])", heading):
            raise ValueError(f"第 {end + number + 1} 行设计缺少所属需求，未拆分")
        assigned.extend(owners)
    if not ids or len(ids) != len(set(ids)) or set(assigned) != set(ids):
        raise ValueError("请先核对需求编号和设计小节，一一对应后再拆分")
    wishes = wish_parts_by_id(analysis, set(ids))
    designs = design_parts_by_id(design, {key: key for key in ids})
    return {key: {"wish": wishes[key], "design": designs[key]} for key in ids}


def prepare(args):
    if args.action == "split":
        raw = read_markdown(args.project, args.source)
        if not raw:
            raise ValueError("请指定已有的非空 Markdown 文稿")
        task = "legacy-" + digest(args.source.encode() + b"\0" + raw)[:16]
        documents = legacy_parts(raw)
        revision = 0
    else:
        from requirement_history import read_checkpoint, task_directory, validate_revision
        current = read_checkpoint(task_directory(args.project, args.task))
        validate_revision(args.revision, current, "wish")
        task, revision = current["task"], current["revision"]
        documents = {row["id"]: {"wish": wish(row)} for row in current["items"]}
        if not documents:
            raise ValueError("没有需求条目，未建空稿")
    modules = module_map(args.module, documents)
    if args.no_save:
        return dict(task=task, revision=revision, modules=modules,
                    preview={key: {stage: raw.decode() for stage, raw in pair.items()} for key, pair in documents.items()})
    same_item = unchanged(args.project, current) if args.action == "save-wish" else None
    result, _ = store(args.project, task, revision, documents, modules, same_item=same_item)
    return dict(result, task=task, revision=revision, requirements=len(documents))


@json_command(KeyError, TypeError, SyntaxError)
def main():
    cli = project_parser(__doc__)
    sub = cli.add_subparsers(dest="action", required=True)
    save = sub.add_parser("save-wish")
    save.add_argument("task")
    save.add_argument("revision", type=int)
    split = sub.add_parser("split", help="copy an explicitly selected combined draft without editing it")
    split.add_argument("source")
    for command in (split, save):
        command.add_argument("--module", action="append", default=[], metavar="NAME=R001,R002")
        command.add_argument("--no-save", action="store_true")
    sub.add_parser("reindex")
    query = sub.add_parser("search", help=f"read only {INDEX} unless --text is requested")
    query.add_argument("query")
    query.add_argument("--stage", choices=("wish", "design"))
    query.add_argument("--task")
    query.add_argument("--module")
    query.add_argument("--limit", type=int, choices=range(1, 21), default=3, metavar="1..20")
    query.add_argument("--offset", type=int, default=0)
    query.add_argument("--text", action="store_true")
    args = cli.parse_args()
    if args.action == "search":
        from draft_index import search
        return search(args)
    if args.action == "reindex":
        return store(args.project)[0]
    return prepare(args)


if __name__ == "__main__":
    run_cli(main, stderr=True)
