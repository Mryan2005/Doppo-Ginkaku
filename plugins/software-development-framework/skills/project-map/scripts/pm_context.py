"""Bounded project evidence for the current stage. Never execute project code."""
from pathlib import Path

from pm_impact import impact
from pm_regression import git_changes, regression_context
from pm_task import TaskScope, candidate_impacts, requirement_signals, task_catalog, task_page
from pm_reading import catalog, read_project
from pm_search import normalize
from pm_workspace import overview, workspace


def add_context(actions):
    cli = actions.add_parser("context", help="source revision, project outline and focused change evidence")
    cli.add_argument("--stage", choices=("wish", "design", "dev", "verify"), required=True)
    focus = cli.add_mutually_exclusive_group()
    focus.add_argument("--query", default="", help="search term, path, or API")
    focus.add_argument("--id", help="exact map object ID, e.g. a method or API")
    focus.add_argument("--task", default="", help="short feature description for grouped retrieval")
    cli.add_argument("--term", action="append", default=[], help="project-specific search term, repeatable")
    cli.add_argument("--requirements", type=Path, help="local checklist to check for possible duplicate or opposing clauses")
    changes = cli.add_mutually_exclusive_group()
    changes.add_argument("--change", action="append", default=[], help="changed path for regression planning")
    changes.add_argument("--base", help="use changes since this Git commit, including untracked files")
    cli.add_argument("--test-limit", type=int, default=50, help="separate test file budget for regression plans")
    cli.add_argument("--brief", action="store_true", help="only show orientation and affected entry counts")
    symbol = actions.add_parser("symbol", help="locate a Python or TypeScript definition and known usage clues")
    symbol.add_argument("--path", required=True, help="project-relative source file")
    symbol.add_argument("--name", required=True, help="exact name or qualified name, e.g. Order.create")
    symbol.add_argument("--line", type=int, help="select a declaration line from this revision (requires --expect)")
    symbol.add_argument("--body", action="store_true", help="include the unique definition (requires --expect)")
    for command in (cli, symbol):
        command.add_argument("--index", action="store_true", help="reuse and update local per-project Python/SQL facts")
        command.add_argument("--no-save", action="store_true", help="scan without reading or updating local state")
        command.add_argument("--file", action="append", default=[], help="also pin a project file, e.g. configuration")
        command.add_argument("--expect", help="stop on a different pre-edit source revision")
        command.add_argument("--limit", type=int, default=4)
        command.add_argument("--start", type=int, default=0)


def target_details(data, key, limit):
    report = {}
    objects = {obj["id"]: (owner, obj) for owner, obj in catalog(data)}
    owner, obj = objects[key]
    records = {k: rec for k, (_, rec) in objects.items() if "record" in rec or rec["kind"] == "api"}
    if obj["kind"] == "api":
        handlers = [k for k, r in records.items() if key in r.get("record", {}).get("apiIds", [])]
        if len(handlers) == 1:
            key = handlers[0]
            owner, obj = objects[key]
            report["handlerId"] = key
    if key in records and obj["kind"] in ("method", "function", "attribute"):
        uses = obj["record"]["uses"]
        report["sites"] = uses[:limit]
        report["impact"] = impact(records, key, 0, limit)
    links = [edge for edge in data["edges"] if owner["id"] in (edge["source"], edge["target"])]
    links.sort(key=lambda e: e["kind"] in ("import", "requires"))
    report.update(owner=owner["id"], ownerLinkCount=len(links), ownerLinks=[
        {k: e[k] for k in ("source", "target", "file", "line", "kind") if k in e} for e in links[:limit]
    ])
    return report


def match_sources(data, args, scope, paths, report):
    term = normalize(args.query)
    if term:
        matches = [p for p in paths if term in normalize(p)]
        scope.files.update(matches)
        report.update(matchingFiles=matches[args.start:args.start+args.limit], matchingFileCount=len(matches))
    if data["warnings"]:
        report["scanWarnings"] = data["warnings"][:args.limit]
    if not paths:
        report["gap"] = "no recognized source files; check whether this is a new or unsupported project"
    elif term and not report["total"] and not report["matchingFileCount"]:
        report["gap"] = "no static match; check source, configuration and dynamic registration"
    return term


def add_impact(data, args, scope, term, report):
    # Keep upstream counts stable even when a unique query falls outside the requested page.
    key = args.id or (scope.keys[0] if term and scope.count == 1 else None)
    details = target_details(data, key, args.limit) if key and args.stage != "wish" else {}
    if term and scope.count > 1 and scope.needs_impact() and args.stage != "wish":
        candidate_impacts(scope, *task_catalog(data))
    if "impact" in details:
        scope.observe_impact(details["impact"])
    if args.id or report["items"]:
        report.update(details)


def add_plan(root, data, args, scope, term, index, report):
    if args.requirements:
        report["requirementSignals"] = requirement_signals(args.requirements, args.task, args.limit, scope=scope)
    if args.base is not None or args.change:
        if args.brief:
            raise ValueError("regression planning needs a full context pin; omit --brief")
        changed = git_changes(root, args.base) if args.base is not None else args.change
        report.update(regression_context(root, changed, args.test_limit, index=index,
                                         development=args.stage == "dev" and not (report.get("gap") or data["warnings"])))
    focused = bool(args.task or args.term or args.id or term)
    if focused or scope.requirements or "regression" in report:
        gap = "gap" in report or (not focused and "regression" not in report)
        report["tokenEstimate"] = scope.estimate(gap, report.get("regression"))


def brief_context(report, args, pin):
    keys = ("sourceFiles", "roots", "warnings", "total", "gap", "matchingFiles", "requirementSignals", "tokenEstimate")
    compact = {k: report[k] for k in keys if k in report}
    if args.stage == "dev":
        compact["stage"] = args.stage
    compact["revision"] = pin["revision"]
    compact["targets"] = [report["selected"]] if args.id else report["items"]
    if "impact" in report:
        compact["impact"] = {k: v for k, v in report["impact"].items() if k != "items"}
    return compact


def change_context(root, data, args, pin, paths, *, index=None):
    if args.expect is not None and args.expect != pin["revision"]:
        raise ValueError("project context changed; refresh source evidence before editing")
    if args.start < 0 or not 1 <= args.limit <= 50:
        raise ValueError("expected nonnegative start and limit in 1..50")
    if args.term and (args.query or args.id):
        raise ValueError("use --term on its own or with --task")
    scope = TaskScope()
    page = task_page(data, args, scope=scope) if args.task or args.term else read_project(
        data, args.query, args.id, args.start, args.limit, on_match=scope.match)
    report = dict(stage=args.stage, project_context=pin, **overview(paths, args.limit), **page)
    term = match_sources(data, args, scope, paths, report)
    add_impact(data, args, scope, term, report)
    add_plan(root, data, args, scope, term, index, report)
    if workspace(root, args.file)[0] != pin:
        raise ValueError("project changed during the scan; re-run context")
    if args.brief:
        return brief_context(report, args, pin)
    return report
