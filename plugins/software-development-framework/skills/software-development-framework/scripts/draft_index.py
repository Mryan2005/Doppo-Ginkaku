"""Portable, incremental Markdown catalogue for requirement folders."""
from contextlib import contextmanager
from dataclasses import dataclass, replace
from html import escape, unescape
import os
from pathlib import Path
import re
from urllib.parse import quote, unquote

from design_file import design_target, read_markdown, replace_markdown
from requirement_graph import PRELIMINARY_FIELDS
from review_io import digest


ROOT = "docs/requirements"
INDEX = f"{ROOT}/INDEX.md"
LABEL = {"wish": "需求分析", "design": "详细设计"}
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

    @property
    def path(self):
        return "/".join([ROOT, self.task, *([component(self.module)] if self.module else []),
                         component(self.key), self.stage + ".md"])

    def row(self):
        href = quote(self.path[len(ROOT) + 1:])
        rev = str(self.revision or "—") + (" 旧稿" if self.outdated else "")
        return (f"| {cell(self.key)} | {cell(self.module)} | [{LABEL[self.stage]}]({href}) | "
                f"{rev} | {cell(self.summary)} | {self.task} | <!-- {self.sha} -->\n")


def describe(key, raw):
    from design_markdown import HEADING, markdown_parts

    hints = []
    excerpts = 0
    for number, info, line in markdown_parts(raw.decode("utf-8-sig")):
        if info is not None:
            if info and info[0].lower() == "pseudocode":
                for i, source in enumerate(line.splitlines(), number + 1):
                    if test := re.match(r"^test\s+([\w.]+)", source):
                        hints.append(f"{i} {test[1][:85]}")
            continue
        if match := HEADING.match(line):
            if match[1] not in (f"{key} · 需求分析", f"{key} · 需求分析与初步设计", "需求与约束", "原话与来源"):
                hints.append(f"{number} {plain(match[1])[:85]}")
        elif line.lstrip().startswith(STAGE_LABELS):
            hints.append(f"{number} {plain(line.lstrip().replace('**', '', 2))[:85]}")
        elif line.lstrip().startswith(f"- {key} · ") or (line.startswith("> ") and excerpts < 3):
            hints.append(f"{number} {plain(line.lstrip('> -'))[:100]}")
            excerpts += 1
    return " · ".join(hints)


def render(entries):
    lines = [HEADER]
    for row in sorted(entries.values(), key=lambda e: (e.task, e.module, e.key, e.stage != "wish")):
        if row.stage == "design":
            wish = entries.get((row.task, row.key, "wish"))
            row = replace(row, outdated=not wish or row.revision != wish.revision)
        lines.append(row.row())
    body = "".join(lines)
    return (MARK.format(digest(body.encode())) + body).encode()


def rows(raw):
    first, _, body = raw.decode("utf-8-sig").replace("\r\n", "\n").partition("\n")
    if first + "\n" != MARK.format(digest(body.encode())) or not body.startswith(HEADER):
        raise ValueError(f"{INDEX} 有人工内容或已被修改，请先核对，未覆盖")
    return body[len(HEADER):].splitlines()


def parse_line(line):
    key, module, link, rev, summary, task, pin = line[2:].split(" | ")
    stage = "wish" if link.startswith("[需求分析]") else "design"
    row = Entry(task, unescape(key), unescape(module), stage, int(rev.split()[0].replace("—", "0")),
                unescape(summary), pin[5:-4], rev.endswith(" 旧稿"))
    if not re.fullmatch(r"[0-9a-f-]{36}|legacy-[0-9a-f]{16}", task) or row.row().rstrip("\n") != line:
        raise ValueError(f"{INDEX} 索引行无效")
    return row


def parse(raw):
    return {(e.task, e.key, e.stage): e for e in map(parse_line, rows(raw))} if raw is not None else {}


def match_entry(project, row, query, full_text):
    if full_text:
        raw = read_markdown(project, row.path)
        if raw is None or digest(raw) != row.sha:
            raise ValueError(f"{row.path} 已变，请核实后重建索引")
    if query == row.key.casefold() or query in row.module.casefold() or query == row.task:
        return 1, row.summary[:72]
    if re.fullmatch(r"r\d+", query):
        return
    for term in re.split(r" · (?=\d+ )", row.summary):
        line, _, title = term.partition(" ")
        if query in title.casefold() and line.isdecimal():
            return int(line), title[:72]
    if full_text:
        for number, text in enumerate(raw.decode().splitlines(), 1):
            if row.stage == "wish" and query not in text.casefold():
                text = plain(text)
            at = text.casefold().find(query)
            if at >= 0:
                return number, text[max(0, at - 20):at + 52]


def search(args):
    """Bound both reads and output. A normal query never opens any draft."""
    query = args.query.strip().casefold()
    if not query or args.offset < 0:
        raise ValueError("provide a search term and a nonnegative offset")
    raw = read_markdown(args.project, INDEX)
    if raw is None:
        return {"matches": [], "index": "missing"}
    term = cell(query)
    result = []
    skip = args.offset
    for line in rows(raw):
        if (args.task and args.task not in line) or (not args.text and term not in line.casefold()):
            continue
        row = parse_line(line)
        if ((args.stage and row.stage != args.stage) or (args.module and row.module != args.module)
                or (args.task and row.task != args.task)):
            continue
        if not (hit := match_entry(args.project, row, query, args.text)):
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


def discover(project, previous):
    """Explicit rebuild. Untracked files are searchable, never adopted as editable."""
    entries = {}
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
            if stage + ".md" not in files:
                continue
            path = "/".join((ROOT, *rel, stage + ".md"))
            task, key = rel[0], decode(rel[-1])
            module = decode(rel[1]) if len(rel) == 3 else ""
            raw = read_markdown(project, path)
            token = task, key, stage
            old = previous.get(token)
            sha = digest(raw)
            rev = old.revision if old and old.sha == sha and old.path == path else 0
            row = Entry(task, key, module, stage, rev, describe(key, raw), sha)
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


def plan(project, entries, task, revision, documents, modules, same_item):
    changes = {}
    paths = {}
    for key, stages in documents.items():
        owners = {e.module for s in LABEL if (e := entries.get((task, key, s)))}
        if key in modules:
            owners.add(modules[key])
        if len(owners) > 1:
            raise ValueError(f"{key} 已有模块，不能另建同号需求")
        module = next(iter(owners), "")
        for stage, raw in stages.items():
            token = task, key, stage
            old = entries.get(token)
            row = Entry(task, key, module, stage, revision, describe(key, raw), digest(raw))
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
    return changes, paths


def store(project, task=None, revision=None, documents=None, modules=None, export=None,
          same_item=None, before_write=None):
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
        changes[INDEX] = before, render(entries)
        if before_write:
            before_write(changes)
        updated = flush(project, changes)
    return {"index": INDEX, "documents": len(entries), "updated": updated}, paths
