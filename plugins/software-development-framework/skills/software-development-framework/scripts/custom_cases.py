#!/usr/bin/env python3
"""Manage project-local cases or test a verified JSON command. Never execute stored steps."""

import json
import sqlite3
import subprocess
import sys

from project_state import project_parser, read_state, replace_state, state_path
from review_io import nonempty, run_cli, unique_keys
from sample_render import render_samples


DOCUMENT = "custom-test-cases"
TIMEOUT_SECONDS = 30


def _valid_name(value):
    return nonempty(value) and value.isprintable() and value == value.strip()


def _validate(case):
    if not isinstance(case, dict) or not _valid_name(case.get("name")):
        raise ValueError("name must be a nonblank, single-line label without surrounding whitespace")
    # The label is local metadata. Use the same syntax and reachability checks as /test-cases.
    row = {key: value for key, value in case.items() if key != "name"}
    row.setdefault("id", "temporary")  # Only the syntax checker needs an ID before save.
    render_samples("cases", {"cases": [row]}, output_format="jsonl")
    return case


def _load(path):
    revision, cases = read_state(path, DOCUMENT)
    if revision == 0 and cases is None:
        return 0, {}
    if not isinstance(cases, dict) or not all(
        isinstance(case, dict) and key == case.get("id") and _valid_name(case.get("name"))
        for key, case in cases.items()
    ):
        raise ValueError("invalid custom test case collection")
    return revision, cases


def _canonical(value):
    # JSON comparison also distinguishes nested booleans, integers and floats.
    return json.dumps(value, ensure_ascii=False, sort_keys=True, allow_nan=False).encode("utf-8")


def _numbered(case, cases):
    taken = set(cases)
    for key, saved in cases.items():
        taken.add(saved["name"])
        if saved["name"] == case["name"] and _canonical(saved) == _canonical(dict(case, id=key)):
            return saved
    number = 1
    while f"T{number:03d}" in taken:
        number += 1
    return dict(case, id=f"T{number:03d}")


def _save(path, request, preview):
    revision, cases = _load(path)
    while True:
        # A concurrent save may have claimed the number or saved the same request.
        case = request if "id" in request else _numbered(request, cases)
        key = case["id"]
        if key in cases and _canonical(cases[key]) != _canonical(case):
            raise ValueError(f"case ID {key} already has different content; choose another ID")
        if preview:
            return "preview", case
        if key in cases:
            return "unchanged", case
        try:
            replace_state(path, DOCUMENT, revision, {**cases, key: case})
            return "saved", case
        except ValueError:
            # Only retry after a concurrent addition. Recheck the ID before merging.
            current, cases = _load(path)
            if current == revision:
                raise
            revision = current


def _lookup(cases, selector, *, by_id, by_name):
    matches = [key for key, case in cases.items()
               if (not by_name and key == selector) or (not by_id and case["name"] == selector)]
    if not matches:
        raise ValueError("no matching saved test case in this project")
    if len(matches) > 1:
        raise ValueError("ambiguous selector; use --id with one of: " + ", ".join(sorted(matches)))
    return _validate(cases[matches[0]])


def _run(project, case, runner):
    if case.get("given") or len(case["when"]) != 1 or "expected_output" not in case:
        raise ValueError("run needs one action, no setup and expected_output; verify each step with the host instead")
    result = {field: case.get(field) for field in ("id", "name", "input", "expected_output")}
    # Only the caller supplies argv. Keep pseudocode, metadata and expected results out of stdin.
    payload = (json.dumps(case["input"], ensure_ascii=False) + "\n").encode("utf-8")
    try:
        proc = subprocess.run(runner, cwd=project, input=payload, shell=False, timeout=TIMEOUT_SECONDS,
                              stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
    except subprocess.TimeoutExpired:
        return dict(result, status="blocked", diagnostic="runner timed out")
    except OSError:
        return dict(result, status="blocked", diagnostic="could not start runner")
    if proc.returncode:
        return dict(result, status="blocked", diagnostic="runner failed", exit_code=proc.returncode)
    try:
        actual = json.loads(proc.stdout.decode("utf-8"), object_pairs_hook=unique_keys)
        matched = _canonical(actual) == _canonical(case["expected_output"])
    except (ValueError, RecursionError):
        return dict(result, status="blocked", diagnostic="runner must emit exactly one valid JSON value")
    return dict(result, status="passed" if matched else "failed", actual_output=actual)


def _selector(cli, args):
    selector = args.selector
    if args.name is not None:
        if selector is not None or not _valid_name(args.name):
            cli.error("use --name with one exact name and no positional selector")
        selector = args.name
    if args.command in ("show", "run"):
        if (args.command == "show" or args.id) and not selector:
            cli.error("show and --id require a selector")
    elif selector is not None or args.id:
        cli.error("only show and run accept a selector, --name or --id")
    return selector


def _parse_args(argv):
    cli = project_parser(__doc__)
    cli.allow_abbrev = False
    cli.add_argument("command", choices=("prepare", "save", "list", "show", "run"))
    cli.add_argument("selector", nargs="?", help="exact ID or name for show or run")
    mode = cli.add_mutually_exclusive_group()
    mode.add_argument("--id", action="store_true", help="match the selector by ID only")
    mode.add_argument("--name", help="match a name only, e.g. --name=--smoke")
    cli.add_argument("--no-save", action="store_true", help="preview save without changing local state; disables run")
    cli.add_argument("--runner", action="store_true", help="follow with a verified project command and arguments")
    # Preserve every argument after --runner, including a project's own -- separator.
    runner = []
    if "--runner" in argv:
        start = argv.index("--runner") + 1
        if "--" not in argv[:start]:
            argv, runner = argv[:start], argv[start:]
    args = cli.parse_intermixed_args(argv)
    # Python 3.10 argparse strips even an attached "--" value, returning [] for --name=--.
    if args.name == []:
        args.name = "--"
    args.selector = _selector(cli, args)
    if args.command == "run":
        if args.no_save or "--no-save" in runner:
            raise ValueError("--no-save disables execution; use prepare to validate only")
        if not runner or not nonempty(runner[0]):
            raise ValueError("run needs a verified --runner command; otherwise verify each step with the host")
    elif args.runner:
        cli.error("only run accepts --runner")
    return args, runner


def _read_case(args):
    if args.selector is not None:
        _, cases = _load(state_path(args.project))
        return _lookup(cases, args.selector, by_id=args.id, by_name=args.name is not None)
    if not args.project.is_dir():
        raise ValueError("--project must name an existing project directory")
    raw = b"" if args.command == "run" and sys.stdin.isatty() else sys.stdin.buffer.read()
    if args.command == "run" and not raw.strip():
        raise ValueError("run needs a saved selector or one case on stdin")
    return _validate(json.loads(raw, object_pairs_hook=unique_keys))


def _command():
    args, runner = _parse_args(sys.argv[1:])
    if args.command == "list":
        _, cases = _load(state_path(args.project))
        labels = [{"id": key, "name": cases[key]["name"]} for key in sorted(cases)]
        return {"status": "listed", "cases": labels}

    case = _read_case(args)
    if args.command == "run":
        return _run(args.project, case, runner)
    if args.command == "save":
        status, case = _save(state_path(args.project), case, args.no_save)
    else:
        status = "prepared" if args.command == "prepare" else "found"
    return {"status": status, "case": case}


def main():
    try:
        result = _command()
        print(json.dumps(result, ensure_ascii=False, allow_nan=False))
    except (OSError, ValueError, sqlite3.Error, SyntaxError, RecursionError) as error:
        print(str(error), file=sys.stderr)
        return 1
    return {"failed": 1, "blocked": 2}.get(result["status"], 0)


if __name__ == "__main__":
    run_cli(main, stderr=True)
