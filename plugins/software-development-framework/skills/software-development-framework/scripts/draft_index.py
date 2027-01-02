"""Portable, incremental Markdown catalogue for requirement folders."""
from contextlib import contextmanager
from dataclasses import dataclass, replace
from html import escape, unescape
import os
from pathlib import Path
import re
from urllib.parse import quote, unquote

from design_file import design_target, read_markdown, replace_markdown
from init_business import FLOW_FIELD
from init_product import PRODUCT_PATH
from requirement_graph import PRELIMINARY_FIELDS
from review_io import digest


ROOT = "docs/requirements"
INDEX = f"{ROOT}/INDEX.md"
PRODUCT_LINK = "\n[产品定义](product.md)\n"
LABEL = {"business": "业务建模", "wish": "需求分析", "design": "详细设计"}
BUSINESS_LABELS = tuple(f"**{name}**" for name in ("关联需求", "参与者", "触发", "业务对象", "流程", "规则与例外", "结果"))
STAGE_LABELS = tuple(f"**{name}**" for name in (*PRELIMINARY_FIELDS.values(), "初步设计", "建模", "详细设计"))
HEADER = """# 需求和设计索引

按任务和需求编号配对。修订不同请先核对原稿。目录由 Framework 维护，不能作为开发授权。

| 需求 | 模块 | 阶段 | 修订 | 摘要与小节（行号） | 任务 |
| --- | --- | --- | --- | --- | --- |
"""
MARK = "<!-- framework-drafts-v1 {} -->\n"


def component(value):
    """Keep ordinary IDs and Chinese module names readable, even with custom intake IDs."""
    if not value or len(value.encode()) > 180 or not value.isprintable():
        raise ValueError("invalid or oversized module / requirement ID")
    if re.fullmatch(r"[\w][\w. -]*", value) and not value.endswith((".", " ")):
        return value
    return "~" + quote(value, safe="")


def decode(value):
    return unquote(value[1:]) if value.startswith("~") else value


def paired_wishes(paths):
    """Only the requirements paired with saved sections belong to a handoff."""
    return {Path(name).with_name("wish.md").as_posix() for name in paths
            if name.startswith(ROOT + "/") and name.endswith("/design.md")}


def cell(value):
    return escape(value, quote=False).replace("|", "&#124;").replace("[", "&#91;")


def plain(value):
    """Search the text a Markdown reader sees, including quoted API names."""
    return re.sub(r"\\([\\`*_{}\[\]<>~#|])", r"\1", value)


@dataclass(frozen=True)
class Entry:
    task: str
    key: str
    module: str
    stage: str
    revision: int
    summary: str
    sha: str
    outdated: bool = False
    flows: tuple[tuple[str, int], ...] = ()

    @property
    def path(self):
        return "/".join([ROOT, self.task, *([component(self.module)] if self.module else []),
                         component(self.key), self.stage + ".md"])

    def row(self):
        href = quote(self.path[len(ROOT) + 1:])
        rev = str(self.revision or "—") + (" 旧稿" if self.outdated else "")
        refs = "".join(f" {key}@{line}" for key, line in self.flows)
        return (f"| {cell(self.key)} | {cell(self.module)} | [{LABEL[self.stage]}]({href}) | "
                f"{rev} | {cell(self.summary)} | {self.task} | <!-- {self.sha}{refs} -->\n")


def case_titles(info, block, number):
    if info and info[0].lower() == "pseudocode":
        for line, source in enumerate(block.splitlines(), number + 1):
            if test := re.match(r"^test\s+([\w.]+)", source):
                yield f"{line} {test[1][:85]}"


def describe(key, raw, stage):
    """Index process links from structural lines only. Never parse links from quoted excerpts."""
    from design_markdown import HEADING, markdown_parts

    hints, flows = [], []
    labels = BUSINESS_LABELS if stage == "business" else STAGE_LABELS
    excerpts = 0
    for number, info, line in markdown_parts(raw.decode("utf-8-sig")):
        if info is not None:
            hints.extend(case_titles(info, line, number))
            continue
        if match := HEADING.match(line):
            if match[1] not in (f"{key} · 需求分析", f"{key} · 需求分析与初步设计", "需求与约束", "原话与来源"):
                hints.append(f"{number} {plain(match[1])[:85]}")
        elif stage == "wish" and (ref := FLOW_FIELD.fullmatch(line.strip())):
            flows.extend((flow.strip(), number) for flow in ref[1].split("、"))
            hints.append(f"{number} 业务流程 {ref[1]}")
        elif line.lstrip().startswith(labels):
            hints.append(f"{number} {plain(line.lstrip().replace('**', '', 2))[:85]}")
        elif line.lstrip().startswith(f"- {key} · ") or (line.startswith("> ") and excerpts < 3):
            hints.append(f"{number} {plain(line.lstrip('> -'))[:100]}")
            excerpts += 1
    return " · ".join(hints), tuple(flows)


def render(entries, *, product=False):
    lines = [HEADER]
    for row in sorted(entries.values(), key=lambda e: (e.task, e.module, e.key, e.stage != "wish")):
        if row.stage == "design":
            wish = entries.get((row.task, row.key, "wish"))
            row = replace(row, outdated=not wish or row.revision != wish.revision)
        lines.append(row.row())
    if product:
        lines.append(PRODUCT_LINK)
    body = "".join(lines)
    return (MARK.format(digest(body.encode())) + body).encode()


def rows(raw):
    first, _, body = raw.decode("utf-8-sig").replace("\r\n", "\n").partition("\n")
    if first + "\n" != MARK.format(digest(body.encode())) or not body.startswith(HEADER):
        raise ValueError(f"{INDEX} 有人工内容或已被修改，请先核对，未覆盖")
    return body[len(HEADER):].removesuffix(PRODUCT_LINK).splitlines()


def parse_line(line):
    key, module, link, rev, summary, task, pin = line[2:].split(" | ")
    stage = next((key for key, label in LABEL.items() if link.startswith(f"[{label}]")), None)
    if not stage:
        raise ValueError(f"{INDEX} 未知的文稿阶段")
    sha, _, refs = pin[5:-4].partition(" ")
    flows = tuple((key, int(line)) for key, line in re.findall(r"(B[0-9]{3,})@([1-9][0-9]*)", refs))
    row = Entry(task, unescape(key), unescape(module), stage, int(rev.split()[0].replace("—", "0")),
                unescape(summary), sha, rev.endswith(" 旧稿"), flows)
    if not re.fullmatch(r"[0-9a-f-]{36}|legacy-[0-9a-f]{16}", task) or row.row().rstrip("\n") != line:
        raise ValueError(f"{INDEX} 索引行无效")
    return row


def parse(raw):
    return {(e.task, e.key, e.stage): e for e in map(parse_line, rows(raw))} if raw is not None else {}


def terms(row):
    for term in re.split(r" · (?=\d+ )", row.summary):
        line, _, title = term.partition(" ")
        if line.isdecimal():
            yield int(line), title


def linked_business(lines, term, task):
    """Look up a requirement in the catalogue without opening drafts or mixing task IDs."""
    linked = set()
    found = False
    for line in lines:
        if line[2:].partition(" | ")[0].casefold() != term or (task and task not in line):
            continue
        row = parse_line(line)
        if row.stage == "wish" and (not task or row.task == task):
            found = True
            linked.update((row.task, key) for key, _ in row.flows)
    # A known requirement with no current links must not match historical prose.
    return linked if found else None


def body_hit(raw, stage, query):
    for number, text in enumerate(raw.decode().splitlines(), 1):
        if stage == "wish" and query not in text.casefold():
            text = plain(text)
        at = text.casefold().find(query)
        if at >= 0:
            return number, text[max(0, at - 20):at + 52]


def match_entry(project, row, query, full_text, *, stage):
    if full_text:
        raw = read_markdown(project, row.path)
        if raw is None or digest(raw) != row.sha:
            raise ValueError(f"{row.path} 已变，请核实后重建索引")
    if query == row.key.casefold() or query == row.task:
        return 1, row.summary[:72]
    # Direct lookups keep room for both drafts. Cross-reference only on request.
    if re.fullmatch(r"[rb][0-9]+", query):
        if stage == "wish":
            return next(((n, "业务流程 " + key) for key, n in row.flows if key.casefold() == query), None)
        return
    if query in row.module.casefold():
        return 1, row.summary[:72]
    hit = next(((n, title[:72]) for n, title in terms(row) if query in title.casefold()), None)
    return hit or (full_text and body_hit(raw, row.stage, query))


def candidates(lines, query, args):
    """Filter before decoding rows. Resolve links within the same task and respect pagination."""
    term = cell(query)
    targets = linked_business(lines, term, args.task) if args.stage == "business" else None
    label = f"[{LABEL[args.stage]}](" if args.stage else ""
    for line in lines:
        if label not in line or (args.task and args.task not in line):
            continue
        if targets is None and not args.text and term not in line.casefold():
            continue
        row = parse_line(line)
        if ((args.stage and row.stage != args.stage) or (args.module and row.module != args.module)
                or (args.task and row.task != args.task)):
            continue
        if targets is None:
            yield row, query
        elif (row.task, row.key) in targets:
            yield row, row.key.casefold()


def search(args):
    """Bound both reads and output. A normal query never opens any draft."""
    query = args.query.strip().casefold()
    if not query or args.offset < 0:
        raise ValueError("provide a search term and a nonnegative offset")
    raw = read_markdown(args.project, INDEX)
    if raw is None:
        return {"matches": [], "index": "missing"}
    result = []
    skip = args.offset
    for row, needle in candidates(rows(raw), query, args):
        if not (hit := match_entry(args.project, row, needle, args.text, stage=args.stage)):
            continue
        if skip:
            skip -= 1
            continue
        if len(result) == args.limit:
            return {"matches": result, "next_offset": args.offset + args.limit}
        result.append(dict(id=row.key, file=row.path, revision=row.revision or None,
                           line=hit[0], match=hit[1]))
        if row.outdated:
            result[-1]["outdated"] = True
    return {"matches": result}


def draft_paths(project):
    root = project / ROOT
    if root.is_symlink() or root.resolve() != project.resolve() / ROOT:
        raise ValueError("requirements folder must not be a symlink")
    for folder, dirs, files in os.walk(root):
        rel = Path(folder).relative_to(root).parts
        if not rel:
            dirs[:] = [d for d in dirs if re.fullmatch(r"[0-9a-f-]{36}|legacy-[0-9a-f]{16}", d)]
        if len(rel) >= 3:
            dirs.clear()
        if len(rel) not in (2, 3):
            continue
        for stage in LABEL:
            if stage == "business" and (len(rel) != 2 or not re.fullmatch("B[0-9]{3,}", rel[-1])):
                continue
            if stage + ".md" not in files:
                continue
            path = "/".join((ROOT, *rel, stage + ".md"))
            yield rel, stage, path


def discover(project, previous):
    """Explicit rebuild. Untracked files are searchable, never adopted as editable."""
    entries = {}
    for rel, stage, path in draft_paths(project):
        task, key = rel[0], decode(rel[-1])
        module = decode(rel[1]) if len(rel) == 3 else ""
        raw = read_markdown(project, path)
        token = task, key, stage
        old = previous.get(token)
        sha = digest(raw)
        rev = old.revision if old and old.sha == sha and old.path == path else 0
        summary, flows = describe(key, raw, stage)
        row = Entry(task, key, module, stage, rev, summary, sha, flows=flows)
        if row.path != path or token in entries:
            raise ValueError(f"ambiguous requirement path: {path}")
        entries[token] = row
    return entries


@contextmanager
def index_lock(project):
    with design_target(project, INDEX, True) as (_, directory):
        if directory is not None:
            import fcntl
            fcntl.flock(directory, fcntl.LOCK_EX)
        yield


def flush(project, changes):
    """Preflight the batch, publish the catalogue last and undo our writes on failure."""
    done = []
    try:
        for path, (before, after) in changes.items():
            if before != after:
                replace_markdown(project, path, before, after)
                done.append(path)
    except (OSError, ValueError):
        for path in reversed(done):
            before, after = changes[path]
            replace_markdown(project, path, after, before)
        raise
    return len(done)


def module_for(entries, task, key, modules):
    owners = {e.module for s in LABEL if (e := entries.get((task, key, s)))}
    if key in modules:
        owners.add(modules[key])
    if len(owners) > 1:
        raise ValueError(f"{key} 已有模块，不能另建同号需求")
    return next(iter(owners), "")


def plan(project, entries, task, revision, documents, modules, same_item):
    changes = {}
    paths = {}
    for key, stages in documents.items():
        module = module_for(entries, task, key, modules)
        for stage, raw in stages.items():
            token = task, key, stage
            old = entries.get(token)
            summary, flows = describe(key, raw, stage)
            row = Entry(task, key, module, stage, revision, summary, digest(raw), flows=flows)
            path = row.path
            before = read_markdown(project, path)
            if old and (old.revision > revision or before is None or digest(before) != old.sha):
                raise ValueError(f"{path}: saved design differs from the indexed revision or is missing")
            if (old and old.revision and stage == "wish" and before != raw and same_item
                    and same_item(key, old.revision)):
                # An /init analysis can carry substantially more detail than its intake item.
                row, raw = replace(old, revision=revision), before
            if before is not None and raw != before and (not old or not old.revision or revision <= old.revision):
                raise ValueError(f"{path}: cannot overwrite manual work or change an issued revision")
            if path in changes:
                raise ValueError(f"duplicate draft path: {path}")
            changes[path] = before, raw
            entries[token] = row
            if stage == "design":
                paths[path] = row.sha
    check_flow_links(project, entries, task, documents)
    return changes, paths


def check_flow_links(project, entries, task, documents):
    """Validate each referenced process once, including documents staged for the same write."""
    checked = set()
    for key, stages in documents.items():
        if "wish" not in stages:
            continue
        if (task, key, "business") in entries:
            raise ValueError(f"{key} 已是业务流程编号，请另选需求编号")
        for flow, _ in entries[task, key, "wish"].flows:
            if flow in checked or "business" in documents.get(flow, {}):
                continue
            row = entries.get((task, flow, "business"))
            current = read_markdown(project, row.path) if row else None
            if not current or digest(current) != row.sha:
                raise ValueError(f"{key} 引用的业务流程 {flow} 不存在或已变，请核对业务稿与索引")
            checked.add(flow)


def store(project, task=None, revision=None, documents=None, modules=None, export=None,
          same_item=None, before_write=None, *, product=None):
    with index_lock(project):
        before = read_markdown(project, INDEX)
        entries = parse(before)
        if documents is None or before is None:
            entries = discover(project, entries)
        changes, paths = plan(project, entries, task, revision, documents or {}, modules or {}, same_item)
        if export:
            path, source = export
            if path.startswith(ROOT + "/"):
                raise ValueError("explicit export must be outside the managed requirements tree")
            original = read_markdown(project, path)
            if original is not None and original != source:
                raise ValueError(f"{path}: saved design differs from the reviewed bytes")
            changes[path] = original, source
            paths[path] = digest(source)
        if product is not None:
            # The create-only write is part of the same rollback batch as the reviewed drafts.
            changes[PRODUCT_PATH] = None, product
        path = project / PRODUCT_PATH
        linked = product is not None or (not path.is_symlink() and path.is_file())
        changes[INDEX] = before, render(entries, product=linked)
        if before_write:
            before_write(changes)
        updated = flush(project, changes)
    return {"index": INDEX, "documents": len(entries), "updated": updated}, paths
