#!/usr/bin/env python3
"""Run the project's acceptance tests and check each in-scope requirement."""

import argparse
from contextlib import nullcontext
from dataclasses import dataclass
import json
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from xml.etree.ElementTree import ParseError

from design_file import saved_hashes
from design_intake import (STATUSES, items_by_id, read_checkpoint, task_directory,
                           validate_checkpoint, validate_intake_binding, validate_revision)
from delivery_scope import scope_summary, selected_items
from dev_handoff import add_handoff_options, check_handoff_options, handoff_task, load_handoff
from requirement_graph import LINKS, active_coverage, advisory_ids, decision_fields, require_ready, requirement_counts, validate_graph
from project_context import check_project_context, read_context
from brief_output import page as log_page
from counterexamples import check_receipt_pairs, design_pairs, distinct_observations
from dev_junit import read_results
from dev_scope import add_edit_scope, approved_edit_scope, current_edit_scope
from dev_snapshot import approved_test_snapshot, check_approved_tests, check_snapshot, snapshot_paths
from review_io import digest, nonempty, run_cli, unique_keys


def requirement_scope(intake, requested, mapping, approved=None):
    if intake is not None:
        items = intake["items"]
    elif isinstance(approved, dict) and "requirements" in approved:
        items = list(items_by_id(approved["requirements"]).values())
    else:
        # A standalone check or a legacy coverage-only design has no status list.
        return dict.fromkeys(sorted(requested), "confirmed")
    known = {}
    for item in items:
        status = item.get("status")
        if not nonempty(status) or status not in STATUSES:
            raise ValueError(f"{item['id']}: invalid requirement status")
        known[item["id"]] = status
    unknown = (requested | mapping.keys()) - known.keys()
    if unknown:
        raise ValueError("unknown requirement IDs: " + ", ".join(sorted(unknown)))
    require_ready(items, requested or None)
    return {identifier: status for identifier, status in known.items()
            if not requested or identifier in requested}


def receipt_design(receipt, design):
    if not design:
        raise ValueError("provide --design to check the original design")
    raw = design.read_bytes()
    if digest(raw) != receipt.get("design_sha256"):
        raise ValueError("design differs from the acceptance receipt")
    approved = json.loads(raw.decode("utf-8-sig"), object_pairs_hook=unique_keys)
    if not isinstance(approved, dict):
        raise ValueError("expected an approved design packet")
    check_receipt_pairs(approved, receipt)
    return approved


def _decision(item):
    return (decision_fields(item), item.get("kind", "outcome"),
            tuple(frozenset(item.get(field, ())) for field in LINKS))


def check_delivery_design(receipt, design, items, intake):
    """A narrow public run may omit work. A complete verification may not."""
    approved = receipt_design(receipt, design)
    validate_intake_binding(approved, intake)
    original = items_by_id(items)
    if "requirements" in approved:
        reviewed = items_by_id(approved["requirements"])
        legacy = all(row.keys() == {"id", "status"} for row in reviewed.values())
        if not legacy:
            validate_graph(approved["requirements"])
        for key, row in reviewed.items():
            if (key not in original or original[key]["status"] != row["status"]
                    or not legacy and _decision(row) != _decision(original[key])):
                raise ValueError(f"{key}: original design differs from the complete request")
        for key in original.keys() - reviewed.keys():
            if original[key]["status"] == "confirmed":
                raise ValueError(f"{key}: confirmed requirement missing from the original design")
    notes = advisory_ids(items)
    for key, links in approved.get("coverage", {}).items():
        if original.get(key, {}).get("status") != "confirmed" and active_coverage(
                links, proposal=key in notes or key not in original):
            raise ValueError(f"{key}: active design coverage outside the confirmed requirements")


def receipt_items(receipt, project, design, *, allow_coverage_only=False):
    """Reconstruct the checklist behind a receipt, never its claimed exemptions."""
    if "task" in receipt:
        if not project:
            raise ValueError("provide --project to check proposals against the original task")
        current = read_checkpoint(task_directory(project, receipt["task"]))
        validate_revision(receipt.get("intake_revision"), current, "acceptance")
        return current["items"]
    return standalone_items(receipt_design(receipt, design), allow_coverage_only=allow_coverage_only)


def standalone_items(approved, *, allow_coverage_only=False):
    validate_intake_binding(approved, None)
    rows = approved.get("requirements", [])
    if allow_coverage_only and ("requirements" not in approved or
                                (rows and all(isinstance(r, dict) and r.keys() == {"id", "status"} for r in rows))):
        # Old designs bound only selectors and statuses. The separate full
        # checklist still supplies the wording in the final verification.
        return None
    validate_graph(rows)
    return rows


def _valid_selectors(selectors):
    return isinstance(selectors, list) and all(map(nonempty, selectors))


def validate_mapping(mapping, scope):
    if not isinstance(mapping, dict) or any(
        not identifier.strip() or not _valid_selectors(tests) or len(set(tests)) != len(tests)
        for identifier, tests in mapping.items()
    ):
        raise ValueError("acceptance map must map requirement IDs to unique test selectors")
    surplus = mapping.keys() - scope.keys()
    if surplus:
        raise ValueError("selectors mapped outside this verification scope: " + ", ".join(sorted(surplus)))


def validate_approved_requirements(approved, intake, scope):
    if not isinstance(approved, dict):
        raise ValueError("expected an approved design packet")
    if "delivery_scope" in approved:
        ids = {row["id"] for row in selected_items(approved, intake)}
        if ids != scope.keys():
            raise ValueError("tests must cover exactly the approved delivery scope")
        return
    if intake is None:
        validate_intake_binding(approved, None)
        return
    if "requirements" not in approved:
        raise ValueError("approved design needs its reviewed requirements")
    if "task" in approved or "intake_revision" in approved:
        # Narrowing the test run must not narrow the revision being approved.
        validate_checkpoint(approved, intake, complete=True)
        return
    _check_legacy_scope(approved, intake, scope)


def _check_legacy_scope(approved, intake, scope):
    confirmed = {identifier for identifier, status in scope.items() if status == "confirmed"}
    requirements = items_by_id(approved["requirements"])
    expected = [item for item in intake["items"] if item["id"] in confirmed]
    reviewed = [item for identifier, item in requirements.items() if identifier in confirmed]
    validate_checkpoint({"requirements": reviewed}, {"items": expected}, complete=True)


def _linked_cases(identifier, mapping):
    linked = mapping.get(identifier, {})
    if not isinstance(linked, dict):
        raise ValueError(f"{identifier}: map design case IDs to test selectors")
    for case, selectors in linked.items():
        if not case.strip() or not _valid_selectors(selectors):
            raise ValueError(f"{identifier}: invalid test selectors for {case}")
    return linked


def _case_selectors(identifier, coverage, mapping):
    links = coverage.get(identifier, {})
    if not isinstance(links, dict):
        raise ValueError(f"{identifier}: invalid approved design coverage")
    cases = links.get("tests", [])
    if not _valid_selectors(cases) or len(set(cases)) != len(cases):
        raise ValueError(f"{identifier}: invalid approved design cases")
    linked = _linked_cases(identifier, mapping)
    result = {case: linked.get(case, []) for case in dict.fromkeys([*cases, *linked])}
    if not cases:
        result["<missing approved acceptance case>"] = []
    return result


def expand_approved_cases(mapping, scope, approved):
    coverage = approved.get("coverage") if isinstance(approved, dict) else None
    if not isinstance(coverage, dict):
        raise ValueError("approved design must contain a coverage map")
    result = {}
    for identifier in mapping.keys() - scope.keys():
        raise ValueError(f"selectors mapped outside this verification scope: {identifier}")
    for identifier, status in scope.items():
        if status != "confirmed":
            continue
        result[identifier] = _case_selectors(identifier, coverage, mapping)
    return result


def case_mapping(approved_cases):
    return {
        identifier: list(dict.fromkeys(selector for tests in cases.values() for selector in tests))
        for identifier, cases in approved_cases.items()
    }


def acceptance_results(mapping, scope, results, approved_cases=None):
    rows = {}
    for identifier, state in scope.items():
        tests = {selector: results.get(selector, "missing") for selector in mapping.get(identifier, [])}
        if state in {"deferred", "excluded", "pending"}:
            verdict = state
        elif "failed" in tests.values():
            verdict = "failed"
        elif tests and set(tests.values()) == {"passed"} and (
            approved_cases is None or all(approved_cases.get(identifier, {}).values())
        ):
            verdict = "passed"
        else:
            verdict = "unverified"
        rows[identifier] = {"status": verdict, "tests": tests}
        if approved_cases is not None:
            rows[identifier]["cases"] = {
                case: {selector: tests[selector] for selector in selectors}
                for case, selectors in approved_cases.get(identifier, {}).items()
            }
    return rows


def parse_args():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--project", type=Path, required=True)
    cli.add_argument("--map", type=Path, required=True, help="JSON map from requirement IDs to JUnit selectors")
    cli.add_argument("--design", type=Path, help="approved design review packet with the original coverage map")
    add_edit_scope(cli)
    add_handoff_options(cli)
    output = cli.add_mutually_exclusive_group()
    output.add_argument("--keep-junit", type=Path, help="save the original public report at a new path outside the project")
    output.add_argument("--brief-dir", type=Path, help="new private directory outside the project for the full receipt, "
                        "test log and JUnit report. Print only counts and issues")
    cli.add_argument("--context", type=Path, help="current project-map context --stage verify output")
    cli.add_argument("--snapshot", action="append", default=[], help="project-relative source, fixture, or test file covered by this run")
    cli.add_argument("--task", help="existing Framework intake task UUID")
    cli.add_argument("--requirement", action="append", default=[], help="limit this check to a specific requirement ID")
    cli.add_argument("command", nargs=argparse.REMAINDER, help="test command after --, with {junit} for the report path")
    args = cli.parse_args()
    if args.command[:1] == ["--"]:
        args.command = args.command[1:]
    if not args.command or not any("{junit}" in argument for argument in args.command[1:]):
        cli.error("provide the project test command and its {junit} output argument after --")
    if args.keep_junit and (args.keep_junit.exists() or args.keep_junit.resolve().is_relative_to(args.project.resolve())):
        cli.error("--keep-junit needs an unused path outside the project")
    check_handoff_options(cli, args)
    if args.brief_dir:
        if args.brief_dir.resolve().is_relative_to(args.project.resolve()):
            cli.error("--brief-dir must be outside the project")
        try:
            args.brief_dir.mkdir(mode=0o700)
        except OSError as error:
            cli.error(f"--brief-dir needs a new directory: {error}")
        args.keep_junit = args.brief_dir / "junit.xml"
    return args


@dataclass(frozen=True)
class AcceptancePlan:
    scope: dict
    mapping: dict
    approved_cases: dict | None
    location: Path | None
    intake: dict | None
    snapshot: dict | None
    advisory: frozenset = frozenset()


def read_approval(args, receipt):
    if args.handoff:
        handoff, design, approved = load_handoff(args.handoff, args.handoff_sha256, args.developer, project=args.project)
        task = handoff_task(handoff, args.task)
        receipt["handoff_sha256"] = args.handoff_sha256
        if "mode" in handoff:
            receipt["mode"] = handoff["mode"]
        return task, design, approved, saved_hashes(handoff)
    if args.design:
        design = args.design.read_bytes()
        return args.task, design, json.loads(design.decode("utf-8-sig"), object_pairs_hook=unique_keys), None
    return args.task, None, None, None


def _check_active_selectors(mapping, scope, detailed):
    # Check before expanding cases, which only retains confirmed requirements.
    for identifier, status in scope.items():
        if status == "confirmed" or identifier not in mapping:
            continue
        has_tests = any(_linked_cases(identifier, mapping).values()) if detailed else bool(mapping[identifier])
        if has_tests:
            raise ValueError(f"{identifier}: {status} requirement cannot have mapped tests")


def approved_mapping(mapping, scope, approved):
    """Use the same approved case binding for acceptance, replay and repair."""
    if not isinstance(mapping, dict):
        raise ValueError("expected an acceptance map")
    _check_active_selectors(mapping, scope, True)
    cases = expand_approved_cases(mapping, scope, approved)
    selected = design_pairs(approved, scope)
    for identifier, pairs in selected.items():
        distinct_observations(identifier, pairs, cases.get(identifier, {}))
    selectors = case_mapping(cases)
    validate_mapping(selectors, scope)
    return selectors, cases, selected


def _acceptance_mapping(mapping, scope, design, approved, intake, receipt):
    approved_cases = None
    if design is not None:
        validate_approved_requirements(approved, intake, scope)
        mapping, approved_cases, selected = approved_mapping(mapping, scope, approved)
        if selected:
            receipt["counterexamples"] = selected
        receipt["design_sha256"] = digest(design)
    else:
        _check_active_selectors(mapping, scope, False)
        validate_mapping(mapping, scope)
    receipt["scope"] = list(scope)
    if not scope:
        raise ValueError("empty verification scope")
    return mapping, approved_cases


def _acceptance_snapshot(args, approved, design_files, receipt):
    approved_tests = approved_test_snapshot(approved) if approved is not None else {}
    paths = [*args.snapshot, *approved_tests]
    # Check the reviewed document again after the test command, even if its path
    # was not explicitly included in the caller's implementation snapshot.
    paths.extend(name for name in (design_files or {}) if name not in paths)
    snapshot = snapshot_paths(args.project, paths) if paths else None
    if any(snapshot[name] != sha for name, sha in (design_files or {}).items()):
        raise ValueError("saved design changed before testing")
    check_approved_tests(approved_tests, snapshot)
    if args.snapshot:
        receipt["snapshot"] = snapshot
    return snapshot


def _acceptance_scope(args, receipt, mapping, task, approved):
    """Bind the requested IDs to a full intake or the exact sealed section."""
    if not task and not args.requirement:
        raise ValueError("provide --task or the known --requirement IDs separately from the test map")
    location = task_directory(args.project, task) if task else None
    intake = read_checkpoint(location) if location else None
    if intake:
        receipt["task"] = intake["task"]
        receipt["intake_revision"] = intake["revision"]
    requested = set(args.requirement)
    if isinstance(approved, dict) and "delivery_scope" in approved:
        if not args.handoff:
            raise ValueError("a scoped design requires its sealed --handoff")
        receipt.update(scope_summary(approved, intake))
        ids = set(receipt["delivery_scope"])
        if (requested and requested != ids) or mapping.keys() != ids:
            raise ValueError("tests must cover exactly the approved delivery scope")
        requested = ids
    return requirement_scope(intake, requested, mapping, approved), location, intake


def prepare_acceptance(args, receipt):
    if args.context:
        receipt["project_context"] = read_context(args.project, args.context, "verify")
    mapping_bytes = args.map.read_bytes()
    mapping = json.loads(mapping_bytes.decode("utf-8-sig"), object_pairs_hook=unique_keys)
    receipt["mapping_sha256"] = digest(mapping_bytes)
    if not isinstance(mapping, dict):
        raise ValueError("expected a JSON acceptance map")

    task, design, approved, design_files = read_approval(args, receipt)
    scope, location, intake = _acceptance_scope(args, receipt, mapping, task, approved)
    mapping, approved_cases = _acceptance_mapping(mapping, scope, design, approved, intake, receipt)
    items = intake["items"] if intake else (approved or {}).get("requirements", [])
    advisory = advisory_ids(items)
    if approved:
        for key in advisory:
            if active_coverage(approved["coverage"].get(key), proposal=True):
                raise ValueError(f"{key}: an unadopted proposal cannot have active coverage")
    snapshot = _acceptance_snapshot(args, approved, design_files, receipt)
    if edits := approved_edit_scope(args, receipt.get("snapshot"), approved):
        receipt["edit_scope"] = edits
    return AcceptancePlan(scope, mapping, approved_cases, location, intake, snapshot, frozenset(advisory.intersection(scope)))


def run_tests(project, command, receipt, *, private=False, timeout=None, keep_junit=None, strict=False, log=None):
    receipt["command_sha256"] = digest(json.dumps(command, separators=(",", ":")).encode())
    with TemporaryDirectory(prefix="framework-acceptance-") as scratch:
        report = Path(scratch) / "acceptance.xml"
        invoked = [argument.replace("{junit}", str(report)) for argument in command]
        env = None
        if private:
            # Hidden tests and paired evaluations must not inherit the coordinator's Codex state.
            home = Path(scratch) / "codex-home"
            home.mkdir(mode=0o700)
            env = {k: v for k, v in os.environ.items() if not k.startswith("CODEX_") and k != "OPENAI_API_KEY"}
            env.update(CODEX_HOME=str(home), SDF_ISOLATED_REVIEW="1")
        process = subprocess.run(invoked, cwd=project, check=False, timeout=timeout, env=env,
                                 stdout=subprocess.DEVNULL if private else (log or sys.stderr),
                                 stderr=subprocess.DEVNULL if private else log)
        receipt["test_exit_code"] = process.returncode
        if not report.is_file() or (strict and report.is_symlink()):
            receipt["diagnostic"] = "test command did not produce a JUnit report"
            return {}, False
        report_bytes = report.read_bytes()
        if keep_junit is not None and not private:
            fd = os.open(keep_junit, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
            with os.fdopen(fd, "wb") as stream:
                stream.write(report_bytes)
        results, suite_failed, receipt["assertion_failures"] = read_results(report_bytes, strict=strict)
        receipt["junit_sha256"] = digest(report_bytes)
        return results, suite_failed


def summarize_acceptance(plan, results, suite_failed, receipt):
    rows = acceptance_results(plan.mapping, plan.scope, results, plan.approved_cases)
    receipt["requirements"] = rows
    if plan.advisory:
        receipt["advisory"] = sorted(plan.advisory)
    counts = requirement_counts(rows, plan.advisory)
    receipt["confirmed"] = counts["passed"] + counts["failed"] + counts["unverified"]
    receipt["passed"] = counts["passed"]
    if plan.location and read_checkpoint(plan.location) != plan.intake:
        receipt["diagnostic"] = "requirements changed while tests ran; rerun against the current revision"
    elif suite_failed:
        receipt["diagnostic"] = "the report contains failed tests or errors"
    elif (counts["passed"] and receipt["confirmed"] == counts["passed"]
          and not counts["pending"] and not receipt["test_exit_code"]):
        receipt["status"] = "passed"


def brief_result(receipt, results):
    """Show blockers without replacing the original evidence in the review pipeline."""
    rows = receipt["requirements"]
    summary = {key: receipt[key] for key in ("status", "test_exit_code", "diagnostic", "intake_revision",
                                                              "delivery_scope", "remaining", "advisory")
               if key in receipt}
    advisory = set(receipt.get("advisory", ()))
    summary["counts"] = requirement_counts(rows, advisory)
    attention, mapped = {}, set()
    for identifier, row in rows.items():
        mapped.update(row["tests"])
        if identifier not in advisory and row["status"] in {"failed", "unverified", "pending"}:
            issues = {key: state for key, state in row["tests"].items() if state != "passed"}
            missing = [case for case, tests in row.get("cases", {}).items() if not tests]
            attention[identifier] = {"status": row["status"], "tests": issues, "missing_cases": missing}
    summary["attention"] = attention
    summary["unmapped"] = {key: state for key, state in results.items() if key not in mapped and state != "passed"}
    return summary


def output_result(receipt, results, directory):
    if directory:
        try:
            with (directory / "receipt.json").open("x", encoding="utf-8") as stream:
                print(json.dumps(receipt, ensure_ascii=False), file=stream)
        except OSError as error:
            receipt.update(status="incomplete", diagnostic=f"cannot save full receipt: {error}")
        summary = brief_result(receipt, results)
        try:
            log = log_page(directory / "tests.log", limit=3)
            if log["alerts"]:
                summary["log_alerts"] = dict(count=log["alerts"], lines=[n for n, _ in log["attention"]],
                                             sha256=log["sha256"])
        except (OSError, ValueError):
            summary["log_unavailable"] = True
        print(json.dumps(summary, ensure_ascii=False))
    else:
        print(json.dumps(receipt, ensure_ascii=False))


def main():
    args = parse_args()
    results = {}
    receipt = {"status": "incomplete", "test_exit_code": None, "requirements": {}}
    try:
        plan = prepare_acceptance(args, receipt)
        with (args.brief_dir / "tests.log").open("xb") if args.brief_dir else nullcontext() as log:
            results, suite_failed = run_tests(args.project, args.command, receipt, keep_junit=args.keep_junit, log=log)
        if plan.snapshot is not None:
            check_snapshot(args.project, plan.snapshot)
        if current_edit_scope(args, receipt.get("snapshot")) != receipt.get("edit_scope"):
            raise ValueError("edit scope changed during acceptance")
        check_project_context(args.project, receipt)
        summarize_acceptance(plan, results, suite_failed, receipt)
    except (OSError, ValueError, ParseError) as error:
        receipt["diagnostic"] = str(error)
    output_result(receipt, results, args.brief_dir)
    return 0 if receipt["status"] == "passed" else 1


if __name__ == "__main__":
    run_cli(main)
