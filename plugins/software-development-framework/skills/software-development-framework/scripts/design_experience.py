#!/usr/bin/env python3
"""Recall project-local design outcomes and rank alternatives without changing the model."""

import argparse
import json
from pathlib import Path
import sqlite3
import sys

from project_state import read_state, replace_state, state_path


REWARD = {"accepted": 1, "rejected": -1, "passed": 1, "failed": -1}
MAX_RECORDS = 128
NEIGHBORS = 8
MAX_RESULTS = 3


def label(value, field, limit=80, *, fold=False):
    if fold and isinstance(value, str):
        value = value.casefold()
    if not isinstance(value, str) or not value.strip() or len(value) > limit or not value.isprintable():
        raise ValueError(f"{field} must be a nonempty single line of up to {limit} characters")
    return value.strip()


def labels(values, field):
    if not isinstance(values, list) or not 1 <= len(values) <= 12:
        raise ValueError(f"{field} must contain 1 to 12 short strings")
    return list(dict.fromkeys(label(item, field, fold=True) for item in values))


def check_record(data):
    if not isinstance(data, dict) or set(data) != {"id", "tags", "choice", "outcome", "evidence"}:
        raise ValueError("feedback requires only id, tags, choice, outcome and evidence")
    outcome = label(data["outcome"], "outcome")
    if outcome not in REWARD:
        raise ValueError("outcome must be accepted, rejected, passed or failed")
    return {
        "id": label(data["id"], "id", 120), "tags": labels(data["tags"], "tags"),
        "choice": label(data["choice"], "choice", fold=True), "outcome": outcome,
        "evidence": label(data["evidence"], "evidence", 160),
    }


def neighbors(history, tags):
    """Prefer recent observations on equal tag-set similarity."""
    current = set(tags)
    matches = []
    for event in reversed(history):
        previous = set(event["tags"])
        similarity = len(current & previous) / len(current | previous)
        if similarity >= 1 / 3:
            matches.append((similarity, event))
    matches.sort(key=lambda pair: -pair[0])
    return [event for _, event in matches[:NEIGHBORS]]


def mean_return(events):
    return sum(REWARD[event["outcome"]] for event in events) / len(events) if events else 0


def rank(history, request):
    if not isinstance(request, dict) or "tags" not in request or request.keys() - {"tags", "candidates"}:
        raise ValueError("rank needs tags and optionally candidates")
    matches = neighbors(history, labels(request["tags"], "tags"))
    baseline = mean_return(matches)
    if "candidates" in request:
        choices = labels(request["candidates"], "candidates")
    else:
        choices = list(dict.fromkeys(event["choice"] for event in matches))
    results = []
    for choice in choices:
        observations = [item for item in matches if item["choice"] == choice]
        # Keep one example of each sign, so conflicting evidence survives summarization.
        examples = {}
        for event in observations:
            examples.setdefault(REWARD[event["outcome"]], {
                key: event[key] for key in ("id", "outcome", "evidence")
            })
        value = mean_return(observations)
        results.append({
            "choice": choice, "samples": len(observations), "value": value,
            "advantage": value - baseline, "examples": list(examples.values()),
        })
    results.sort(key=lambda row: -row["advantage"])
    return {"matches": len(matches), "baseline": baseline, "results": results[:MAX_RESULTS]}


def update(history, args):
    if args.command == "clear":
        return []
    if args.command == "forget":
        remaining = [event for event in history if event["id"] != args.id]
        if len(remaining) == len(history):
            raise ValueError("unknown feedback ID")
        return remaining
    record = check_record(json.loads(sys.stdin.buffer.read().decode("utf-8-sig")))
    if record in history:
        return history
    others = [event for event in history if event["id"] != record["id"]]
    return (others + [record])[-MAX_RECORDS:]


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--project", type=Path, required=True)
    cli.add_argument("--scope", choices=("theme", "design"), required=True)
    commands = cli.add_subparsers(dest="command", required=True)
    commands.add_parser("rank", help="read tags and optional eligible candidates from stdin")
    commands.add_parser("list", help="inspect feedback in this project and scope, newest first")
    for name in ("record", "forget", "clear"):
        action = commands.add_parser(name)
        action.add_argument("revision", type=int, help="current revision from rank")
        if name == "forget":
            action.add_argument("id")
    args = cli.parse_args()
    try:
        path = state_path(args.project)
        key = "experience." + args.scope
        revision, data = read_state(path, key)
        history = [check_record(item) for item in data] if data is not None else []
        if args.command == "rank":
            result = rank(history, json.loads(sys.stdin.buffer.read().decode("utf-8-sig")))
        elif args.command == "list":
            result = {"records": history[::-1]}
        else:
            if revision != args.revision:
                raise ValueError("stale revision: rank again before updating feedback")
            changed = update(history, args)
            if changed != history:
                revision = replace_state(path, key, revision, changed)
            result = {"count": len(changed)}
        print(json.dumps({"revision": revision, **result}, ensure_ascii=False))
    except (OSError, ValueError, TypeError, sqlite3.Error) as error:
        print(str(error), file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")
    sys.exit(main())
