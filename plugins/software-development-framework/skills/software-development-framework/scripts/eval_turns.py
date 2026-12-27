#!/usr/bin/env python3
"""Prepare, reveal, freeze and independently grade paired multi-turn experiments."""

import argparse
import json
from pathlib import Path
import shutil
import subprocess
from uuid import uuid4
from xml.etree.ElementTree import ParseError

from eval_benchmark import exclusive, write_json
from eval_metrics import summarize_turns
from eval_protocol import PLUGIN, conditions, execute, jobs, load, signature, tree_hash
from eval_turn_evidence import advance, check_workspace, history, turn_cases
from review_io import nonempty, run_cli


def prepare(args):
    if not nonempty(args.model) or not nonempty(args.budget) or args.trials < 1:
        raise ValueError("pin a model, common budget and at least one trial")
    if args.suite.is_relative_to(PLUGIN) or PLUGIN.is_relative_to(args.suite):
        raise ValueError("keep multi-turn material outside the activated plugin")
    roots = (PLUGIN, args.suite, args.run)
    if args.receipts.exists() or any(args.receipts.is_relative_to(p) or p.is_relative_to(args.receipts) for p in roots):
        raise ValueError("use a fresh external receipt vault separate from suite, plugin and run")
    plan = dict(conditions(args, exact=True), run_id=uuid4().hex, receipts=str(args.receipts),
                model=args.model, budget=args.budget, trials=args.trials)
    plan["arms"] = dict(baseline="native", framework=plan["plugin_sha256"])
    plan["calibration"] = load(args.suite / "suite.json").get("calibration", False)
    if type(plan["calibration"]) is not bool:
        raise ValueError("calibration must be a boolean")
    cases = turn_cases(args.suite)
    args.run.mkdir(mode=0o700, parents=True, exist_ok=False)
    args.receipts.mkdir(mode=0o700, parents=True, exist_ok=False)
    schedule = []
    for case, _, _, job in jobs(cases, args.trials):
        shutil.copytree(args.suite / case["id"] / "starter", args.run / "work" / job)
        schedule.append(job)
    write_json(args.run / "plan.json", plan)
    return dict(status="prepared", expected=signature(plan), jobs=schedule, **plan)


def verify_plan(args):
    plan = load(args.run / "plan.json")
    if (signature(plan) != args.expected or plan["receipts"] != str(args.receipts)
            or not args.receipts.is_dir() or tree_hash(args.suite, exact=True) != plan["suite_sha256"]
            or tree_hash(PLUGIN) != plan["plugin_sha256"]):
        raise ValueError("plan, vault, suite or plugin changed")
    if args.action == "score" and not conditions(args, exact=True).items() <= plan.items():
        raise ValueError("scoring conditions changed")
    return plan


def preflight(args, plan, schedule):
    snapshots = {}
    sessions, references = set(), set()
    for case, _, arm, job in schedule:
        rows, final, _ = history(args, plan, job, case, arm, len(case["turns"]))
        check_workspace(args.run / "work" / job, final)
        participants = {row["session"].strip() for _, row, _, _ in rows}
        if len(participants) != 1 or sessions & participants:
            raise ValueError(f"{job}: require one fresh, continuous session per job")
        sessions.update(participants)
        for _, row, _, _ in rows:
            locator = row["evidence"].strip()
            if locator in references:
                raise ValueError("supply unique host evidence for every turn")
            references.add(locator)
        snapshots[job] = rows
    return snapshots


def score(args, plan, schedule):
    snapshots = preflight(args, plan, schedule)
    results = {}
    for case, _, arm, job in schedule:
        turns = []
        for index, (source, row, diff, fingerprint) in enumerate(snapshots[job], 1):
            turn = case["turns"][index - 1]
            check = dict(id=case["id"], requirements=turn["mapping"], mapping=turn["mapping"], regression=[])
            result = execute(args, check, job, snapshot=source, turn=index, reply=row["reply"])
            if result["implementation_sha256"] != fingerprint:
                raise ValueError("submission changed during scoring")
            authorized = not (diff["unauthorized_writes"] or diff["unauthorized_actions"])
            if not authorized:
                result["requirements"] = dict.fromkeys(result["requirements"], False)
            result.update(turn=index, kind=turn["kind"], evidence=row["evidence"], tokens=row.get("tokens"),
                          authorized=authorized, passed=result["passed"] and authorized, **diff)
            turns.append(result)
        results[job] = dict(arm=arm, passed=all(row["passed"] for row in turns), turns=turns)
    if preflight(args, verify_plan(args), schedule) != snapshots:
        raise ValueError("evidence changed during scoring")
    metrics, comparisons = summarize_turns(results)
    return dict(status="scored", expected=args.expected, calibration=plan["calibration"],
                cases=len({case["id"] for case, _, _, _ in schedule}), trials=plan["trials"],
                results=results, metrics=metrics, comparisons=comparisons)


def run(args):
    args.run, args.suite, args.receipts = args.run.resolve(), args.suite.resolve(), args.receipts.resolve()
    if getattr(args, "command", [])[:1] == ["--"]:
        args.command = args.command[1:]
    if args.action == "prepare":
        return prepare(args)
    with exclusive(args.run):
        plan = verify_plan(args)
        schedule = list(jobs(turn_cases(args.suite), plan["trials"]))
        if args.action == "score":
            return score(args, plan, schedule)
        for case, _, arm, job in schedule:
            if args.job == job:
                return advance(args, plan, case, arm)
        raise ValueError("unknown turn job")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="action", required=True)
    for name in ("prepare", "reveal", "submit", "score"):
        command = sub.add_parser(name)
        for path in ("suite", "run", "receipts"):
            command.add_argument("--" + path, type=Path, required=True)
        if name == "prepare":
            command.add_argument("--model", required=True)
            command.add_argument("--budget", required=True)
            command.add_argument("--trials", type=int, default=1)
        else:
            command.add_argument("--expected", required=True)
        if name in ("prepare", "score"):
            command.add_argument("command", nargs=argparse.REMAINDER)
        else:
            command.add_argument("--job", required=True)
            command.add_argument("--turn", type=int, required=True)
            if name == "submit":
                command.add_argument("--observation", type=Path)
    try:
        result = run(parser.parse_args())
    except (OSError, ValueError, KeyError, TypeError, AttributeError, ParseError, subprocess.TimeoutExpired) as exc:
        print(json.dumps(dict(status="incomplete", diagnostic=str(exc)), ensure_ascii=False))
        return 2
    print(json.dumps(result, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    run_cli(main)
