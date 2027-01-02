#!/usr/bin/env python3
"""Replay delivery evidence, or additionally run an independent, requirement-based verification."""
import argparse
import json
from pathlib import Path
import re
from xml.etree.ElementTree import ParseError

from design_intake import STATUSES, read_checkpoint, task_directory, validate_checkpoint
from delivery_scope import scope_summary, selected_items
from project_state import project_id
from dev_handoff import (MODES, add_handoff_options, check_handoff_options, handoff_task, load_handoff,
                         rigorous_participants)
from dev_junit import read_results
from dev_scope import add_edit_scope, reviewed_change
from requirement_graph import advisory_ids, decision_fields, require_ready, requirement_counts
from review_dev_change import (check_current_evidence, check_requirement_text, observation_errors,
                               review_participants, validate_changes)
from review_io import digest, distinct_sessions, emit_verdict, has_text_fields, nonempty, read_json, run_cli, unique_keys
from review_safety import validate_safeguards
from review_session import validated_verdict
from verify_dev_coverage import check_delivery_design, prepare_acceptance, summarize_acceptance
from verify_independent import evidence_hashes, run_independent


def fingerprint(value):
    return isinstance(value, str) and re.fullmatch("[0-9a-f]{64}", value)


def _validate_checklist(items):
    if (not isinstance(items, list) or not items
            or any(not has_text_fields(item, "id", "source", "text", "status")
                   or item["status"] not in STATUSES for item in items)
            or len({item["id"] for item in items}) != len(items)):
        raise ValueError("expected a nonempty original checklist with unique IDs and statuses")


def _task_items(current, approved, report):
    if not approved:
        return current["items"]
    if "delivery_scope" in approved:
        items = selected_items(approved, current)
        report.update(scope_summary(approved, current))
        return items
    validate_checkpoint(approved, current, complete=True)
    return current["items"]


def authoritative_items(args, acceptance, report):
    task, approved, current = args.task, None, None
    if args.handoff:
        handoff, _, approved = load_handoff(args.handoff, args.handoff_sha256, args.developer, project=args.project)
        task = handoff_task(handoff, task)
        if "project_context" in approved and "project_context" not in acceptance:
            raise ValueError("capture the post-edit project context for this mapped handoff")
    if task:
        current = read_checkpoint(task_directory(args.project, task))
        if (acceptance.get("task") != task or type(acceptance.get("intake_revision")) is not int
                or acceptance["intake_revision"] != current["revision"]):
            raise ValueError("rerun acceptance against the latest full intake")
        report.update(task=task, intake_revision=current["revision"])
        items = _task_items(current, approved, report)
    elif approved:
        items = approved["requirements"]
    elif args.requirements:
        items = read_json(args.requirements)
    else:
        raise ValueError("provide the original --task, --handoff or a separate full --requirements list")
    if acceptance.get("task") and not task:
        raise ValueError("use the original --task to verify the complete intake")
    _validate_checklist(items)
    require_ready(items, section="delivery_scope" in report)
    if not args.handoff and (args.design or "design_sha256" in acceptance):
        check_delivery_design(acceptance, args.design, items, current)
    return items


def replay_public(args, acceptance, confirmed):
    """Reconstruct every automated result from the original report, map and current sources."""
    if not args.junit or not args.map:
        raise ValueError("provide the original --junit and --map for executable acceptance")
    raw = args.junit.read_bytes()
    if digest(raw) != acceptance.get("junit_sha256") or not fingerprint(acceptance.get("command_sha256")):
        raise ValueError("JUnit report or command fingerprint differs from acceptance")
    replay = {"status": "incomplete", "test_exit_code": acceptance.get("test_exit_code")}
    # record_observations already checked every selected inactive row against the
    # original checklist. Reproduce those rows as well as all required work.
    requested = confirmed | acceptance["requirements"].keys()
    options = argparse.Namespace(**vars(args), snapshot=list(acceptance["snapshot"]),
                                 context=None, requirement=[] if acceptance.get("task") else sorted(requested))
    plan = prepare_acceptance(options, replay)
    results, failed, _ = read_results(raw)
    summarize_acceptance(plan, results, failed, replay)
    if replay["status"] != "passed" or any(acceptance.get(k) != value for k, value in replay.items()):
        raise ValueError("current requirements, mapping, snapshot and JUnit results do not reproduce the receipt")


def _review_receipt(args, packet, packet_sha):
    if not args.review or not nonempty(args.developer):
        raise ValueError("independent review receipt and developer session are required")
    review = read_json(args.review)
    if (review.get("mode") != args.mode or review.get("sha256") != packet_sha
            or review.get("verdict") != "pass" or review.get("diagnostics") != []
            or review.get("developer") != args.developer):
        raise ValueError("expected a passing review of this exact packet, developer and mode")
    if "base_revision" in review or args.edit_scope:
        _, diff = reviewed_change(args, review.get("base_revision"), packet["acceptance"])
    else:
        diff = packet["diff"]
    if digest(diff.encode()) != review.get("diff_sha256"):
        raise ValueError("diff differs from the independent review")
    return review


def _hidden_author(review, handoff, participants, packet):
    held = review.get("hidden", {})
    if (not rigorous_participants(handoff, participants)
            or not distinct_sessions(held.get("author"), *participants)
            or held.get("status") != "passed" or held.get("test_exit_code") != 0
            or not fingerprint(held.get("junit_sha256")) or not fingerprint(held.get("suite_sha256"))
            or not held.get("total") or held.get("passed") != held["total"]
            or held.get("outcomes") != {"passed": held["total"]}
            or not held.get("requirements") or not set(held["requirements"]) <= {r["id"] for r in packet["requirements"]}):
        raise ValueError("Rigorous needs authorized design and passing independent hidden tests")
    return held["author"]


def audit_review(args, packet, packet_sha, handoff):
    if args.mode == "quick":
        if args.review:
            raise ValueError("use the original reviewed mode")
        return {}
    review = _review_receipt(args, packet, packet_sha)
    participants = review_participants(args.developer, handoff)
    roles = {"requirements"}
    if args.mode == "rigorous":
        roles.add("code")
        participants.add(_hidden_author(review, handoff, participants, packet))
    if set(review.get("reviews", {})) != roles:
        raise ValueError("missing independent review role")
    for role, result in review["reviews"].items():
        thread = result.get("review_thread")
        validate_safeguards(result)
        verdict = validated_verdict({k: result.get(k) for k in ("verdict", "diagnostics")})
        if verdict != "pass" or not distinct_sessions(thread, *participants):
            raise ValueError(f"{role}: expected a passing independent session")
        participants.add(thread)
    return {role: result["review_thread"] for role, result in review["reviews"].items()}


def observed_requirement(item, row, design_sha, problems):
    key, state = item["id"], item["status"]
    if state == "confirmed":
        state = row.get("status", "unverified")
        if state != "failed" and list(observation_errors(key, row, design_sha)):
            state = "unverified"
    result = dict(status=state, **decision_fields(item))
    if item["status"] == "confirmed":
        if "tests" in row:
            result["tests"] = row["tests"]
        elif state == "passed":
            if not has_text_fields(row, "action", "expected", "actual", "evidence"):
                problems.append(f"{key}: record action, expected, actual and observation evidence")
            result["observation"] = {k: row.get(k) for k in ("action", "expected", "actual", "evidence")}
    return result


def record_observations(report, packet, items, advisory):
    observed = packet["acceptance"]["requirements"]
    rows = report["requirements"]
    problems = report["diagnostics"]
    for item in items:
        key = item["id"]
        rows[key] = observed_requirement(item, observed.get(key, {}), packet.get("design_sha256"), problems)
        state = rows[key]["status"]
        if state in ("unverified", "pending", "failed") and key not in advisory:
            problems.append(f"{key}: {state}")
    confirmed = {item["id"] for item in items if item["status"] == "confirmed"}
    report["confirmed"] = len(confirmed)
    if advisory:
        report["advisory"] = sorted(advisory)
    report["counts"] = requirement_counts(rows, advisory)
    if not confirmed or {item["id"] for item in packet["requirements"]} != confirmed:
        problems.append("review must cover every confirmed requirement")
    if set(observed) - rows.keys() or any(
        key in observed and key not in confirmed and observed[key]["status"] != row["status"]
        for key, row in rows.items()
    ):
        problems.append("acceptance scope differs from the original checklist")
    return confirmed


def _prepare_packet_diff(args, packet):
    # Automatic modes reconstruct the diff from an independent baseline.
    if args.edit_scope:
        packet["diff"] = ""
    elif "diff" not in packet and args.review:
        if not read_json(args.review).get("base_revision"):
            raise ValueError("missing reviewed diff")
        packet["diff"] = ""


def _checked_edits(args, acceptance, report):
    if "edit_scope" not in acceptance:
        return
    edits = report["edit_scope"] = acceptance["edit_scope"]
    if args.mode == "quick" and args.independent and edits["changed"]:
        # Quick has no review receipt. Bind the verifier's inspection to this exact delta.
        _, diff = reviewed_change(args, None, acceptance)
        if not diff or args.checked_diff != digest(diff.encode("utf-8")):
            raise ValueError("inspect dev_scope.py check --diff and supply the verifier's --checked-diff SHA256")
        report["diff_sha256"] = args.checked_diff


def audit(args, report):
    raw = args.packet.read_bytes()
    packet = json.loads(raw, object_pairs_hook=unique_keys)
    if packet.get("mode") != args.mode:
        raise ValueError("declare the original delivery mode in the packet and --mode")
    acceptance = packet["acceptance"]
    items = authoritative_items(args, acceptance, report)
    report["sha256"] = digest(raw)
    observed = acceptance["requirements"]
    check_requirement_text(packet["requirements"], items, "complete request")
    problems = report["diagnostics"]
    advisory = advisory_ids(items)
    confirmed = record_observations(report, packet, items, advisory)
    _prepare_packet_diff(args, packet)
    problems.extend(validate_changes(packet, advisory=advisory))
    if not acceptance.get("snapshot"):
        problems.append("capture current source, dependencies and test files with --snapshot")
    if problems:
        if report["counts"]["failed"]:
            report["verdict"] = "fail"
        return
    if any("tests" in row for row in observed.values()) or args.junit or args.map or "junit_sha256" in acceptance:
        if acceptance.get("test_exit_code") != 0:
            raise ValueError("expected a successful public test command")
        replay_public(args, acceptance, confirmed)
    handoff, _ = check_current_evidence(args, packet)
    _checked_edits(args, acceptance, report)
    report["reviews"] = audit_review(args, packet, report["sha256"], handoff)
    if args.independent is None:
        report["verdict"] = "pass"
    else:
        report["receipt_verdict"] = "pass"
        run_independent(args, report, packet, items, handoff)


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--project", type=Path, required=True)
    cli.add_argument("--mode", type=str.lower, choices=MODES, required=True)
    cli.add_argument("--packet", type=Path, required=True, help="exact implementation review packet")
    cli.add_argument("--junit", type=Path, help="raw public report saved with --keep-junit")
    cli.add_argument("--map", type=Path, help="same acceptance selector mapping")
    cli.add_argument("--design", type=Path, help="same approved packet if acceptance used --design")
    cli.add_argument("--review", type=Path, help="review_dev_change.py receipt")
    cli.add_argument("--task", help="original intake task UUID")
    cli.add_argument("--requirements", type=Path, help="original full checklist for a standalone task")
    add_edit_scope(cli)
    cli.add_argument("--checked-diff", help="SHA256 of the scoped Quick diff checked by the independent verifier")
    add_handoff_options(cli)
    cli.add_argument("--independent", metavar="SESSION", help="actual verifier session, distinct from all previous roles")
    cli.add_argument("--independent-map", type=Path, help="verifier's source locations, assertions and test files")
    cli.add_argument("--gap-review", type=Path, help="verifier evidence resolving gaps in this regression plan")
    cli.add_argument("--regression-plan", type=Path, help="complete project-map context --stage verify --change output")
    cli.add_argument("command", nargs=argparse.REMAINDER, help="trusted runner after --, with {tests} and {junit}")
    args = cli.parse_args()
    independent = args.independent is not None
    if args.checked_diff and not (independent and args.mode == "quick" and args.edit_scope):
        cli.error("--checked-diff requires Quick independent verification with --edit-scope")
    if args.command[:1] == ["--"]:
        args.command = args.command[1:]
    if not independent and (args.independent_map or args.regression_plan or args.gap_review or args.command):
        cli.error("independent verification options and test command require --independent SESSION")
    # A standalone Quick rerun also needs to identify the developer.
    if not (independent and args.mode == "quick" and not args.handoff and not args.handoff_sha256):
        check_handoff_options(cli, args)
    if args.requirements and (args.task or args.handoff):
        cli.error("use --requirements only without --task or --handoff")
    report = dict(verdict="blocked", mode=args.mode, requirements={}, diagnostics=[], project_id=project_id(args.project),
                  verification="independent" if independent else "replay", rerun=False)
    try:
        if independent:
            report["evidence_sha256"] = evidence_hashes(args)
        audit(args, report)
    except (OSError, ValueError, LookupError, TypeError, AttributeError, RuntimeError, ParseError) as error:
        report["diagnostics"].append(str(error))
    passed = independent and report["rerun"] and report["verdict"] == "pass" and not report["diagnostics"]
    report["scope_verified"] = "delivery_scope" in report and passed
    report["delivery_verified"] = "delivery_scope" not in report and passed
    return emit_verdict(report)


if __name__ == "__main__":
    run_cli(main)
