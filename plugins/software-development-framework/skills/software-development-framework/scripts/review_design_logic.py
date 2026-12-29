#!/usr/bin/env python3
"""Review confirmed requirements, behavior and acceptance in an independent session."""

import argparse
from collections import Counter
import json
import re
from functools import partial

from counterexamples import design_pairs
from design_markdown import design_index, design_parts, validate_markdown
from dev_snapshot import approved_test_snapshot
from requirement_graph import (STATUSES, active_coverage, advisory_ids, identifiers, items_by_id,
                               require_ready, requirement_counts)
from review_io import digest, has_text_fields, nonempty, run_cli, unique_keys
from review_session import AGENTS, run_design_review, run_reviewer


PROFILE = AGENTS / "logic-compliance-reviewer.toml"


def contains_identifier(text, identifier):
    return re.search(rf"(?<![\w.-]){re.escape(identifier)}(?![\w.-])", text) is not None


def validate_candidate(candidate, *, require_tests=False, require_behavior=False):
    diagnostics = _candidate_diagnostics(candidate, require_tests, require_behavior)
    return [item["message"] for item in diagnostics]


def _candidate_diagnostics(candidate, require_tests, require_behavior):
    if not isinstance(candidate, dict) or not nonempty(candidate.get("design")):
        raise ValueError("provide a nonempty design string")
    requirements = candidate.get("requirements")
    coverage = candidate.get("coverage")
    evidence = candidate.get("evidence")
    if not isinstance(requirements, list) or not requirements or not isinstance(coverage, dict):
        raise ValueError("provide requirements and the coverage map")
    if not isinstance(evidence, list) or any(
        not has_text_fields(entry, "source", "text")
        for entry in evidence
    ):
        raise ValueError("evidence must list source and text for each excerpt")

    artifacts = candidate.get("artifacts", {})
    if not isinstance(artifacts, dict) or any(
        not nonempty(key) or not nonempty(content) for key, content in artifacts.items()
    ):
        raise ValueError("artifacts must map skeleton identifiers to their exact text")
    approved_test_snapshot(candidate)

    # Report missing links with their requirement IDs before general syntax errors.
    parts = list(design_parts(candidate["design"]))
    diagnostics = _coverage_diagnostics(candidate, parts, require_tests)
    try:
        design_pairs(candidate, coverage, parts=parts)
    except ValueError as error:
        diagnostics.append({"line": 0, "message": str(error)})
    if require_behavior and not diagnostics:
        validate_markdown(parts, require_tests=require_tests, require_behavior=True)
    return diagnostics


def _section_errors(identifier, links, sections, require_tests):
    section = links["section"]
    matches = [parts for title, parts in sections if contains_identifier(title, section)]
    if len(matches) != 1:
        yield f"{identifier}: expected one design heading for {section}"
        return
    parts = matches[0]
    if not any(part.info is None and contains_identifier(part.content, identifier) for part in parts):
        yield f"{identifier}: requirement is missing from section {section}"
    if not require_tests and "verification" in links:
        criterion = links["verification"]
        if not nonempty(criterion) or criterion not in "\n".join(part.content for part in parts):
            yield f"{identifier}: verification is missing from section {section}"


def _acceptance_errors(identifier, links, known_tests, linked, require_tests):
    cases = links.get("tests")
    if not isinstance(cases, list) or any(not nonempty(case) for case in cases):
        yield f"{identifier}: acceptance map must list case IDs"
    elif cases:
        linked.update(cases)
        for case, count in Counter(cases).items():
            if count > 1:
                yield f"{identifier}: duplicate acceptance case {case}"
            if case not in known_tests:
                yield f"{identifier}: acceptance case {case} is missing from the candidate"
    elif require_tests:
        yield f"{identifier}: detailed design requires an acceptance case"
    elif "verification" not in links:
        yield f"{identifier}: missing acceptance case or explicit review criterion"


def _inactive_errors(identifier, status, links, advisory):
    if status == "pending" and identifier not in advisory:
        yield f"{identifier}: unresolved requirement affecting this review"
    if active_coverage(links, proposal=identifier in advisory):
        yield f"{identifier}: {status} requirement cannot have active coverage"


def _reviewed_items(candidate):
    requirements = items_by_id(candidate["requirements"])
    for identifier, row in requirements.items():
        if not has_text_fields(row, "source", "text", "status") or row["status"] not in STATUSES:
            raise ValueError(f"{identifier}: requirements need id, source, text and a valid status")
    section = "delivery_scope" in candidate
    if section and (identifiers(candidate["delivery_scope"], "delivery_scope") != requirements.keys()
                    or any(row.get("status") != "confirmed" for row in requirements.values())):
        raise ValueError("delivery_scope must match the confirmed requirements in this section")
    require_ready(candidate["requirements"], section=section)
    return requirements


def _coverage_diagnostics(candidate, parts, require_tests):
    sections, known_tests = design_index(parts)
    coverage = candidate["coverage"]
    requirements = _reviewed_items(candidate)
    advisory = advisory_ids(candidate["requirements"])
    linked = set()
    errors = []
    if advisory and not requirement_counts(requirements, advisory)["confirmed"]:
        errors.append("review needs a confirmed requirement")
    for identifier, requirement in requirements.items():
        status = requirement["status"]
        links = coverage.get(identifier)
        if status != "confirmed":
            errors.extend(_inactive_errors(identifier, status, links, advisory))
            continue
        if not isinstance(links, dict) or not nonempty(links.get("section")):
            errors.append(f"{identifier}: missing design section")
            continue
        errors.extend(_section_errors(identifier, links, sections, require_tests))
        errors.extend(_acceptance_errors(identifier, links, known_tests, linked, require_tests))
    for identifier in sorted(coverage.keys() - requirements.keys()):
        errors.append(f"{identifier}: coverage refers to an unknown requirement")
    diagnostics = [{"line": 0, "message": error} for error in errors]
    if require_tests:
        for case, line in known_tests.items():
            if case not in linked:
                diagnostics.append({"line": line, "message": f"test {case} is not linked to a confirmed requirement"})
    return diagnostics


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--check-coverage", action="store_true", help="check requirement links without starting the reviewer")
    cli.add_argument("--require-tests", action="store_true",
                     help="check links both ways between confirmed requirements and pseudocode tests")
    cli.add_argument("--require-behavior", action="store_true", help="also run the full Markdown syntax check on the detailed design")
    cli.add_argument("file", help="JSON packet with design, requirements, coverage and evidence, or - for standard input")
    args = cli.parse_args()
    if args.require_behavior and not args.check_coverage:
        cli.error("--require-behavior applies to the combined static check with --check-coverage")
    receipt = dict(require_tests=args.require_tests, verdict="blocked", sha256=None,
                   design_sha256=None, review_thread=None, diagnostics=[])
    return run_design_review(args.file, receipt, partial(review_logic, args))


def review_logic(args, raw, receipt):
    try:
        candidate = json.loads(raw.decode("utf-8-sig"), object_pairs_hook=unique_keys)
        diagnostics = _candidate_diagnostics(candidate, args.require_tests, args.require_behavior)
        receipt["design_sha256"] = digest(candidate["design"].encode("utf-8"))
        if diagnostics:
            receipt["verdict"] = "fail"
            receipt["diagnostics"] = diagnostics
        elif args.check_coverage:
            receipt["verdict"] = "coverage-only"
        else:
            receipt.update(run_reviewer(candidate, profile=PROFILE))
    except SyntaxError as error:
        receipt["verdict"] = "fail"
        receipt["diagnostics"] = [{"line": error.lineno or 0, "message": error.msg}]
    except json.JSONDecodeError as error:
        receipt["diagnostics"] = [{"line": error.lineno, "message": (
            "Expected a JSON review packet with design, requirements, coverage and evidence. "
            "For raw Markdown use check_design_syntax.py. " + error.msg
        )}]


if __name__ == "__main__":
    run_cli(main)
