#!/usr/bin/env python3
"""Check delivery evidence and launch the independent reviews for the selected mode."""

import argparse
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import subprocess

from counterexamples import check_receipt_pairs
from design_intake import read_checkpoint, task_directory
from delivery_scope import scope_summary
from dev_handoff import (REVIEW_MODES, add_handoff_options, check_handoff_options, design_sessions,
                         load_handoff, rigorous_participants)
from project_context import check_project_context
from dev_scope import add_edit_scope, approved_edit_scope, reviewed_change, scope_design
from dev_snapshot import approved_test_snapshot, check_approved_tests, check_snapshot
from dev_hidden import check_suite, run_hidden
from requirement_graph import advisory_ids, decision_fields, items_by_id, require_ready
from review_io import digest, distinct_sessions, emit_verdict, has_text_fields, nonempty, read_source, run_cli, unique_keys
from review_safety import validate_safeguards
from review_session import AGENTS, run_reviewer
from verify_dev_coverage import receipt_design, receipt_items, standalone_items


ROLES = {
    "requirements": AGENTS / "dev-requirements-reviewer.toml",
    "code": AGENTS / "dev-code-reviewer.toml",
}


def all_passed(results):
    return isinstance(results, dict) and bool(results) and all(state == "passed" for state in results.values())


def observation_errors(identifier, row, design_sha):
    if not isinstance(row, dict) or row.get("status") != "passed":
        yield f"{identifier}: acceptance is missing or did not pass"
    elif "tests" in row:
        if not all_passed(row["tests"]):
            yield f"{identifier}: some acceptance tests are missing or did not pass"
    elif not nonempty(row.get("evidence")):
        yield f"{identifier}: passed acceptance needs test or observation evidence"
    if design_sha and isinstance(row, dict) and "tests" in row:
        cases = row.get("cases")
        if not isinstance(cases, dict) or not cases or not all(map(all_passed, cases.values())):
            yield f"{identifier}: approved acceptance case evidence is incomplete"


def _review_inputs(packet):
    if not isinstance(packet, dict) or not isinstance(packet.get("diff"), str):
        raise ValueError("provide the exact diff; use an empty string for verified existing behavior")
    requirements = packet.get("requirements")
    acceptance = packet.get("acceptance")
    evidence = packet.get("evidence")
    if not isinstance(requirements, list) or not requirements or not isinstance(acceptance, dict):
        raise ValueError("provide confirmed requirements and acceptance results")
    if not isinstance(evidence, list) or not evidence or any(
        not has_text_fields(entry, "source", "text") for entry in evidence
    ):
        raise ValueError("evidence must contain reproducible source and text excerpts")
    observations = acceptance.get("requirements")
    if not isinstance(observations, dict):
        raise ValueError("acceptance results need a map of requirement IDs to observations")

    return requirements, acceptance, observations


def validate_changes(packet, *, advisory=frozenset()):
    requirements, acceptance, observations = _review_inputs(packet)
    problems = []
    if acceptance.get("status") != "passed" or acceptance.get("test_exit_code", 0) != 0:
        problems.append("the implementation acceptance run is incomplete")
    design_sha = packet.get("design_sha256")
    if design_sha is not None and (not isinstance(design_sha, str) or not design_sha
                                   or acceptance.get("design_sha256") != design_sha):
        problems.append("acceptance evidence must come from the approved design packet")
    required = set()
    for requirement in requirements:
        if not has_text_fields(requirement, "id", "source", "text"):
            raise ValueError("each requirement needs a stable id, source and text")
        identifier = requirement["id"]
        if identifier in required:
            raise ValueError(f"duplicate requirement {identifier}")
        required.add(identifier)
        problems.extend(observation_errors(identifier, observations.get(identifier), design_sha))
    problems.extend(_check_extra_rows(acceptance, observations, required, advisory))
    return problems


def _check_extra_rows(acceptance, observations, required, advisory):
    """Independent ideas may appear in receipts but cannot substitute for observed work."""
    notes = advisory.intersection(observations)
    if "advisory" in acceptance and acceptance["advisory"] != sorted(notes):
        yield "acceptance proposals differ from the original checklist"
    for identifier in notes:
        row = observations[identifier]
        if (not isinstance(row, dict) or row.get("status") != "pending" or row.get("tests", {}) != {}
                or row.get("cases", {}) != {} or row.keys() - {"status", "tests", "cases"}):
            yield f"{identifier}: an unadopted proposal cannot supply acceptance evidence"
    extra = {identifier for identifier, row in observations.items()
             if isinstance(row, dict) and row.get("status") not in {"excluded", "deferred"}} - required - notes
    if extra:
        yield "review packet omits acceptance requirement IDs: " + ", ".join(sorted(extra))


def _review_advisory(args, acceptance):
    observations = acceptance.get("requirements", {})
    if not isinstance(observations, dict) or not (args.handoff or args.design or "task" in acceptance):
        return set()
    pending = any(isinstance(row, dict) and row.get("status") == "pending" for row in observations.values())
    if not acceptance.get("advisory") and not pending:
        return set()
    if args.handoff and "task" not in acceptance:
        _, _, approved = load_handoff(args.handoff, args.handoff_sha256, args.developer, project=args.project)
        items = approved["requirements"]
    else:
        items = receipt_items(acceptance, args.project, args.design)
    require_ready(items, set(observations))
    return advisory_ids(items)


def check_requirement_text(supplied, authoritative, label):
    approved_by_id = {row["id"]: row for row in authoritative if row.get("status") == "confirmed"}
    for requirement in supplied:
        identifier = requirement["id"]
        approved = approved_by_id.get(identifier)
        if not approved or decision_fields(requirement) != decision_fields(approved):
            raise ValueError(f"{identifier}: review requirement differs from the {label}")


def _check_approved_cases(requirements, approved, acceptance):
    for requirement in requirements:
        identifier = requirement["id"]
        approved_cases = approved["coverage"][identifier]["tests"]
        row = acceptance["requirements"][identifier]
        cases = row.get("cases")
        if not isinstance(cases, dict):
            raise ValueError(f"{identifier}: invalid approved case evidence")
        for case in approved_cases:
            observed = cases.get(case)
            if "tests" in row:
                verified = isinstance(observed, dict) and observed and all(
                    state == "passed" and row["tests"].get(selector) == "passed"
                    for selector, state in observed.items()
                )
            else:
                verified = nonempty(observed)
            if not verified:
                raise ValueError(f"{identifier}: approved acceptance case is missing valid evidence: {case}")


def _check_review_scope(args, packet, handoff, approved):
    acceptance = packet["acceptance"]
    current = read_checkpoint(task_directory(args.project, handoff["task"]))
    summary = scope_summary(approved, current)
    keys = set(summary["delivery_scope"])
    if (any(acceptance.get(k) != v for k, v in summary.items())
            or acceptance.get("scope") != summary["delivery_scope"]
            or keys != acceptance["requirements"].keys()
            or items_by_id(packet["requirements"]) != items_by_id(approved["requirements"])):
        raise ValueError("review must cover exactly the approved delivery scope")


def _standalone_design(design, acceptance):
    if "delivery_scope" in acceptance:
        raise ValueError("a scoped delivery requires the approved handoff")
    if acceptance.get("handoff_sha256"):
        raise ValueError("provide the approved handoff when reviewing a handoff acceptance run")
    if "counterexamples" in acceptance and not design:
        raise ValueError("provide the approved design to verify counterexamples")
    if design or "design_sha256" in acceptance:
        return receipt_design(acceptance, design)
    return None


def check_handoff_evidence(args, packet):
    acceptance = packet["acceptance"]
    if "mode" in acceptance and acceptance["mode"] != args.mode:
        raise ValueError("acceptance mode does not match --mode")
    if not args.handoff:
        return None, _standalone_design(args.design, acceptance)
    handoff, raw, approved = load_handoff(args.handoff, args.handoff_sha256, args.developer, project=args.project)
    if "mode" in handoff and handoff["mode"] != args.mode:
        raise ValueError("sealed handoff mode does not match --mode")
    if (acceptance.get("handoff_sha256") != args.handoff_sha256
            or acceptance.get("design_sha256") != digest(raw)
            or (handoff.get("task") and acceptance.get("task") != handoff["task"])):
        raise ValueError("acceptance evidence must come from this approved handoff and intake task")
    check_approved_tests(approved_test_snapshot(approved), acceptance.get("snapshot"))
    if "delivery_scope" in handoff:
        _check_review_scope(args, packet, handoff, approved)
    elif "delivery_scope" in acceptance:
        raise ValueError("full handoff cannot supply a scoped acceptance")
    check_requirement_text(packet["requirements"], approved["requirements"], "approved handoff")
    check_receipt_pairs(approved, acceptance)
    _check_approved_cases(packet["requirements"], approved, acceptance)
    return handoff, approved


def _check_request(args, packet, approved):
    acceptance = packet["acceptance"]
    project = args.project
    if "task" in acceptance:
        checkpoint = read_checkpoint(task_directory(project, acceptance["task"]))
        if (type(acceptance.get("intake_revision")) is not int
                or checkpoint["revision"] != acceptance["intake_revision"]):
            raise ValueError("requirements changed after the acceptance run")
        check_requirement_text(packet["requirements"], checkpoint["items"], "current intake")
        require_ready(checkpoint["items"], {r["id"] for r in packet["requirements"]})
    elif args.design:
        items = standalone_items(approved, allow_coverage_only=True)
        if items is not None:
            check_requirement_text(packet["requirements"], items, "original design")


def check_current_evidence(args, packet):
    acceptance = packet["acceptance"]
    project = args.project
    if ("snapshot" in acceptance or "task" in acceptance) and project is None:
        raise ValueError("provide --project to verify the current acceptance evidence")
    check_project_context(project, acceptance)
    if "snapshot" in acceptance:
        check_snapshot(project, acceptance["snapshot"])
    elif any("tests" in row for row in acceptance["requirements"].values() if isinstance(row, dict)):
        raise ValueError("rerun acceptance with --snapshot before reviewing this project")
    handoff, approved = check_handoff_evidence(args, packet)
    _check_request(args, packet, approved)
    if approved_edit_scope(args, acceptance.get("snapshot"), approved) != acceptance.get("edit_scope"):
        raise ValueError("supply the same --edit-scope and verified changes as the acceptance run")
    return handoff, approved


def review_role(packet, profile):
    try:
        return run_reviewer(packet, profile=profile)
    except (OSError, ValueError, KeyError, TypeError, subprocess.TimeoutExpired) as error:
        return {"verdict": "blocked", "review_thread": None,
                "diagnostics": [{"line": 0, "message": str(error)}]}


def review_participants(developer, handoff):
    if developer is not None and not distinct_sessions(developer):
        raise ValueError("supply a developer session without surrounding whitespace")
    participants = {developer} if developer else set()
    if handoff:
        design = design_sessions(handoff)
        if developer in design:
            raise ValueError("development needs a different agent session from design and its reviews")
        participants.update(design)
    return participants


def _rigorous_tests(args, packet, handoff, participants):
    if not handoff or not args.project or not packet["acceptance"].get("snapshot"):
        raise ValueError("Rigorous needs --project, an approved --handoff and a public acceptance snapshot")
    if not rigorous_participants(handoff, participants):
        raise ValueError("seal an authorized handoff with independent design and review sessions")
    if not (args.hidden_suite and args.hidden_sha256 and args.hidden_command):
        raise ValueError("Rigorous needs --hidden-suite, --hidden-sha256 and --hidden-command")
    return run_hidden(args, packet, participants)


def _review_evidence(args, packet, approved):
    keys = ("requirements", "diff", "acceptance", "evidence")
    evidence = {key: packet[key] for key in keys if key in packet}
    edits = packet["acceptance"].get("edit_scope")
    if edits and edits["changed"] and not packet["diff"].strip():
        raise ValueError("provide the actual diff for the changed files in the edit scope")
    # Never trust replacement design text or a revision chosen by the implementer.
    if approved:
        evidence["design_sha256"] = packet["acceptance"]["design_sha256"]
        if "intake_revision" in approved:
            evidence["design_revision"] = approved["intake_revision"]
        coverage = approved.get("coverage", {})
        evidence["coverage"] = {row["id"]: coverage[row["id"]] for row in packet["requirements"]
                                if row["id"] in coverage}
    if approved and "design" in approved:
        evidence["design"] = approved["design"]
    elif edits and edits["design_sha256"]:
        path, pin = args.edit_scope
        evidence["design"] = scope_design(args.project, Path(path), pin)
    return evidence


def _run_reviews(mode, evidence, receipt):
    if "hidden" in receipt:
        evidence["hidden"] = receipt["hidden"]
    roles = {"requirements": ROLES["requirements"]} if mode == "standard" else ROLES
    with ThreadPoolExecutor(max_workers=len(roles)) as pool:
        jobs = {role: pool.submit(review_role, evidence, profile) for role, profile in roles.items()}
        receipt["reviews"] = {role: job.result() for role, job in jobs.items()}


def _reviews_passed(receipt, participants):
    results = {result["verdict"] for result in receipt["reviews"].values()}
    if "fail" in results:
        receipt["verdict"] = "fail"
        return False
    if results != {"pass"}:
        return False
    for result in receipt["reviews"].values():
        validate_safeguards(result)
    threads = {result["review_thread"] for result in receipt["reviews"].values()}
    if len(threads) != len(receipt["reviews"]) or not distinct_sessions(*threads, *participants):
        receipt["diagnostics"] = ["independent reviews must have different session IDs"]
        return False
    return True


def review_changes(args, packet, receipt):
    handoff, approved = check_current_evidence(args, packet)
    participants = review_participants(args.developer, handoff)
    if args.mode == "rigorous":
        hidden = _rigorous_tests(args, packet, handoff, participants)
        receipt["hidden"] = hidden
        if hidden["status"] != "passed":
            receipt["verdict"] = "fail"
            receipt["diagnostics"] = ["hidden tests did not all pass"]
            return
        participants.add(hidden["author"])
        check_current_evidence(args, packet)
    if args.base or args.edit_scope:
        if args.project is None or not packet["acceptance"].get("snapshot"):
            raise ValueError("--base or --edit-scope needs --project and an acceptance snapshot")
        base, packet["diff"] = reviewed_change(args, args.base, packet["acceptance"])
        if base:
            receipt["base_revision"] = base
        receipt["diff_sha256"] = digest(packet["diff"].encode("utf-8"))

    _run_reviews(args.mode, _review_evidence(args, packet, approved), receipt)
    if not _reviews_passed(receipt, participants):
        return

    # The worktree and requirement revision can change while either reviewer runs.
    check_current_evidence(args, packet)
    if args.mode == "rigorous":
        check_suite(args)
    if args.base or args.edit_scope:
        _, current_diff = reviewed_change(args, receipt.get("base_revision"), packet["acceptance"])
        if digest(current_diff.encode("utf-8")) != receipt["diff_sha256"]:
            raise ValueError("reviewed change differs from the current workspace")
    receipt["verdict"] = "pass"


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--project", type=Path, help="workspace for checking current acceptance file hashes and requirements")
    cli.add_argument("--design", type=Path, help="original design packet when acceptance used --design")
    add_edit_scope(cli)
    cli.add_argument("--base", help="review the actual Git diff of acceptance snapshot files against this task starting commit")
    add_handoff_options(cli)
    cli.add_argument("--mode", type=str.lower, choices=REVIEW_MODES,
                     help="Standard needs one independent reviewer, Rigorous adds hidden tests and code review")
    cli.add_argument("--hidden-suite", type=Path, help="external manifest for a Rigorous review")
    cli.add_argument("--hidden-sha256", help="manifest fingerprint pinned by the coordinator")
    cli.add_argument("file", help="exact JSON review packet or - for standard input")
    cli.add_argument("--hidden-command", nargs=argparse.REMAINDER, help="trusted test command with {hidden} and {junit}")
    args = cli.parse_args()
    check_handoff_options(cli, args)
    receipt = {"verdict": "blocked", "sha256": None, "diff_sha256": None, "reviews": {}, "diagnostics": []}
    if args.mode:
        receipt["mode"] = args.mode
    if args.developer:
        receipt["developer"] = args.developer
    try:
        if args.mode != "rigorous" and any((args.hidden_suite, args.hidden_sha256, args.hidden_command is not None)):
            raise ValueError("hidden testing requires --mode rigorous")
        raw = read_source(args.file)
        receipt["sha256"] = digest(raw)
        packet = json.loads(raw.decode("utf-8-sig"), object_pairs_hook=unique_keys)
        if isinstance(packet, dict) and "mode" in packet and str(packet["mode"]).lower() != args.mode:
            raise ValueError("review packet mode does not match --mode")
        if (args.base or args.edit_scope) and isinstance(packet, dict):
            packet = {**packet, "diff": ""}
        advisory = _review_advisory(args, packet.get("acceptance", {}))
        problems = validate_changes(packet, advisory=advisory)
        receipt["diff_sha256"] = digest(packet["diff"].encode())
        if problems:
            receipt["verdict"] = "fail"
            receipt["diagnostics"] = problems
        else:
            review_changes(args, packet, receipt)
    except (OSError, ValueError, KeyError, TypeError, AttributeError) as error:
        receipt["diagnostics"] = [str(error)]
    return emit_verdict(receipt)


if __name__ == "__main__":
    run_cli(main)
