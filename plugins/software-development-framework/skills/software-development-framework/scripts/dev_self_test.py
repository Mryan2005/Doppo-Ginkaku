#!/usr/bin/env python3
"""Run a development-only JUnit check. Only --reuse permits coalescing optional checks."""

import argparse
import os
from uuid import uuid4
from xml.etree.ElementTree import ParseError

from requirement_history import read_checkpoint, task_directory, validate_revision
from dev_handoff import add_handoff_options, check_handoff_options, load_handoff
from project_state import project_parser
from requirement_graph import closure, dependencies, validate_graph
from review_io import fingerprint, json_command, nonempty, run_cli
from task_progress import local_project, progress, save_rows
from verify_stability import file_snapshot, repository
from verify_dev_coverage import run_tests


def check_authorization(args, project, current):
    if args.standalone:
        return
    handoff, _, packet = load_handoff(args.handoff, args.handoff_sha256, args.developer, project=project)
    if (args.developer != args.session or handoff.get("task") != current["task"]
            or handoff.get("intake_revision") != current["revision"]):
        raise ValueError("self-test requires the bound task, revision and development session")
    if args.requirement not in {row["id"] for row in packet["requirements"]}:
        raise ValueError("self-test is outside the authorized delivery scope")


def inputs(args, project, directory):
    current = read_checkpoint(directory)
    validate_revision(args.revision, current, "development")
    check_authorization(args, project, current)
    items = validate_graph(current["items"])
    needs = closure([args.requirement], dependencies(items))
    blocked = sorted(key for key in needs if key not in items or items[key]["status"] != "confirmed")
    if blocked:
        raise ValueError("unknown or unresolved requirement: " + ", ".join(blocked))
    files = file_snapshot(project, args.snapshot)
    if not all(row["sha256"] for row in files.values()):
        raise ValueError("list every existing implementation, dependency, fixture and test file")
    return dict(revision=args.revision, intake=fingerprint(current), files=files, repository=repository(project),
                selectors=sorted(args.selector), handoff=args.handoff_sha256,
                invocation=fingerprint([args.session, args.environment, dict(os.environ), args.requirement, args.command]))


def check(args):
    project = local_project(args.project)
    directory = task_directory(project, args.task)
    key = args.requirement
    request = inputs(args, project, directory)
    previous = progress(directory)["self_tests"].get(key)
    result = dict(task=directory.name, revision=args.revision, requirement=key, reused=False,
                  delivery_verified=False, scope_verified=False)
    if (args.reuse and previous and previous.get("state") == "self_test_passed" and previous.get("reference")
            and all(previous.get(field) == value for field, value in request.items())):
        return dict(result, reused=True, state=previous["state"], reference=previous["reference"])

    # Invalidate the previous result before running. A crash must also prevent cache hits.
    started = dict(request, state="incomplete", run=uuid4().hex)
    save_rows(directory, "self_tests", {key: started}, expected={key: previous})
    row = started.copy()
    receipt = {}
    try:
        results, failed = run_tests(project, args.command, receipt, strict=True)
        if inputs(args, project, directory) != request:
            raise ValueError("project or task changed while running the development check")
        if failed or receipt.get("test_exit_code") != 0:
            row["state"] = "failed"
            raise ValueError("development check failed")
        if set(results.values()) != {"passed"} or not set(args.selector) <= results.keys():
            raise ValueError("missing, skipped, ambiguous or unverified development check")
        row.update(state="self_test_passed", reference=receipt["junit_sha256"])
    finally:
        save_rows(directory, "self_tests", {key: row}, expected={key: started})
    return dict(result, state=row["state"], reference=row["reference"])


@json_command(ParseError, KeyError, TypeError, AttributeError)
def main():
    parser = project_parser(__doc__)
    for field in ("task", "session", "environment"):
        parser.add_argument("--" + field, required=True)
    parser.add_argument("--requirement", action="append", required=True)
    parser.add_argument("--revision", type=int, required=True)
    parser.add_argument("--selector", action="append", required=True)
    parser.add_argument("--snapshot", action="append", required=True)
    add_handoff_options(parser)
    parser.add_argument("--standalone", action="store_true", help="explicitly authorized task without a handoff")
    policy = parser.add_mutually_exclusive_group()
    policy.add_argument("--reuse", action="store_true", help="only for equivalent optional checks")
    policy.add_argument("--force", action="store_true", help="always rerun (default)")
    parser.add_argument("command", nargs=argparse.REMAINDER)
    args = parser.parse_args()
    check_handoff_options(parser, args)
    if args.standalone == bool(args.handoff):
        parser.error("choose a sealed --handoff or explicitly authorized --standalone, never both")
    if len(args.requirement) != 1:
        parser.error("check one requirement at a time")
    args.requirement = args.requirement[0]
    if args.command[:1] == ["--"]:
        args.command = args.command[1:]
    if not all(map(nonempty, [args.environment, args.session, *args.selector])):
        parser.error("supply a development session, environment and JUnit selectors")
    if not any("{junit}" in arg for arg in args.command[1:]):
        parser.error("provide a trusted command with {junit} after --")
    return check(args)


if __name__ == "__main__":
    run_cli(main, stderr=True)
