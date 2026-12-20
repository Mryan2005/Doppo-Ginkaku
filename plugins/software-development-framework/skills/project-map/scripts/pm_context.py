"""Bounded project evidence for the current stage. Never execute project code."""
from pm_impact import impact
from pm_reading import catalog, read_project
from pm_search import normalize
from pm_workspace import overview, workspace


def add_context(actions):
    cli = actions.add_parser("context", help="source revision, project outline and focused change evidence")
    cli.add_argument("--stage", choices=("wish", "design", "dev", "verify"), required=True)
    focus = cli.add_mutually_exclusive_group()
    focus.add_argument("--query", default="", help="search term, path, or API")
    focus.add_argument("--id", help="exact map object ID, e.g. a method or API")
    cli.add_argument("--file", action="append", default=[], help="also pin a project file, e.g. runtime configuration")
    cli.add_argument("--expect", help="stop on a different pre-edit source revision")
    cli.add_argument("--brief", action="store_true", help="only show orientation and affected entry counts")
    cli.add_argument("--limit", type=int, default=4)
    cli.add_argument("--start", type=int, default=0)


def change_context(root, data, args, pin, paths):
    if args.expect is not None and args.expect != pin["revision"]:
        raise ValueError("project context changed; refresh source evidence before editing")
    page = read_project(data, args.query, args.id, args.start, args.limit)
    report = dict(stage=args.stage, project_context=pin, **overview(paths, args.limit), **page)
    term = normalize(args.query)
    if term:
        matches = [p for p in paths if term in normalize(p)]
        report.update(matchingFiles=matches[args.start:args.start+args.limit], matchingFileCount=len(matches))
    if data["warnings"]:
        report["scanWarnings"] = data["warnings"][:args.limit]
    if not paths:
        report["gap"] = "no recognized source files; check whether this is a new or unsupported project"
    elif term and not page["total"] and not report["matchingFileCount"]:
        report["gap"] = "no static match; check source, configuration and dynamic registration"
    # A broad search must not silently select one of several similarly named definitions.
    if args.stage != "wish" and (args.id or (term and page["total"] == 1 and page["items"])):
        key = args.id or page["items"][0]["id"]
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
            report["sites"] = uses[:args.limit]
            report["impact"] = impact(records, key, 0, args.limit)
        links = [edge for edge in data["edges"] if owner["id"] in (edge["source"], edge["target"])]
        links.sort(key=lambda e: e["kind"] in ("import", "requires"))
        report.update(owner=owner["id"], ownerLinkCount=len(links), ownerLinks=[
            {k: e[k] for k in ("source", "target", "file", "line", "kind") if k in e} for e in links[:args.limit]
        ])
    if workspace(root, args.file)[0] != pin:
        raise ValueError("project changed during the scan; re-run context")
    if args.brief:
        compact = {k: report[k] for k in ("sourceFiles", "roots", "warnings", "total", "gap", "matchingFiles") if k in report}
        compact["revision"] = pin["revision"]
        compact["targets"] = [report["selected"]] if args.id else report["items"]
        if "impact" in report:
            compact["impact"] = {k: v for k, v in report["impact"].items() if k != "items"}
        return compact
    return report
