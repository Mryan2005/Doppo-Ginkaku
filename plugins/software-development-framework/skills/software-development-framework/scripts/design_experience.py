#!/usr/bin/env python3
"""Recall project-local development outcomes and compare eligible alternatives."""

from datetime import datetime, timezone
import json
from pathlib import Path
import sqlite3
import sys

from experience_records import FIELDS, TRAINING, check_record, label, status
from inference_training import hints, rank_topic
from knowledge import add_seen_argument, search as search_knowledge
from jitrl import MAX_RESULTS, neighbors, query, rank, similarity
from project_state import project_parser, read_state, replace_state, state_path
from review_io import digest, json_command, run_cli, unique_keys


MAX_RECORDS = 128
KNOWLEDGE_STAGES = {"wish", "design", "dev", "debug", "test", "performance"}
STAGES = {
    "wish": ("requirements", "tokens"),
    "design": ("design", "architecture", "requirements", "testing", "tokens"),
    "theme": ("theme", "tokens"),
    "dev": ("coding", "architecture", "testing", "performance", "tokens"),
    "debug": ("debugging", "coding", "testing", "tokens"),
    "test": ("testing", "requirements", "debugging", "tokens"),
    "performance": ("performance", "coding", "tokens"),
}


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


def packaged_cases(stage, tags):
    skills = str(Path(__file__).resolve().parents[2])
    sys.path.insert(0, skills)
    try:
        from train.scripts.case_library import related_cases
        return related_cases(stage, tags)
    finally:
        sys.path.remove(skills)


def recall(path, stage, request, now, *, cases_only=False, no_cases=False):
    """Return ordinary observations and separately scored, stage-specific decisions."""
    scope_key = "train-" + stage
    tags, context = query(request)
    if cases_only:
        return {"case_prompts": packaged_cases(stage, tags)}
    revisions, best = {}, []
    for scope in STAGES[stage]:
        revisions[scope], history, _ = load_history(path, scope)
        matches = neighbors(history, tags, context, now)
        if matches:
            best.append({"scope": scope, **matches[0]})
    best.sort(key=lambda item: -similarity(set(tags), item))
    result = {"revisions": revisions, "observations": best[:MAX_RESULTS]}
    if scope_key in TRAINING:
        if not no_cases:
            result["case_prompts"] = packaged_cases(stage, tags)
        revision, records, _ = load_history(path, scope_key)
        if revision:
            result["training"] = hints(records, stage, tags, context, now)
            revisions[scope_key] = revision
    return result


def id_digest(identifier):
    return digest(identifier.encode("utf-8"))


def _remove_feedback(history, retired, args):
    updated = list(history)
    for index, event in enumerate(history):
        if event["id"] != args.id:
            continue
        if args.command == "forget":
            del updated[index]
        else:
            updated[index] = {**event, "invalidated": label(args.reason, "invalidation reason", 160)}
        return updated, retired
    if args.command == "forget" and id_digest(args.id) in retired:
        return history, retired - {id_digest(args.id)}
    raise ValueError("unknown feedback ID")


def _store_record(history, retired, record, now):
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


def update(history, retired, args, now, data):
    if args.command == "clear":
        return [], set()
    if args.command in ("forget", "invalidate"):
        return _remove_feedback(history, retired, args)
    if args.scope in TRAINING and isinstance(data, list):
        # Validate the entire correction before changing the history.
        if not 1 <= len(data) <= 12:
            raise ValueError("provide 1 to 12 training observations")
        records = [check_record(item, args.scope) for item in data]
        if len({r["id"] for r in records}) != len(records):
            raise ValueError("duplicate training ID")
        for record in records:
            history, retired = _store_record(history, retired, record, now)
        return history, retired
    return _store_record(history, retired, check_record(data, args.scope), now)


def _list_feedback(history, retired, now):
    result = {"records": [{**item, "status": status(item, now)} for item in reversed(history)]}
    if retired:
        result["retired_count"] = len(retired)
    return result


def wording_hint(path, stage, request, phrase):
    """Only explicit, unambiguous interpretations for this project and situation."""
    _, context = query(request)
    if stage not in TRAINING.values() or context.get("stage", stage) != stage:
        raise ValueError("phrase requires a matching wish, design or dev stage")
    phrase = label(phrase, "phrase")
    if context.get("phrase", phrase) != phrase:
        return {"conflict": True}
    context.update(stage=stage, phrase=phrase)
    _, records, _ = load_history(path, "wording")
    now = datetime.now(timezone.utc)
    hint = None
    for record in reversed(records):
        if status(record, now) != "active" or not record["applies_to"].items() <= context.items():
            continue
        if hint is None:
            hint = record
        elif hint["details"] != record["details"]:
            return {"conflict": True}
    if hint:
        return {"id": hint["id"], **hint["details"]}


def recall_stage(args, path, data):
    phrase = data.pop("phrase", None) if isinstance(data, dict) else None
    if args.brief and not args.cases_only:
        tags, _ = query(data)
        result = {}
        if not args.no_cases and "train-" + args.stage in TRAINING:
            result["case_prompts"] = packaged_cases(args.stage, tags)
    else:
        result = recall(path, args.stage, data, datetime.now(timezone.utc),
                        cases_only=args.cases_only, no_cases=args.no_cases)
    if phrase is not None and not args.cases_only:
        if hint := wording_hint(path, args.stage, data, phrase):
            result["wording"] = hint
    if not args.cases_only and args.stage in KNOWLEDGE_STAGES:
        terms = [*data["tags"], *(v for k, v in data["context"].items() if k.strip() != "stage")]
        try:
            matches = search_knowledge(args.project, terms, seen=args.seen)
        except (OSError, sqlite3.Error, json.JSONDecodeError):
            # Knowledge is optional. Keep the requested public cases and project observations.
            result["knowledge_status"] = "unavailable"
            return result
        if matches:
            result["knowledge"] = matches
    return result


def execute(args):
    path = state_path(args.project)
    data = None
    if args.command in ("rank", "recall", "record"):
        data = json.loads(sys.stdin.buffer.read().decode("utf-8-sig"), object_pairs_hook=unique_keys)
    if args.command == "recall":
        return recall_stage(args, path, data)
    revision, history, retired = load_history(path, args.scope)
    now = datetime.now(timezone.utc)
    if args.command == "rank":
        if args.scope == "wording":
            raise ValueError("use stage recall with phrase for exact wording matches")
        if args.scope in TRAINING:
            result = rank_topic(history, TRAINING[args.scope], data, now)
        else:
            result = rank(history, data, now=now)
    elif args.command == "list":
        result = _list_feedback(history, retired, now)
    else:
        if revision != args.revision:
            raise ValueError("stale revision: read the latest revision before updating feedback")
        changed, blocked = update(history, retired, args, now, data)
        if changed != history or blocked != retired:
            document = {"records": changed, "retired": sorted(blocked)} if blocked else changed
            revision = replace_state(path, "experience." + args.scope, revision, document)
        result = {"count": len(changed)}
    return {"revision": revision, **result}


@json_command(TypeError, sqlite3.Error)
def main():
    cli = project_parser(__doc__)
    cli.add_argument("--scope", choices=tuple(FIELDS), help="required except for stage recall")
    commands = cli.add_subparsers(dest="command", required=True)
    lookup = commands.add_parser("recall", help="read tags and context for one stage")
    lookup.add_argument("stage", choices=STAGES)
    add_seen_argument(lookup)
    flags = lookup.add_mutually_exclusive_group()
    lookup.add_argument("--brief", action="store_true", help="case prompts, indexed summaries and optional wording hints")
    flags.add_argument("--cases-only", action="store_true", help="skip all project history")
    flags.add_argument("--no-cases", action="store_true", help="omit practice prompts during training")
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
    if args.command == "recall" and args.cases_only and "train-" + args.stage not in TRAINING:
        cli.error("--cases-only requires wish, design or dev")
    if args.command == "recall" and args.brief and args.stage not in KNOWLEDGE_STAGES:
        cli.error("--brief requires a stage with indexed knowledge")
    return execute(args)


if __name__ == "__main__":
    run_cli(main, stderr=True)
