#!/usr/bin/env python3
"""Run one development-only JUnit command for an explicit set of checks."""

import argparse
import json
import os
from pathlib import Path
import sys
from uuid import uuid4
from xml.etree.ElementTree import ParseError

from requirement_history import read_checkpoint, task_directory, validate_revision
from dev_handoff import add_handoff_options, check_handoff_options, load_handoff
from project_state import project_parser
from requirement_graph import closure, dependencies, validate_graph
from review_io import digest, fingerprint, local_path, nonempty, run_cli, unique_keys
from task_progress import evidence_changes, local_project, progress, save_rows
from verify_stability import file_snapshot, repository
from verify_dev_coverage import run_tests, validate_mapping


def check_authorization(args, project, current, scope):
    if args.standalone:
        return
    handoff, _, packet = load_handoff(args.handoff, args.handoff_sha256, args.developer, project=project)
    if (args.developer != args.session or handoff.get("task") != current["task"]
            or handoff.get("intake_revision") != current["revision"]):
        raise ValueError("self-test requires the bound task, revision and development session")
    if not scope <= {row["id"] for row in packet["requirements"]}:
        raise ValueError("self-test is outside the authorized delivery scope")


def read_config(path):
    path = local_path(path)
    snapshot = file_snapshot(path.parent, [path.name])[path.name]
    raw = path.read_bytes()
    if digest(raw) != snapshot["sha256"]:
        raise ValueError("self-test configuration changed while reading")
    value = json.loads(raw, object_pairs_hook=unique_keys)
    if not isinstance(value, dict) or not value:
        raise ValueError("expected a nonempty self-test configuration object")
    return value, snapshot


def selectors(mapping):
    if not isinstance(mapping, dict) or not mapping or not all(mapping.values()):
        raise ValueError("map each ID to a nonempty list of selectors")
    validate_mapping(mapping, mapping)
    return {key: sorted(names) for key, names in mapping.items()}


def environment_id(value):
    return digest(value.encode("utf-8"))


def inputs(args, project, directory):
    if args.mapping:
        mapping, source = read_config(args.mapping)
    else:
        mapping, source = {args.requirement[0]: args.selector}, None
    mapping = selectors(mapping)
    plan, plan_source = read_config(args.plan) if args.plan else ({}, None)
    plan = {key: {environment_id(env): names for env, names in selectors(groups).items()}
            for key, groups in plan.items()}
    scope = mapping.keys() | plan.keys()
    current = read_checkpoint(directory)
    validate_revision(args.revision, current, "development")
    check_authorization(args, project, current, scope)
    items = validate_graph(current["items"])
    needs = closure(scope, dependencies(items))
    blocked = sorted(key for key in needs if key not in items or items[key]["status"] != "confirmed")
    if blocked:
        raise ValueError("unknown or unresolved requirement: " + ", ".join(blocked))
    files = file_snapshot(project, args.snapshot)
    if not all(row["sha256"] for row in files.values()):
        raise ValueError("list every existing implementation, dependency, fixture and test file")
    invocation = fingerprint([args.session, args.environment, dict(os.environ), args.command,
                              mapping, source, plan, plan_source])
    basis = dict(revision=args.revision, intake=fingerprint(current), files=files,
                 repository=repository(project), handoff=args.handoff_sha256, invocation=invocation)
    return mapping, plan, basis, current


def _retained(args, key, prior, since, selectors):
    """Match old environments only on a real rerun using the old single-ID invocation."""
    retained = {}
    legacy = None
    for check in prior:
        basis = check["basis"]
        if basis["revision"] > args.revision:
            raise ValueError("a newer intake revision already has development checks")
        if basis["revision"] < since:
            continue
        env, name = check["environment_sha256"], check["selector"]
        if env is None and args.requirement and name in selectors:
            if legacy is None:
                legacy = fingerprint([args.session, args.environment, dict(os.environ), key, args.command])
            if basis.get("invocation") == legacy and basis.get("handoff") == args.handoff_sha256:
                continue  # Replaced by an incomplete marker before running the test.
        retained[env, name] = check
    return retained


def begin(args, previous, mapping, plan, environment, basis, directory, current):
    """Keep obligations until their own decisions, dependencies or project basis change."""
    scope = mapping.keys() | plan.keys()
    old = [c["basis"] for key in scope for c in previous.get(key, [])]
    changes, context = {}, None
    if any(row["revision"] < current["revision"] for row in old):
        _, changes, _, context = evidence_changes(directory, current, old)
    started = {}
    for key in scope:
        since = max(context or 0, changes.get(key, 0))
        checks = _retained(args, key, previous.get(key, []), since, mapping.get(key, []))
        for env, names in plan.get(key, {}).items():
            for name in names:
                checks.setdefault((env, name), dict(environment_sha256=env, selector=name, state="incomplete",
                                                    outcome="planned", basis=basis))
        for name in mapping.get(key, []):
            checks[environment, name] = dict(environment_sha256=environment, selector=name, state="incomplete",
                                             outcome="not_run", basis=basis)
        started[key] = list(checks.values())
    return started


def reusable(previous, mapping, environment, request):
    """Never stitch a batch together from different runs or partial reports."""
    runs = set()
    for key, names in mapping.items():
        checks = {c["selector"]: c for c in previous.get(key, []) if c["environment_sha256"] == environment}
        for name in names:
            row = checks.get(name)
            if not row or not row.get("complete") or row["state"] != "self_test_passed" or not row.get("reference"):
                return None
            basis = row["basis"]
            if any(basis.get(field) != value for field, value in request.items()):
                return None
            runs.add((basis["run"], row["reference"]))
    return runs.pop()[1] if len(runs) == 1 else None


def verdict(states):
    if "failed" in states:
        return "failed"
    return "self_test_passed" if states == {"self_test_passed"} else "incomplete"


def summarize(mapping, results, failed, receipt):
    """Only a valid zero-exit report can attribute issues to individual checks."""
    requested = {name for names in mapping.values() for name in names}
    outside = {name: status for name, status in results.items() if name not in requested and status != "passed"}
    if outside:
        receipt["unmapped"] = outside
    if (receipt.get("test_exit_code", 0) or "failed" in outside.values()
            or (failed and "failed" not in results.values())):
        states = dict.fromkeys(requested, "failed")
    else:
        outcomes = {"failed": "failed"}
        if not outside:
            outcomes["passed"] = "self_test_passed"
        states = {name: outcomes.get(results.get(name), "incomplete") for name in requested}
    rows = {key: dict(tests={name: results.get(name, "missing") for name in names},
                      state=verdict({states[name] for name in names}), reference=receipt.get("junit_sha256"))
            for key, names in mapping.items()}
    return rows, states, verdict(set(states.values()))


def finish(started, basis, rows, states, complete):
    finished = {}
    for key, checks in started.items():
        updated = []
        for check in checks:
            if check["basis"] is basis and check["outcome"] == "not_run":
                name = check["selector"]
                check = dict(check, outcome=rows[key]["tests"][name], state=states[name],
                             reference=rows[key]["reference"], complete=complete)
            updated.append(check)
        finished[key] = updated
    return finished


def check(args):
    project = local_project(args.project)
    directory = task_directory(project, args.task)
    mapping, plan, request, current = inputs(args, project, directory)
    previous = progress(directory)["self_tests"]
    environment = environment_id(args.environment)
    result = dict(task=directory.name, revision=args.revision, environment_sha256=environment, reused=False,
                  delivery_verified=False, scope_verified=False)
    if args.requirement:
        result["requirement"] = args.requirement[0]
    reference = reusable(previous, mapping, environment, request) if args.reuse else None
    if reference:
        rows = {key: dict(tests=dict.fromkeys(names, "passed"), state="self_test_passed", reference=reference)
                for key, names in mapping.items()}
        return dict(result, reused=True, state="self_test_passed", reference=reference, requirements=rows)

    # Invalidate all mapped checks together. A crash leaves the entire batch incomplete.
    basis = dict(request, run=uuid4().hex)
    started = begin(args, previous, mapping, plan, environment, basis, directory, current)
    save_rows(directory, "self_tests", started, expected={key: previous.get(key) for key in started})
    receipt = {}
    try:
        results, failed = run_tests(project, args.command, receipt, strict=True)
    except (ValueError, OSError, ParseError) as error:
        results, failed = {}, False
        receipt["diagnostic"] = str(error)
    if inputs(args, project, directory) != (mapping, plan, request, current):
        raise ValueError("project, task or self-test configuration changed during the development check")
    rows, states, state = summarize(mapping, results, failed, receipt)
    finished = finish(started, basis, rows, states, state == "self_test_passed")
    save_rows(directory, "self_tests", finished, expected=started)
    result.update({k: receipt[k] for k in ("test_exit_code", "diagnostic", "unmapped") if k in receipt})
    return dict(result, state=state, reference=receipt.get("junit_sha256"), requirements=rows)


def main():
    parser = project_parser(__doc__)
    for field in ("task", "session", "environment"):
        parser.add_argument("--" + field, required=True)
    target = parser.add_mutually_exclusive_group(required=True)
    target.add_argument("--requirement", action="append")
    target.add_argument("--mapping", type=Path, help="JSON map from requirement IDs to JUnit selector lists")
    parser.add_argument("--plan", type=Path, help="additional expected checks by requirement and environment")
    parser.add_argument("--revision", type=int, required=True)
    parser.add_argument("--selector", action="append")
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
    if (args.requirement and len(args.requirement) != 1) or bool(args.requirement) != bool(args.selector):
        parser.error("choose --mapping or a single --requirement with --selector")
    if args.command[:1] == ["--"]:
        args.command = args.command[1:]
    if not all(map(nonempty, [args.environment, args.session])):
        parser.error("supply a development session and environment")
    if not any("{junit}" in arg for arg in args.command[1:]):
        parser.error("provide a trusted command with {junit} after --")
    try:
        result = check(args)
    except (OSError, ValueError, KeyError, TypeError, AttributeError) as error:
        print(str(error), file=sys.stderr)
        return 1
    print(json.dumps(result, ensure_ascii=False))
    return 0 if result["state"] == "self_test_passed" else 1


if __name__ == "__main__":
    run_cli(main, stderr=True)
