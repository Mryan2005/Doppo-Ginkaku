#!/usr/bin/env python3
"""Prepare matched workspaces and score implementations against the same external tests."""
import argparse
import json
from pathlib import Path
import shutil
import subprocess
import sys
from xml.etree.ElementTree import ParseError

from eval_benchmark import benchmark
from eval_metrics import paired
from eval_protocol import PLUGIN as PLUGIN, conditions, execute, load, prompt_bytes, signature, suite_spec, tree_hash
from review_io import nonempty


ARMS = ("baseline", "framework")


def jobs(cases, trials):
    for trial in range(1, trials + 1):
        for index, case in enumerate(cases):
            pair = f"{case['id']}/{trial}"
            for arm in (ARMS if (trial + index) % 2 else ARMS[::-1]):
                yield case, pair, arm, f"{pair}/{arm}"


def prepare(args):
    if not nonempty(args.model) or not nonempty(args.budget) or args.trials < 1:
        raise ValueError("pin a model, a common budget and at least one trial")
    plan = dict(conditions(args), model=args.model, budget=args.budget, trials=args.trials)
    cases = suite_spec(args.suite)
    args.run.mkdir(mode=0o700, parents=True, exist_ok=False)
    sessions = {}
    for case, _, _, job in jobs(cases, args.trials):
        shutil.copytree(args.suite / case["id"] / "starter", args.run / "work" / job)
        sessions[job] = dict(session="", model="", budget="", framework=None)
    for name, value in (("plan", plan), ("sessions", sessions)):
        (args.run / f"{name}.json").write_text(json.dumps(value, indent=2), encoding="utf-8")
    for case in cases:
        (args.run / f"{case['id']}.txt").write_bytes(prompt_bytes(case))
    return dict(status="prepared", expected=signature(plan), jobs=list(sessions), **plan)


def validate_sessions(plan, sessions, schedule):
    if set(sessions) != {job for _, _, _, job in schedule}:
        raise ValueError("missing or unexpected evaluation sessions")
    seen = set()
    for _, _, arm, job in schedule:
        row = sessions[job]
        session = row["session"]
        if not nonempty(session) or session.strip() in seen:
            raise ValueError(f"{job}: need a different fresh session per attempt")
        seen.add(session.strip())
        if (row["framework"] is not (arm == "framework") or row["model"] != plan["model"]
                or row["budget"] != plan["budget"]):
            raise ValueError(f"{job}: model, budget or plugin activation does not match the plan")


def _score_submissions(args, plan, sessions, schedule):
    submissions = {job: tree_hash(args.run / "work" / job) for _, _, _, job in schedule}
    results = {}
    for case, pair, arm, job in schedule:
        result = execute(args, case, job)
        result["session"] = sessions[job]["session"]
        results.setdefault(pair, {})[arm] = result
    if any(tree_hash(args.run / "work" / job) != submitted for job, submitted in submissions.items()):
        raise ValueError("submitted implementations changed between scoring runs")
    if not conditions(args).items() <= plan.items() or sessions != load(args.run / "sessions.json"):
        raise ValueError("evaluation conditions changed while scoring")
    return results


def score(args):
    plan = load(args.run / "plan.json")
    if signature(plan) != args.expected or not conditions(args).items() <= plan.items():
        raise ValueError("plan, test command, suite or plugin changed; prepare a fresh evaluation")
    cases = suite_spec(args.suite)
    if any((args.run / f"{case['id']}.txt").read_bytes() != prompt_bytes(case) for case in cases):
        raise ValueError("the common task prompt changed; start a fresh evaluation")
    schedule = list(jobs(cases, plan["trials"]))
    sessions = load(args.run / "sessions.json")
    validate_sessions(plan, sessions, schedule)
    results = _score_submissions(args, plan, sessions, schedule)
    return dict(status="scored", **plan, cases=len(cases), pairs=results,
                tasks=paired((row["baseline"]["passed"], row["framework"]["passed"]) for row in results.values()),
                requirements=paired((passed, row["framework"]["requirements"][key]) for row in results.values()
                                    for key, passed in row["baseline"]["requirements"].items()))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    actions = parser.add_subparsers(dest="action", required=True)
    start = actions.add_parser("prepare")
    start.add_argument("--model", required=True)
    start.add_argument("--budget", required=True, help="same reasoning effort, tools and time limit for all arms")
    start.add_argument("--trials", type=int, default=1)
    start.add_argument("--benchmark", action="store_true", help="prepare four pinned arms, with at least two trials")
    submit = actions.add_parser("submit", help="freeze each benchmark delivery before any rework")
    submit.add_argument("--run", type=Path, required=True)
    submit.add_argument("--expected", required=True)
    submit.add_argument("--job", required=True)
    submit.add_argument("--claim", required=True, choices=("yes", "no", "unknown"))
    finish = actions.add_parser("score")
    finish.add_argument("--expected", required=True, help="plan fingerprint retained outside the workspaces")
    for action in (start, finish):
        action.add_argument("--suite", type=Path, required=True)
        action.add_argument("--run", type=Path, required=True)
        action.add_argument("--pstack", type=Path, help="frozen pstack adaptation directory")
        action.add_argument("--previous", type=Path, help="previous release's Framework plugin directory")
        action.add_argument("command", nargs=argparse.REMAINDER)
    args = parser.parse_args()
    if args.action != "submit" and args.command[:1] == ["--"]:
        args.command = args.command[1:]
    try:
        args.run = args.run.resolve()
        if args.action != "submit":
            args.suite = args.suite.resolve()
        if (args.action == "submit" or args.pstack or args.previous or getattr(args, "benchmark", False)
                or (args.action == "score" and "arms" in load(args.run / "plan.json"))):
            result = benchmark(args)
        else:
            result = prepare(args) if args.action == "prepare" else score(args)
    except (OSError, ValueError, KeyError, TypeError, AttributeError, ParseError, subprocess.TimeoutExpired) as exc:
        print(json.dumps(dict(status="incomplete", diagnostic=str(exc)), ensure_ascii=False))
        return 2
    print(json.dumps(result, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.exit(main())
