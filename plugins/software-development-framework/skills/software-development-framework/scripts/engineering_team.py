#!/usr/bin/env python3
"""Assign the active roles to independent host sessions and check their separation."""
import argparse
import json
import os
from pathlib import Path
import sys

from dev_snapshot import project_relative_file
from review_io import distinct_sessions, nonempty, read_json, read_source, unique_keys
from token_usage import measured_range, selected_model


PROFILES = {
    "coordination": "coordination", "requirements": "requirements", "architecture": "architecture",
    "design": "design", "development": "implementation", "testing": "dev-hidden-tester",
    "review": "dev-requirements-reviewer", "code_review": "dev-code-reviewer",
    "syntax": "syntax-compliance-reviewer", "logic": "logic-compliance-reviewer", "acceptance": "acceptance",
}
GROUPS = {
    "quick": [("development",), ("acceptance",)],
    "standard": [("coordination", "requirements", "architecture", "design"),
                 ("development",), ("review",), ("acceptance",)],
    "rigorous": [(role,) for role in ("coordination", "requirements", "architecture", "design", "syntax",
                                      "logic", "testing", "development", "review", "code_review", "acceptance")],
}
LOADS = {"less": ("Less Token", "high", "single_pass"), "more": ("More Token", "xhigh", "same_session_batches")}
TEST_POLICIES = {"less": ("direct", "Defer optional tests beyond direct dependencies"),
                 "more": ("via-caller", "Defer optional tests beyond one caller")}
LEVELS = ("low", "medium", "high", "unknown")
PAIRS = {"design-reviews": ("syntax", "logic"), "change-reviews": ("review", "code_review")}


def schedule(mode):
    return [{role: f"agents/{PROFILES[role]}.toml" for role in group} for group in GROUPS[mode]]


def _check_verification_sessions(mode, sessions, verification):
    if (verification.get("mode") != mode or verification.get("verification") != "independent"
            or verification.get("verifier") != sessions["acceptance"]
            or verification.get("developer") != sessions["development"]):
        raise ValueError("verification does not identify the assigned developer and verifier")
    for role in ("design", "syntax", "logic"):
        if mode == "rigorous" and verification.get("design_sessions", {}).get(role) != sessions[role]:
            raise ValueError(f"handoff differs from assigned {role}")
    if mode == "rigorous" and verification.get("test_author") != sessions["testing"]:
        raise ValueError("hidden suite differs from assigned author")
    for role, key in (("review", "requirements"), ("code_review", "code")):
        if role in sessions and verification.get("reviews", {}).get(key) != sessions[role]:
            raise ValueError(f"review receipt differs from assigned {role}")


def check_sessions(mode, sessions, verification=None):
    group = {role: index for index, roles in enumerate(GROUPS[mode]) for role in roles}
    if not isinstance(sessions, dict) or sessions.keys() != group.keys():
        raise ValueError("supply an actual host session ID for every planned role")
    assigned = {}
    for role, session in sessions.items():
        if not nonempty(session) or session != session.strip() or assigned.setdefault(session, group[role]) != group[role]:
            raise ValueError(f"{role} needs a separate host session")
    if verification is not None:
        _check_verification_sessions(mode, sessions, verification)
    return len(assigned)


def _check_batch_sessions(owners, task, sessions):
    active = [owner for owner in owners.values() if owner is not None]
    if not distinct_sessions(*active):
        raise ValueError("every assigned task needs a separate developer session")
    if sessions is None:
        return
    if sessions["development"] != owners[task]:
        raise ValueError("assigned developer differs from --owners")
    if set(active).intersection(session for role, session in sessions.items() if role != "development"):
        raise ValueError("other roles need sessions separate from all developers in this batch")


def development_assignment(task, path, sessions):
    """Check the whole batch, exposing only this task's start/resume decision."""
    if task is None or path is None:
        raise ValueError("supply --task and --owners together")
    owners = read_json(path)
    if (not isinstance(owners, dict) or task not in owners
            or any(not nonempty(key) or key != key.strip() for key in owners)):
        raise ValueError("expected a task-to-session map including --task")
    _check_batch_sessions(owners, task, sessions)
    return dict(task=task, action="resume" if owners[task] else "start")


def context_load(source):
    try:
        report = json.loads(read_source(source), object_pairs_hook=unique_keys)
    except (OSError, ValueError) as error:
        raise ValueError("cannot read --context as a JSON report with unique keys") from error
    estimate = report.get("tokenEstimate") if isinstance(report, dict) else None
    if not isinstance(estimate, dict) or estimate.get("level") not in ("low", "high"):
        raise ValueError("expected top-level tokenEstimate with level low or high")
    provisional = estimate.get("provisional", False)
    if not isinstance(provisional, bool):
        raise ValueError("tokenEstimate.provisional must be a boolean")
    if provisional and estimate["level"] == "low":
        raise ValueError("a provisional tokenEstimate needs high until the scope is known")
    return ("less" if estimate["level"] == "low" else "more"), provisional, report


def regression_candidates(report):
    """Return visible files and the reason they cannot yet be used as a complete list."""
    regression = report.get("regression", {})
    if not regression:
        return set(), "Missing regression candidates. Supply change context"
    if not isinstance(regression, dict) or not isinstance(regression.get("tests", []), list):
        raise ValueError("expected regression with a list of test files")
    tests = regression.get("tests", [])
    candidates = {project_relative_file(name).as_posix() for name in tests}
    changed = regression.get("changed")
    if regression.get("scope") != "static":
        # Older maps could substitute every Python test for a single unresolved import.
        edited = candidates.intersection(changed) if isinstance(changed, list) and all(map(nonempty, changed)) else set()
        return edited, "Re-export affected tests with the current project-map before expanding the selection"
    if (regression.get("truncated") is not False or regression.get("total") != len(candidates)
            or len(tests) != len(candidates)):
        return candidates, "Incomplete candidates. Re-export with --test-limit at least regression.total before running"
    if (not isinstance(changed, list) or not changed or not all(map(nonempty, changed)) or not candidates
            or report["tokenEstimate"].get("provisional") is not False or report.get("gap") or report.get("scanWarnings")
            or regression.get("gapCount") != 0 or regression.get("gaps")):
        return candidates, "Check unresolved dependencies and add only affected tests"
    return candidates, None


def _test_selection(args, load, report):
    """Plan development checks without changing the independent verification scope."""
    required = {project_relative_file(name).as_posix() for name in args.required_test}
    # Preserve the old heuristic only for callers that supplied neither dimension.
    risk = getattr(args, "risk", None) or ("unknown" if getattr(args, "complexity", None) else None)
    policy, reason = TEST_POLICIES[{"low": "less", "medium": "more"}.get(risk, load)]
    keep_affected = args.full_tests or args.mode == "rigorous" or args.verification or risk in ("high", "unknown")
    if args.token_load and not keep_affected:
        return dict(policy=policy, reason="Strategy only. Supply dev change context before deferring tests",
                    complete=False, selected=sorted(required), deferred=[])
    candidates, gap = regression_candidates(report)

    def full(message):
        selected = sorted(candidates | required)
        return dict(policy="full", reason=message, complete=gap is None, selected=selected, deferred=[])

    if gap:
        return full(gap)
    if keep_affected or report.get("stage") != "dev":
        return full("Keep all affected tests and required checks")
    scope = report.get("devTestScope")
    if (not isinstance(scope, dict) or scope.keys() != candidates or "direct" not in scope.values()
            or any(tier not in ("direct", "via-caller", "indirect") for tier in scope.values())):
        return full("Missing direct tests or incomplete dependency evidence")
    keep = required | candidates.intersection(report["regression"]["changed"])
    keep.update(test for test in candidates if scope[test] == "direct")
    # Keep selected backward-compatible. Only optional caller checks can wait for a stable batch.
    later = {test for test in candidates - keep if scope[test] == policy}
    selected = keep | later
    return dict(policy=policy, reason=reason, complete=True, selected=sorted(selected),
                afterBatch=sorted(later), deferred=sorted(candidates - selected))


def dev_test_plan(args, load, report):
    """Suggest where to look before adding a regression, without narrowing execution."""
    tests = _test_selection(args, load, report)
    tests["scope"] = "affected"  # The legacy "full" policy disables deferral within this scope.
    if args.verification or (report and report.get("stage") != "dev"):
        return tests
    tests["scripts"] = {"defaultNewFiles": 0}
    path = report.get("devTestReuse")
    scope = report.get("devTestScope")
    if (tests["complete"] and report["regression"]["scope"] == "static"
            and isinstance(scope, dict) and scope.keys() == set(report["regression"]["tests"])
            and path in tests["selected"] and scope.get(path) == "direct"):
        tests["scripts"]["inspectFirst"] = path
    return tests


def execution_steps(mode, sessions, parallel, development=None):
    if parallel and mode != "rigorous":
        raise ValueError("--parallel-confirmed requires rigorous mode")
    together = {PAIRS[name] for name in parallel}
    seen, steps = set(), []
    for index, roles in enumerate(GROUPS[mode], 1):
        for role in roles:
            slot = sessions[role] if sessions else index
            action = "reuse" if slot in seen else ("resume" if sessions else "start")
            if role == "development" and development:
                action = development["action"]
            seen.add(slot)
            if not steps or (steps[-1][0]["role"], role) not in together:
                steps.append([])
            steps[-1].append(dict(role=role, group=index, action=action))
    return steps


def _attach_range(args, plan):
    if os.environ.get("SDF_ISOLATED_REVIEW") == "1":
        raise ValueError("isolated review cannot access --usage")
    try:
        usage = read_json(args.usage)
    except (OSError, ValueError) as error:
        raise ValueError("cannot read --usage as JSON with unique keys") from error
    measured = measured_range(usage, mode=args.mode, effort=plan["reasoning_effort"],
                              workload=args.workload, model=args.model, project=args.project)
    if measured is not None and not plan["provisional"] and plan.get("model", args.model) == args.model:
        plan["measuredRange"] = measured


def _dimensions(args):
    dimensions = {}
    risk, complexity = getattr(args, "risk", None), getattr(args, "complexity", None)
    if risk or complexity:
        dimensions = dict(risk=risk or "unknown", complexity=complexity or "unknown")
    return dimensions


def execution_plans(args, sessions, development=None):
    dimensions = _dimensions(args)
    history = (args.usage, args.model, args.workload, args.project)
    if any(value is not None for value in history) and not all(history):
        raise ValueError("supply --usage, --model, --workload and --project together")
    if args.context is None and not args.token_load:
        if args.usage or args.parallel_confirmed or args.required_test or args.full_tests:
            raise ValueError("planning needs --context or --token-load")
        return dimensions
    load, provisional, report = context_load(args.context) if args.context is not None else (args.token_load, False, {})
    label, effort, batching = LOADS[load]
    if dimensions:
        effort = "high" if dimensions["complexity"] in ("low", "medium") else "xhigh"
    plan = dict(label=label, reasoning_effort=effort, provisional=provisional, batching=batching,
                steps=execution_steps(args.mode, sessions, args.parallel_confirmed, development))
    if dimensions or "SDF_MODEL" in os.environ:
        plan["model"] = selected_model()
    if args.usage:
        _attach_range(args, plan)
    return dict(**dimensions, tokenPlan=plan, testPlan=dev_test_plan(args, load, report))


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--mode", type=str.lower, required=True, choices=tuple(GROUPS))
    cli.add_argument("--task", help="plan this task without interrupting other tasks in --owners")
    cli.add_argument("--owners", type=Path, help="read-only JSON map of task IDs to current developer sessions, "
                     "with null for a new task needing a separate agent")
    cli.add_argument("--sessions", type=Path, help="role-to-session JSON from the host")
    cli.add_argument("--verification", type=Path, help="cross-check the independent /verify output")
    load = cli.add_mutually_exclusive_group()
    load.add_argument("--context", metavar="FILE", help="read project-map tokenEstimate from a JSON file or - for stdin")
    load.add_argument("--token-load", choices=LOADS, help="supply a qualitative estimate directly")
    cli.add_argument("--risk", choices=LEVELS, help="determine development test scope independently of token load")
    cli.add_argument("--complexity", choices=LEVELS, help="determine reasoning effort independently of token load")
    cli.add_argument("--required-test", action="append", default=[], metavar="PATH",
                     help="always include this project-relative test file, repeatable")
    cli.add_argument("--full-tests", action="store_true", help="keep every affected test without deferral")
    cli.add_argument("--parallel-confirmed", action="append", choices=PAIRS, default=[],
                     help="confirm independence and token savings for a rigorous review pair within one task only")
    cli.add_argument("--usage", type=Path, help="explicit measured usage JSON for comparable runs")
    cli.add_argument("--model")
    cli.add_argument("--workload")
    cli.add_argument("--project", type=Path)
    args = cli.parse_args()
    result = dict(mode=args.mode, groups=schedule(args.mode))
    if args.verification and not args.sessions:
        cli.error("--verification needs --sessions")
    try:
        ids = None
        if args.sessions:
            ids = read_json(args.sessions)
            verification = read_json(args.verification) if args.verification else None
            if args.verification and not isinstance(verification, dict):
                raise ValueError("expected independent verification report")
            if args.task is not None and verification and verification.get("task") not in (None, args.task):
                raise ValueError("verification identifies a different task")
            result["distinct_sessions"] = check_sessions(args.mode, ids, verification)
        if args.task is not None or args.owners is not None:
            result["development"] = development_assignment(args.task, args.owners, ids)
        result.update(execution_plans(args, ids, result.get("development")))
    except (OSError, ValueError, AttributeError) as error:
        print(error, file=sys.stderr)
        return 1
    # This result concerns role assignment only. It must not double as a delivery verdict.
    print(json.dumps(result))
    return 0


if __name__ == "__main__":
    sys.exit(main())
