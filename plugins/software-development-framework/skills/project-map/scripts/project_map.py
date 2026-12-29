#!/usr/bin/env python3
"""Static Python architecture maps. Run with -B from the installed skill."""
import argparse
from collections import Counter
from http.server import BaseHTTPRequestHandler, HTTPServer
import json
from pathlib import Path
from hashlib import sha256
import re
import secrets
import sys
from tempfile import NamedTemporaryFile
import webbrowser

try:
    from pm_graph import KINDS, graph, annotate, explain_inputs, inventory, canon
    from pm_packages import Version
    from pm_reading import catalog, read_project
    from pm_search import FIELDS, GROUPS
    from pm_mermaid import charts
    from pm_context import add_context, change_context
    from pm_workspace import manifest
    from pm_index import SourceIndex, map_directory
    from pm_quality import add_quality, quality_report
except ModuleNotFoundError as exc:
    if exc.name == "packaging":
        sys.exit("Install project-map/scripts/requirements-map.txt for the Python map scanner.")
    raise

ASSETS = Path(__file__).resolve().parents[1] / "assets"


def report_data(data):
    report = {k: v for k, v in data.items() if k != "architecture"}
    # Only supplement the viewer with definitions not already attached to a module or class.
    inner = {}
    for owner, obj in catalog(data):
        if obj["kind"] == "function" and "record" not in obj:
            inner.setdefault(owner["id"], []).append(obj)
    if inner:
        report["nodes"] = [dict(n, innerFunctions=inner[n["id"]]) if n["id"] in inner else n
                           for n in data["nodes"]]
    report["nodes"] = [dict(n, diagrams=charts(n["evidence"])) if n["kind"] == "flow" else n
                       for n in report["nodes"]]
    report["searchSpec"] = dict(groups=GROUPS, fields=FIELDS)
    for key in ("transferObjects", "transfers"):
        report[key] = data["architecture"].get(key, [])
    return report


def missing_purposes(entries):
    return [entry["id"] for entry in entries if not entry.get("purpose")]


def class_symbols(nodes):
    classes = [cls for n in nodes for cls in n.get("classes", [])]
    members = [m for cls in classes for m in cls["attributes"] + cls["methods"]]
    return classes, members


def coverage(data):
    nodes = data["nodes"]
    kinds = Counter(n["kind"] for n in nodes)
    missing = [n["id"] for n in nodes if n["kind"] != "flow" and not n.get("ai")]
    functions = [fn for n in nodes for fn in n.get("functions", [])]
    classes, members = class_symbols(nodes)
    return dict(objects=len(nodes), packages=sum(n["layers"] == [3] for n in nodes),
                functions=len(functions), missingFunctions=missing_purposes(functions),
                classes=len(classes), missingClasses=missing_purposes(classes),
                members=len(members), missingMembers=missing_purposes(members),
                flows=kinds["flow"],
                readingPaths=len(data.get("guide", {}).get("paths", [])),
                handles=kinds["handle"],
                tables=kinds["table"],
                edges=len(data["edges"]), missing=missing, warnings=data["warnings"],
                conflicts=[e for e in data["edges"] if e.get("state") == "conflict"])


def github_source(value):
    """Use only an explicit repository and fixed revision, never a project's remote URL."""
    match = re.fullmatch(r"([a-zA-Z0-9][a-zA-Z0-9-]{0,38}/[\w.-]{1,100})@([0-9a-fA-F]{40})", value, re.ASCII)
    if not match or match[1].split("/")[1] in (".", ".."):
        raise argparse.ArgumentTypeError("use OWNER/REPO@FULL_COMMIT_SHA for GitHub source links")
    return f"https://github.com/{match[1]}/blob/{match[2].lower()}"


VIEWS = ("3d", "2d")


def render(data, live=False, *, github=None, view="3d"):
    if view not in VIEWS:
        raise ValueError("unsupported initial map view")

    def asset(name):
        return (ASSETS / name).read_text(encoding="utf-8")

    if "android" in data:
        import pm_android
        pm_android.validate(data)
    report = report_data(data)
    if github:
        report["sourceBase"] = github
    payload = json.dumps({"data": report, "live": live}, ensure_ascii=True, separators=(",", ":"))
    # A script tag is terminated by the HTML parser before JSON parsing.
    payload = payload.replace("<", "\\u003c").replace(">", "\\u003e").replace("&", "\\u0026")
    page = asset("viewer.html").replace('data-map-view="3d"', f'data-map-view="{view}"', 1)
    styles = asset("style.css") + "\n" + asset("api.css")
    if "android" in data:
        styles += "\n" + asset("android.css")
        page = page.replace("/*UI*/", asset("android.js") + "\n/*UI*/")
    page = page.replace("/*STYLE*/", styles)
    for key in ("THREE", "INTERIORS", "HOUSE", "CITY", "MODEL", "PLAN", "API-VIEW", "API-REQUEST",
                "INSPECTOR", "LOCATIONS", "CLASSES",
                "FLOW", "READING", "IMPACT", "SEARCH", "TRANSFER-DETAILS", "TRANSFERS", "PROJECTS", "UI"):
        file = "three.min.js" if key == "THREE" else key.lower() + ".js"
        page = page.replace(f"/*{key}*/", asset(file))
    return page.replace("/*PROJECT_DATA*/", payload)


def allow_release(value):
    if not re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9._-]*==[a-zA-Z0-9.+!-]+", value):
        raise argparse.ArgumentTypeError("use an explicitly public package and exact version (name==version)")
    name, version = value.split("==")
    try:
        Version(version)
    except ValueError as exc:
        raise argparse.ArgumentTypeError("invalid package version") from exc
    return canon(name), version


class Snapshot:
    def __init__(self, root, allowed, notes, *, index=None, adapter=None):
        self.root, self.allowed, self.notes = root, allowed, notes
        self.adapter = adapter
        self.revision = 0
        self.cache = {}
        self.fingerprint = None
        self.fixed = json.load(sys.stdin) if notes == "-" else None
        self.refresh(index)

    def refresh(self, index=None):
        if not self.root.is_dir():
            raise ValueError("project directory is unavailable")
        files = inventory(self.root)
        note_text = Path(self.notes).read_text(encoding="utf-8") if self.notes and self.notes != "-" else ""
        if (files, note_text) == self.fingerprint:
            return
        data = graph(self.root, files=files, allowed=self.allowed, cache=self.cache, index=index)
        if self.adapter:
            data = self.adapter(data)
        self.annotations = json.loads(note_text) if note_text else self.fixed
        if self.notes:
            annotate(data, self.annotations)
        self.data = data
        self.fingerprint = (files, note_text)
        self.revision += 1


def make_server(snapshot, port=0, *, view="3d"):
    token = "/" + secrets.token_urlsafe(22) + "/"

    exports = {token + "export": view, **{token + "export/" + mode: mode for mode in VIEWS}}

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def do_GET(self):
            if self.headers.get("Host") != f"127.0.0.1:{self.server.server_port}":
                return self.send_error(403)
            if self.path not in (token, token + "graph") and self.path not in exports:
                return self.send_error(404)
            try:
                snapshot.refresh()
            except (ValueError, OSError):
                return self.send_error(503, "Cannot update project snapshot")
            tag = f'"{snapshot.revision}"'
            if self.path.endswith("graph"):
                if self.headers.get("If-None-Match") == tag:
                    self.send_response(304)
                    self.end_headers()
                    return
                body = json.dumps(report_data(snapshot.data), ensure_ascii=False).encode()
                mime = "application/json"
            else:
                body = render(snapshot.data, live=self.path == token, view=exports.get(self.path, view)).encode()
                mime = "text/html"
            self.send_response(200)
            self.send_header("Content-Type", mime + "; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("Referrer-Policy", "no-referrer")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("ETag", tag)
            if self.path in exports:
                self.send_header("Content-Disposition", 'attachment; filename="project-map.html"')
            self.end_headers()
            self.wfile.write(body)

    httpd = HTTPServer(("127.0.0.1", port), Handler)
    return httpd, f"http://127.0.0.1:{httpd.server_port}{token}"


def default_output(project, *, direct=False, roots=None):
    directory = map_directory(project)
    if roots and len(roots) > 1:
        key = sha256(json.dumps([str(root) for root in roots]).encode()).hexdigest()
        directory = directory.parent / ("multi-" + key)
    # A fast snapshot must not replace a map with hand-authored flows and explanations.
    return (directory / "direct" if direct else directory) / "project-map.html"


def export(snapshot, output, *, github=None, view="3d"):
    if output.suffix.lower() != ".html":
        raise ValueError("output must be an .html file")
    if output.is_symlink() or (output.exists() and not output.is_file()):
        raise ValueError("choose a regular HTML file, not a link or directory")
    if output.exists():
        with output.open("rb") as current:
            if b'name="generator" content="Framework Project Map"' not in current.read(512):
                raise ValueError("choose a different path to preserve the existing HTML file")
    page = render(snapshot.data, github=github, view=view)
    output.parent.mkdir(parents=True, exist_ok=True)
    with NamedTemporaryFile("w", encoding="utf-8", dir=output.parent, delete=False) as tmp:
        path = Path(tmp.name)
        try:
            tmp.write(page)
            tmp.close()
            path.replace(output)
        finally:
            path.unlink(missing_ok=True)


def add_read_commands(actions):
    review = actions.add_parser("analyze", help="read-only software review leads, no target execution or writes")
    review.add_argument("--path", action="append", default=[], help="restrict to a project file or directory, repeatable")
    review.add_argument("--start", type=int, default=0, help="offset for each category")
    review.add_argument("--limit", type=int, default=5, help="samples per category, 1..30")
    check = actions.add_parser("check", help="check explanation coverage and report conflicts")
    check.add_argument("--summary", action="store_true", help="only show counts, including missing explanations")
    read = actions.add_parser("read", help="page through entry points, search or read one object's evidence")
    choose = read.add_mutually_exclusive_group()
    choose.add_argument("--query", default="", help="search for a topic, path, symbol or handler")
    choose.add_argument("--id", help="look up a node, class, function or member ID")
    choose.add_argument("--impact", help="find upstream APIs and test candidates for a function, method or attribute ID")
    read.add_argument("--kind", choices=[*KINDS, *GROUPS, "class", "method", "attribute", "function"],
                      help="only list this type of entry, optionally with --query")
    read.add_argument("--start", type=int, default=0)
    read.add_argument("--limit", type=int, default=8)
    actions.add_parser("business", help="show project entry points and evidence for Codex")
    actions.add_parser("scan", help="return JSON without writing a report")
    explain = actions.add_parser("explain", help="emit compact evidence for Codex to explain")
    explain.add_argument("--start", type=int, default=0)
    explain.add_argument("--limit", type=int, default=20)


def add_output_commands(actions):
    text = actions.add_parser("text", help="describe architecture, module responsibilities and contracts in Markdown")
    text.add_argument("--graph", type=Path, help="curated graph JSON for this source revision")
    destination = text.add_mutually_exclusive_group()
    destination.add_argument("--output", type=Path, metavar="DIR", help="directory for the three Markdown files")
    destination.add_argument("--no-save", action="store_true", help="print Markdown to stdout without saving")
    save = actions.add_parser("html", aliases=["export"], help="create a self-contained offline map and print its path")
    save.add_argument("--output", type=Path, metavar="PATH.html", help="choose the HTML file instead of local Codex storage")
    save.add_argument("--github", type=github_source, metavar="OWNER/REPO@SHA",
                      help="link source locations to an explicitly verified GitHub commit (no lookup)")
    serve = actions.add_parser("serve")
    serve.add_argument("--port", type=int, default=0)
    for action in (save, serve):
        action.add_argument("--view", choices=VIEWS, type=str.lower, default="3d", help="initial view (default: 3d)")
        action.add_argument("--open", action="store_true")


def parse_args():
    cli = argparse.ArgumentParser(description=__doc__,
                                  epilog="Run without arguments to create an offline HTML map of the current directory.")
    cli.add_argument("--project", type=Path, action="append",
                     help="project root, repeat for a combined map (defaults to current directory for html and text)")
    cli.add_argument("--pypi", action="append", type=allow_release, default=[], metavar="NAME==VERSION",
                     help="allow metadata lookup only for this exact public release; repeatable")
    cli.add_argument("--notes", help="JSON descriptions from Codex, file or - for stdin")
    actions = cli.add_subparsers(dest="command", help="default: html")
    add_context(actions)
    add_quality(actions)
    add_read_commands(actions)
    add_output_commands(actions)
    cli.set_defaults(command="html", output=None, github=None, open=False, view="3d")
    args = cli.parse_args()
    if args.project is None:
        if args.command not in ("html", "text"):
            cli.error("--project is required for this command")
        args.project = [Path.cwd()]
    if args.command == "read" and (args.id is not None or args.impact is not None) and args.kind:
        cli.error("--kind filters a list, it cannot be used with --id or --impact")
    roots = [p.expanduser().resolve() for p in args.project]
    multi = len(roots) > 1
    if multi and args.command not in ("html", "export", "serve", "scan", "read", "check", "business", "explain"):
        cli.error(f"{args.command} requires a single --project")
    if multi and args.github:
        cli.error("a single --github revision cannot identify multiple projects")
    if args.command in ("analyze", "symbol") and (args.notes is not None or args.pypi):
        cli.error(f"{args.command} uses only local project evidence, without --notes or --pypi")
    return args, roots


def indexed_report(root, args):
    pin, fingerprints = manifest(root, args.file)
    if getattr(args, "expect", None) is not None and args.expect != pin["revision"]:
        raise ValueError("project context changed; refresh source evidence before editing")
    if args.command == "symbol":
        from pm_symbols import check_query, symbol_report
        check_query(args, fingerprints)
    index = None
    # A pinned definition needs neither a second whole-project graph nor the persisted cache.
    if args.command == "symbol" and args.body and args.path.endswith(".py"):
        index = SourceIndex(root, [args.path], fingerprints=fingerprints)
    elif args.command != "symbol" or args.path.endswith(".py"):
        index = SourceIndex(root, fingerprints, fingerprints=fingerprints, persist=args.index and not args.no_save,
                            measure=args.command == "quality")
    if args.command == "symbol":
        result = symbol_report(root, args, pin["revision"], fingerprints, index)
        if manifest(root, args.file)[0] != pin:
            raise ValueError("project changed during the scan; re-run symbol")
    else:
        snapshot = Snapshot(root, set(args.pypi), args.notes, index=index)
        if args.command == "quality":
            if manifest(root, args.file)[0] != pin:
                raise ValueError("project changed during the scan; re-run quality")
            result = quality_report(root, index.rows, args, pin, fingerprints)
        else:
            result = change_context(root, snapshot.data, args, pin, list(fingerprints), index=index)
    if index and index.path:
        index.save()
        result["index"] = index.stats
    return result


def explain_page(data, start, limit):
    if start < 0 or limit < 1:
        raise ValueError("expected a nonnegative start and a positive limit")
    rows = list(explain_inputs(data))
    return dict(total=len(rows), items=rows[start:start + limit])


def read_report(data, args):
    if args.command == "scan":
        return data
    if args.command == "check":
        report = coverage(data)
        if args.summary:
            return {key: len(value) if isinstance(value, list) else value for key, value in report.items()}
        return report
    if args.command == "read":
        return read_project(data, args.query, args.id, args.start, args.limit, args.kind, trace=args.impact)
    if args.command == "business":
        arch = data["architecture"]
        return dict(architecture=arch["stamp"], symbols=arch["symbols"], targets=[n["id"] for n in data["nodes"]])
    if args.command == "explain":
        return explain_page(data, args.start, args.limit)
    raise ValueError(f"unsupported command: {args.command}")


def serve_map(snapshot, args):
    if not 0 <= args.port <= 65535:
        raise ValueError("invalid port")
    server, url = make_server(snapshot, args.port, view=args.view)
    with server:
        print(url, flush=True)
        if args.open:
            webbrowser.open(url)
        server.serve_forever()


def save_map(snapshot, args, roots):
    if args.output:
        output = args.output.expanduser().absolute()
    else:
        output = default_output(roots[0], direct=args.command == "html" and not args.notes, roots=roots).absolute()
        if any(output.resolve().is_relative_to(path) for path in roots):
            raise ValueError("Codex storage is inside the project; choose an explicit --output PATH.html")
    export(snapshot, output, github=args.github, view=args.view)
    print(output)
    if args.open:
        webbrowser.open(output.as_uri())


def run(args, roots):
    root = roots[0]
    if args.command == "analyze":
        from pm_analysis import analyze
        return analyze(root, args.path, args.start, args.limit)
    if args.command in ("context", "quality", "symbol"):
        return indexed_report(root, args)
    if args.command == "text":
        from pm_text_export import curated, export_text
        snapshot = Snapshot(root, set(args.pypi), args.notes, adapter=curated(args.graph) if args.graph else None)
        print(export_text(snapshot, args.output, args.no_save))
        return None

    if len(roots) > 1:
        from pm_multi import MultiSnapshot
        snapshot = MultiSnapshot(roots, set(args.pypi), args.notes)
    else:
        snapshot = Snapshot(root, set(args.pypi), args.notes)
    if args.command == "serve":
        return serve_map(snapshot, args)
    if args.command in ("html", "export"):
        return save_map(snapshot, args, roots)
    return read_report(snapshot.data, args)


def main():
    try:
        args, roots = parse_args()
        result = run(args, roots)
        if result is not None:
            compact = args.command == "symbol" or (args.command == "context" and args.stage == "dev")
            print(json.dumps(result, ensure_ascii=False, separators=(",", ":") if compact else None))
    except KeyboardInterrupt:
        return 0
    except (OSError, ValueError) as exc:
        print(str(exc), file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.exit(main())
