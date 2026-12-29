"""Prepare the four read-only Kanban columns shown directly in a Codex reply."""

from collections import Counter
import json
import os
from pathlib import Path
import re
import sys
from uuid import uuid4

from requirement_graph import dependencies, items_by_id
from requirement_history import read_checkpoint, task_directory
from review_io import local_path
from task_progress import current_history, local_project, status, task_directories
from verify_stability import repository


ASSETS = Path(__file__).resolve().parents[2] / "status" / "assets"
OPEN = ("todo", "blocked", "recheck", "review")
INLINE_LIMIT = 1_000_000
CHECKLISTS = ("TODO.md", "TASKS.md", "ROADMAP.md", "todo.md", "tasks.md", "roadmap.md")
SECTIONS = {
    "待办": "todo", "阻塞": "blocked", "有阻塞": "blocked", "受阻": "blocked", "blocked": "blocked",
    "待复查": "recheck", "待验收": "review", "示例": "ignore", "示例清单": "ignore", "example": "ignore",
    "examples": "ignore", "模板": "ignore", "延期": "outside", "已延期": "outside", "备选": "outside",
    "排除": "outside", "已排除": "outside", "deferred": "outside", "excluded": "outside",
}


def _checking(check, prior, revision):
    if check["state"] == "failed":
        return "blocked", "failed"
    if current_history(check, prior, revision):
        return ("review", "partial") if prior["partial"] else ("recorded", "history")
    if check["state"] in ("stale", "incomplete"):
        return "recheck", check["state"]
    if check["state"] == "self_test_passed" and check["revision"] == revision:
        return "review", "tested"
    if prior and prior["state"] == "stale":
        return "recheck", "stale"
    if prior or check["state"] == "self_test_passed":
        return "recheck", "earlier"
    return "todo", "unknown"


def _placement(item, missing, advisory, check, prior, revision):
    if item["id"] in advisory:
        return "outside", "advisory"
    if item["status"] in ("deferred", "excluded"):
        return "outside", item["status"]
    if item["status"] == "pending":
        return "todo", "pending"
    if missing:
        return "blocked", "dependency"
    return _checking(check, prior, revision)


def _intake(report):
    """Derive display buckets from the same validated evidence as plain status."""
    graph = dependencies(items_by_id(report["items"]))
    advisory = set(report.get("advisory", ()))
    cards = []
    for item in report["items"]:
        key = item["id"]
        check, prior = report["evidence"][key], report["independent"].get(key)
        blocked = report["blocked"].get(key, [])
        lane, reason = _placement(item, blocked, advisory, check, prior, report["revision"])
        fields = ("id", "text", "source", "kind")
        card = {k: item[k] for k in fields if k in item}
        if "focus" in item:
            card["focus"] = {"target": item["focus"]["target"]}
        cards.append(dict(card, lane=lane, reason=reason, blocked=blocked, depends_on=sorted(graph[key]),
                          checks=check["checks"], prior=prior))
    return dict(task=report["task"], revision=report["revision"], cards=cards)


def _without_comments(line, hidden):
    visible = []
    while line:
        part, delimiter, line = line.partition("-->" if hidden else "<!--")
        if not hidden:
            visible.append(part)
        if delimiter:
            hidden = not hidden
    return "".join(visible), hidden


def _prose(markdown):
    fence = None
    comment = False
    for number, line in enumerate(markdown.splitlines(), 1):
        if fence:
            if fence.fullmatch(line.strip()):
                fence = None
            continue
        if not comment and (match := re.match(r"^\s*(`{3,}|~{3,})", line)):
            token = match[1]
            fence = re.compile(token[0] + "{%d,}" % len(token))
            continue
        line, comment = _without_comments(line, comment)
        yield number, line


def _lines(markdown):
    """Use explicit section labels only. Subheadings inherit their parent's lane."""
    sections = [(0, "", "todo")]
    for number, line in _prose(markdown):
        if heading := re.match(r"^ {0,3}(#{1,6})\s+(.+)", line):
            level, name = len(heading[1]), heading[2].strip().rstrip("#").strip()
            while sections[-1][0] >= level:
                sections.pop()
            parent = sections[-1][2]
            lane = SECTIONS.get(name.casefold(), parent) if parent in OPEN else parent
            sections.append((level, name, lane))
        elif match := re.match(r"^\s*(?:[-*+]|\d+[.)])\s+\[([ xX])\]\s+(\S.*)", line):
            _, section, lane = sections[-1]
            if lane != "ignore":
                yield number, section, match[2].strip(), "recorded" if match[1] != " " else lane


def _checklist(project, name):
    if name == "-":
        title, markdown = "本轮核对", sys.stdin.buffer.read().decode("utf-8-sig")
    else:
        path = local_path(project / name)
        if not path.is_relative_to(project) or path.suffix.lower() != ".md" or not path.is_file():
            raise ValueError("choose a Markdown checklist inside the project")
        title, markdown = path.relative_to(project).as_posix(), path.read_text(encoding="utf-8-sig")
    cards = []
    for line, section, text, lane in _lines(markdown):
        cards.append(dict(id=f"L{line}", text=text, source=f"{title}:{line}", section=section,
                          lane=lane, reason="checked" if lane == "recorded" else "open"))
    return dict(checklist=title, cards=cards)


def _intakes(project, task, repo):
    directories = [task_directory(project, task)] if task is not None else task_directories(project)
    for directory in directories:
        report = status(project, directory, read_checkpoint(directory), include_blockers=True)
        if report["repository"] != repo:
            raise ValueError("project changed while preparing the board")
        if report["items"] or task is not None:
            yield _intake(report)


def _groups(project, task, files, repo):
    if not files:
        active = list(_intakes(project, task, repo))
        if active:
            yield from active
            return
        files = [str(base / name) for base in (project, project / "docs") for name in CHECKLISTS
                 if (base / name).is_file()]
    seen = set()
    for name in files:
        key = local_path(project / name) if name != "-" else name
        if key not in seen:
            seen.add(key)
            group = _checklist(project, name)
            if group["cards"]:
                yield group


def _asset(name):
    return (ASSETS / name).read_text(encoding="utf-8")


def _visible(group, lane):
    cards = [c for c in group["cards"] if c["lane"] in OPEN and (not lane or c["lane"] == lane)]
    links = {key for c in cards for field in ("blocked", "depends_on") for key in c.get(field, [])}
    links.difference_update(c["id"] for c in cards)
    references = {c["id"]: dict(text=c["text"], reason=c["reason"]) for c in group["cards"] if c["id"] in links}
    return dict(group, cards=cards, references=references)


def _render(data):
    instance = uuid4().hex[:12]
    # Insert untrusted strings last. No user text is interpreted as HTML, CSS or JS.
    payload = json.dumps(data, ensure_ascii=False, separators=(",", ":")).replace("<", r"\u003c")
    return (_asset("board.html").replace("/*BOARD_CSS*/", _asset("board.css"))
            .replace("/*BOARD_JS*/", _asset("board.js")).replace("__INSTANCE__", instance)
            .replace("<!--DATA-->", payload))


def _save(path, content):
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    fd = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
    try:
        with os.fdopen(fd, "wb") as output:
            output.write(content)
    except OSError:
        path.unlink(missing_ok=True)
        raise
    return str(path)


def _summary(project, groups, lane):
    counts = Counter(card["lane"] for group in groups for card in group["cards"])
    shown = {key: counts[key] for key in ([lane] if lane else OPEN)}
    return dict(project=project.name, state="snapshot" if counts else "unknown", counts=shown,
                follow_up=sum(counts[k] for k in OPEN) if counts else None,
                shown=sum(shown.values()) if counts else None, recorded=counts["recorded"], outside=counts["outside"],
                delivery_verified=False, scope_verified=False)


def board(args):
    project = local_project(args.project)
    repo = repository(project)
    groups = list(_groups(project, args.task, args.checklist, repo))
    summary = _summary(project, groups, args.lane)
    visible = [_visible(group, args.lane) for group in groups]
    data = dict(state=summary["state"], groups=[g for g in visible if g["cards"]], lane=args.lane)
    if not args.inline_dir:
        return dict(summary, **data, repository=repo)
    directory = local_path(args.inline_dir.expanduser())
    if directory.is_relative_to(project):
        raise ValueError("use the conversation's visualization directory outside the project")
    page = _render(data).encode()
    if len(page) >= INLINE_LIMIT:
        raise ValueError("board exceeds inline limit; select one task or a smaller checklist")
    path = _save(directory / f"progress-kanban-{uuid4().hex[:8]}.html", page)
    return dict(summary, inline={"path": path, "mode": "wide"})
