#!/usr/bin/env python3
"""Recall project-local development outcomes and compare eligible alternatives."""

import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import sqlite3
import sys

from experience_records import FIELDS, REWARD, check_record, constraints, label, labels, status
from project_state import read_state, replace_state, state_path
from review_io import digest, unique_keys


MAX_RECORDS = 128
NEIGHBORS = 8
MAX_RESULTS = 3
STAGES = {
    "wish": ("requirements", "tokens"),
    "design": ("design", "architecture", "requirements", "testing", "tokens"),
    "theme": ("theme", "tokens"),
    "dev": ("coding", "architecture", "testing", "performance", "tokens"),
    "debug": ("debugging", "coding", "testing", "tokens"),
    "test": ("testing", "requirements", "debugging", "tokens"),
    "performance": ("performance", "coding", "tokens"),
}


def query(request, *, ranking=False):
    fields = {"tags", "context"}
    allowed = fields | {"candidates"} if ranking else fields
    if not isinstance(request, dict) or not fields <= request.keys() <= allowed:
        raise ValueError("provide tags and context, with optional candidates only for rank")
    return labels(request["tags"], "tags"), constraints(request["context"], "context")


def similarity(tags, event):
    previous = set(event["tags"])
    return len(tags & previous) / len(tags | previous)


def neighbors(history, tags, context, now):
    """Filter eligibility before selecting the nearest observations, newest on ties."""
    current = set(tags)
    matches = []
    for event in reversed(history):
        if status(event, now) != "active" or not event["applies_to"].items() <= context.items():
            continue
        score = similarity(current, event)
        if score >= 1 / 3:
            matches.append((score, event))
    matches.sort(key=lambda pair: -pair[0])
    return [event for _, event in matches[:NEIGHBORS]]


def mean_return(events):
    return sum(REWARD[event["outcome"]] for event in events) / len(events) if events else 0


def example(event):
    return {k: v for k, v in event.items() if k not in ("tags", "choice")}


def rank(history, request, *, now=None):
    tags, context = query(request, ranking=True)
    matches = neighbors(history, tags, context, now or datetime.now(timezone.utc))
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
            examples.setdefault(REWARD[event["outcome"]], example(event))
        value = mean_return(observations)
        results.append({
            "choice": choice, "samples": len(observations), "value": value,
            "advantage": value - baseline, "examples": list(examples.values()),
        })
    results.sort(key=lambda row: -row["advantage"])
    return {"matches": len(matches), "baseline": baseline, "results": results[:MAX_RESULTS]}


def load_history(path, scope):
    revision, data = read_state(path, "experience." + scope)
    # Older documents store a plain list. Retain no payload for evicted inactive IDs.
    retired = set()
    if isinstance(data, dict):
        if set(data) != {"records", "retired"} or not isinstance(data["retired"], list):
            raise ValueError("invalid experience document")
        retired = set(data["retired"])
        data = data["records"]
    history = [check_record(item, scope, stored=True) for item in data] if data is not None else []
    return revision, history, retired


def recall(path, stage, request, now):
    """One observation per relevant scope. Do not compare rewards across scopes."""
    tags, context = query(request)
    revisions, best = {}, []
    for scope in STAGES[stage]:
        revisions[scope], history, _ = load_history(path, scope)
        matches = neighbors(history, tags, context, now)
        if matches:
            best.append({"scope": scope, **matches[0]})
    best.sort(key=lambda item: -similarity(set(tags), item))
    return {"revisions": revisions, "observations": best[:MAX_RESULTS]}


def id_digest(identifier):
    return digest(identifier.encode("utf-8"))


def update(history, retired, args, now, data):
    if args.command == "clear":
        return [], set()
    if args.command in ("forget", "invalidate"):
        updated = list(history)
        for index, event in enumerate(history):
            if event["id"] == args.id:
                if args.command == "forget":
                    del updated[index]
                else:
                    updated[index] = {**event, "invalidated": label(args.reason, "invalidation reason", 160)}
                return updated, retired
        if args.command == "forget" and id_digest(args.id) in retired:
            return history, retired - {id_digest(args.id)}
        raise ValueError("unknown feedback ID")

    record = check_record(data, args.scope)
    if record in history:
        return history, retired
    identifier = record["id"]
    inactive = ("expired", "invalidated")
    if id_digest(identifier) in retired or any(
            event["id"] == identifier and status(event, now) in inactive for event in history):
        raise ValueError("inactive feedback cannot be replaced; use a new ID for fresh evidence")
    updated = [event for event in history if event["id"] != identifier] + [record]
    evicted = {id_digest(item["id"]) for item in updated[:-MAX_RECORDS] if status(item, now) in inactive}
    return updated[-MAX_RECORDS:], retired | evicted


def execute(args):
    path = state_path(args.project)
    data = None
    if args.command in ("rank", "recall", "record"):
        data = json.loads(sys.stdin.buffer.read().decode("utf-8-sig"), object_pairs_hook=unique_keys)
    if args.command == "recall":
        return recall(path, args.stage, data, datetime.now(timezone.utc))
    revision, history, retired = load_history(path, args.scope)
    now = datetime.now(timezone.utc)
    if args.command == "rank":
        result = rank(history, data, now=now)
    elif args.command == "list":
        result = {"records": [{**item, "status": status(item, now)} for item in reversed(history)]}
        if retired:
            result["retired_count"] = len(retired)
    else:
        if revision != args.revision:
            raise ValueError("stale revision: read the latest revision before updating feedback")
        changed, blocked = update(history, retired, args, now, data)
        if changed != history or blocked != retired:
            document = {"records": changed, "retired": sorted(blocked)} if blocked else changed
            revision = replace_state(path, "experience." + args.scope, revision, document)
        result = {"count": len(changed)}
    return {"revision": revision, **result}


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--project", type=Path, required=True)
    cli.add_argument("--scope", choices=tuple(FIELDS), help="required except for stage recall")
    commands = cli.add_subparsers(dest="command", required=True)
    commands.add_parser("recall", help="read tags and context for one stage").add_argument("stage", choices=STAGES)
    commands.add_parser("rank", help="read tags, context and optional eligible candidates from stdin")
    commands.add_parser("list", help="inspect feedback and eligibility in one scope, newest first")
    for name in ("record", "invalidate", "forget", "clear"):
        action = commands.add_parser(name)
        action.add_argument("revision", type=int, help="current revision of this scope")
        if name in ("forget", "invalidate"):
            action.add_argument("id")
        if name == "invalidate":
            action.add_argument("reason")
    args = cli.parse_args()
    if (args.command == "recall") != (args.scope is None):
        cli.error("omit --scope for recall and specify it for all other commands")
    try:
        print(json.dumps(execute(args), ensure_ascii=False))
    except (OSError, ValueError, TypeError, sqlite3.Error) as error:
        print(str(error), file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")
    sys.exit(main())
