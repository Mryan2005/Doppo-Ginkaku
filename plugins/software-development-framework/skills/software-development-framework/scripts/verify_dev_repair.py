#!/usr/bin/env python3
"""Verify a failing assertion was fixed and optional controls passed in both runs."""

import argparse
import json
from pathlib import Path
import re
from xml.etree.ElementTree import ParseError

from counterexamples import distinct_observations
from dev_junit import read_results
from dev_snapshot import project_relative_file
from project_context import workspace_module
from requirement_graph import advisory_ids, items_by_id, require_ready
from review_io import digest, nonempty, run_cli, unique_keys
from verify_dev_coverage import (AcceptancePlan, approved_mapping, receipt_design, receipt_items,
                                 summarize_acceptance, validate_mapping)


def read_receipt(path):
    raw = path.read_bytes()
    receipt = json.loads(raw.decode("utf-8-sig"), object_pairs_hook=unique_keys)
    if not isinstance(receipt, dict):
        raise ValueError("an acceptance receipt must be a JSON object")
    for key in ("junit_sha256", "command_sha256", "mapping_sha256"):
        if not isinstance(receipt.get(key), str) or not re.fullmatch(r"[0-9a-f]{64}", receipt[key]):
            raise ValueError(f"record a fresh acceptance receipt with {key}: {path}")
    return receipt, digest(raw)


def _check_repair_snapshot(before, after, test_files):
    old, new = before.get("snapshot"), after.get("snapshot")
    if not isinstance(old, dict) or not isinstance(new, dict) or old.keys() != new.keys():
        raise ValueError("use the same snapshot paths for both runs")
    for path in old:
        if project_relative_file(path).as_posix() != path:
            raise ValueError(f"use normalized snapshot paths: {path}")
        if any(value is not None and not nonempty(value) for value in (old[path], new[path])):
            raise ValueError(f"invalid snapshot value: {path}")
    changed = {path for path in old if old[path] != new[path]}
    known_tests = set(test_files) | set(filter(workspace_module().test_source, changed))
    for path in sorted(known_tests):
        if not old.get(path) or path in changed:
            raise ValueError(f"acceptance test or fixture changed or was not captured: {path}")
    if not changed:
        raise ValueError("repair snapshot must include a changed implementation or behavior file")


def _check_cases(identifier, cases, tests):
    if not isinstance(cases, dict):
        raise ValueError(f"{identifier}: invalid acceptance cases")
    selectors = set()
    for case, outcomes in cases.items():
        if not nonempty(case) or not isinstance(outcomes, dict) or not outcomes:
            raise ValueError(f"{identifier}: missing selectors for acceptance case {case}")
        selectors.update(outcomes)
    if selectors != tests.keys():
        raise ValueError(f"{identifier}: case selectors differ from mapped tests")


def _repair_scope(after, project, design):
    ids = after["scope"]
    rows = after["requirements"]
    if (not isinstance(ids, list) or not all(map(nonempty, ids)) or not isinstance(rows, dict)
            or len(ids) != len(rows) or set(ids) != rows.keys()):
        raise ValueError("expected one requirement row for each unique ID in scope")
    advisory = frozenset()
    if after.get("advisory"):
        items = receipt_items(after, project, design)
        require_ready(items, set(ids))
        original = items_by_id(items)
        advisory = frozenset(advisory_ids(items).intersection(ids))
        if after["advisory"] != sorted(advisory):
            raise ValueError("repair proposals differ from the original checklist")
    scope = {}
    for identifier, row in rows.items():
        status = row.get("status", "passed")
        scope[identifier] = status if status in ("excluded", "deferred", "pending") else "confirmed"
        if advisory and (identifier not in original or original[identifier]["status"] != scope[identifier]):
            raise ValueError(f"{identifier}: repair scope differs from the original checklist")
    return scope, advisory


def _repair_plan(after, project, design, mapping_path=None):
    """Use one scope and selector-to-case mapping to replay both runs."""
    scope, advisory = _repair_scope(after, project, design)
    if mapping_path:
        approved = receipt_design(after, design)
        raw = mapping_path.read_bytes()
        if digest(raw) != after["mapping_sha256"]:
            raise ValueError("original mapping differs from the repair receipts")
        linked = json.loads(raw.decode("utf-8-sig"), object_pairs_hook=unique_keys)
        mapping, cases, _ = approved_mapping(linked, scope, approved)
        return AcceptancePlan(scope, mapping, cases, None, None, None, advisory)
    mapping, cases = {}, {}
    for identifier, row in after["requirements"].items():
        tests = row["tests"]
        if not isinstance(tests, dict) or (identifier in advisory and tests):
            raise ValueError(f"{identifier}: invalid test selectors")
        mapping[identifier] = list(tests)
        if "cases" in row or "design_sha256" in after:
            _check_cases(identifier, row.get("cases"), tests)
            cases[identifier] = row["cases"]
    validate_mapping(mapping, scope)
    return AcceptancePlan(scope, mapping, cases or None, None, None, None, advisory)


def _outcomes(receipt, report):
    assertions = receipt.get("assertion_failures", [])
    if (not isinstance(assertions, list) or not all(map(nonempty, assertions))
            or len(set(assertions)) != len(assertions)):
        raise ValueError("expected a list of unique reported assertion failures")
    if report is not None:
        raw = report.read_bytes()
        if digest(raw) != receipt["junit_sha256"]:
            raise ValueError(f"JUnit report does not match receipt: {report}")
        results, failed, actual = read_results(raw, strict=True)
        if actual != receipt["assertion_failures"]:
            raise ValueError(f"reported assertion failures differ from JUnit: {report}")
        return results, failed

    results = {key: state for row in receipt["requirements"].values() for key, state in row["tests"].items()}
    if not set(results.values()) <= {"passed", "failed", "skipped", "unverified", "ambiguous"}:
        raise ValueError("missing or invalid test outcome")
    if any(key in results and results[key] != "failed" for key in assertions):
        raise ValueError("reported assertion failures conflict with mapped tests")
    return results, bool(assertions) or "failed" in results.values()


def _check_summary(receipt, replay, *, strict):
    # Original short receipts may omit counts, exit codes and row statuses.
    if not strict:
        for key, row in replay["requirements"].items():
            if "status" not in receipt["requirements"].get(key, {}):
                row.pop("status")
    if replay["requirements"] != receipt["requirements"]:
        raise ValueError("scope, test selectors, cases or outcomes differ from the acceptance receipt")
    for key in ("status", "confirmed", "passed", "diagnostic"):
        if not strict and key not in receipt:
            continue
        if receipt.get(key) != replay.get(key) or type(receipt.get(key)) is not type(replay.get(key)):
            raise ValueError(f"inconsistent acceptance {key}")


def _replay(receipt, plan, report):
    results, failed = _outcomes(receipt, report)
    if any(key not in results for selectors in plan.mapping.values() for key in selectors):
        raise ValueError("mapped selector is missing from the test results")
    code = receipt.get("test_exit_code", 0 if report is None else None)
    if type(code) is not int or code < 0 or (receipt["status"] == "passed" and code):
        raise ValueError("invalid test_exit_code: the repair command must exit with code 0")
    replay = {"status": "incomplete", "test_exit_code": code}
    summarize_acceptance(plan, results, failed, replay)
    _check_summary(receipt, replay, strict=report is not None)


def _check_selectors(before, after, scope, witnesses, controls):
    def original_outcome(identifier, selector):
        if scope.get(identifier) != "confirmed":
            raise ValueError(f"{identifier}: {selector} must belong to a confirmed requirement")
        observed = after["requirements"][identifier]["tests"].get(selector, "missing")
        if observed != "passed":
            raise ValueError(f"{identifier}: {selector} must pass after the repair (observed {observed})")
        return before["requirements"][identifier]["tests"].get(selector)

    assertions = set(before.get("assertion_failures", []))
    witnessed = set()
    for identifier, selector in witnesses:
        if original_outcome(identifier, selector) != "failed" or selector not in assertions:
            raise ValueError(f"{identifier}: {selector} must fail a reported assertion before and pass after")
        witnessed.add(selector)
    for identifier, selector in controls:
        if selector in witnessed:
            raise ValueError(f"{identifier}: witness {selector} cannot also be a control")
        if original_outcome(identifier, selector) != "passed":
            raise ValueError(f"{identifier}: control {selector} must pass before and after")


def _paired_checks(after, before, requested, plan):
    """Derive witnesses and controls from approved cases without repeating selector names."""
    witnesses, controls = set(), set()
    failures = set(before.get("assertion_failures", []))
    for key, name in requested:
        pairs = after.get("counterexamples", {}).get(key, {})
        if name not in pairs:
            raise ValueError(f"{key}: unknown counterexample {name}")
        cases = plan.approved_cases[key]
        owners = distinct_observations(key, pairs, cases)
        failed = {selector for selector in failures if owners.get(selector) == name}
        if not failed:
            raise ValueError(f"{key}: {name} needs its own failing baseline assertion")
        witnesses.update((key, selector) for selector in failed)
        controls.update((key, selector) for selector in cases[pairs[name]])
    return sorted(witnesses), sorted(controls)


def verify(before, after, test_files, witnesses, *, controls=(), before_junit=None, after_junit=None,
           project=None, design=None, counterexamples=(), mapping_path=None):
    if (before_junit is None) != (after_junit is None):
        raise ValueError("provide both --before-junit and --after-junit")
    for key in ("command_sha256", "mapping_sha256", "task", "intake_revision", "design_sha256",
                "handoff_sha256", "mode", "scope", "advisory", "counterexamples"):
        if before.get(key) != after.get(key) or type(before.get(key)) is not type(after.get(key)):
            raise ValueError(f"acceptance runs differ in {key}")
    if not before.get("scope") or before["status"] != "incomplete":
        raise ValueError("expected a failing baseline with a nonempty requirement scope")
    if before["junit_sha256"] == after["junit_sha256"]:
        raise ValueError("baseline and repair must use different test reports")
    _check_repair_snapshot(before, after, test_files)
    if counterexamples and (not mapping_path or before_junit is None):
        raise ValueError("a paired repair requires the original --map and both JUnit reports")
    plan = _repair_plan(after, project, design, mapping_path)
    _replay(before, plan, before_junit)
    _replay(after, plan, after_junit)
    if counterexamples:
        risks, normal = _paired_checks(after, before, counterexamples, plan)
        witnesses = [*witnesses, *risks]
        controls = [*controls, *normal]
    if not witnesses:
        raise ValueError("identify a failing assertion with --witness or --counterexample")
    _check_selectors(before, after, plan.scope, witnesses, controls)
    if after["status"] != "passed":
        raise ValueError("incomplete repair: " + (after.get("diagnostic") or "some requirements did not pass"))
    return witnesses, controls


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("before", type=Path, help="acceptance JSON for the original implementation")
    parser.add_argument("after", type=Path, help="acceptance JSON for the repaired implementation")
    parser.add_argument("--project", type=Path, help="task project when the receipts include proposals")
    parser.add_argument("--design", type=Path, help="original design packet for proposals or paired checks")
    parser.add_argument("--map", type=Path, help="original case-to-selector map for paired checks")
    parser.add_argument("--before-junit", type=Path, help="original JUnit report saved with --keep-junit")
    parser.add_argument("--after-junit", type=Path, help="repaired JUnit report saved with --keep-junit")
    parser.add_argument("--test-file", action="append", required=True, help="unchanged snapshot path of a test or fixture")
    parser.add_argument("--witness", action="append", nargs=2, default=[], metavar=("REQUIREMENT", "SELECTOR"))
    parser.add_argument("--counterexample", action="append", nargs=2, default=[], metavar=("REQUIREMENT", "CASE"),
                        help="check a failing scenario and its preserved control from --design")
    parser.add_argument("--control", action="append", nargs=2, default=[], metavar=("REQUIREMENT", "SELECTOR"),
                        help="test that must pass both before and after the repair (repeatable)")
    args = parser.parse_args()
    try:
        before, before_sha = read_receipt(args.before)
        after, after_sha = read_receipt(args.after)
        witnesses, controls = verify(
            before, after, args.test_file, args.witness, controls=args.control, counterexamples=args.counterexample,
            before_junit=args.before_junit, after_junit=args.after_junit, project=args.project, design=args.design,
            mapping_path=args.map)
        result = {"verdict": "pass", "before_sha256": before_sha, "after_sha256": after_sha,
                  "witnesses": witnesses, "reports_checked": args.before_junit is not None}
        if controls:
            result["controls"] = controls
    except (OSError, ValueError, ParseError, LookupError, TypeError, AttributeError) as error:
        result = {"verdict": "fail", "diagnostic": str(error)}
    print(json.dumps(result, ensure_ascii=False))
    return 0 if result["verdict"] == "pass" else 1


if __name__ == "__main__":
    run_cli(main)
