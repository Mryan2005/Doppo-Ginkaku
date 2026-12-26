#!/usr/bin/env python3
"""Maintain a local, revisioned requirements checklist for /wish and /design."""

import json
import os
from pathlib import Path
import sys
from tempfile import NamedTemporaryFile
from uuid import UUID, uuid4

from project_context import check_project_context, read_context
from project_state import project_directory, project_parser
from review_io import has_text_fields, json_command, read_json, run_cli, unique_keys


STATUSES = {"confirmed", "pending", "excluded", "deferred"}
ITEM_FIELDS = {"source", "text", "status"}
CONFLICT = "checkpoint changed; read the latest revision before updating"


def task_directory(project, task):
    if not isinstance(task, str):
        raise ValueError("expected an intake task UUID")
    return project_directory(project, "intake") / str(UUID(task))


def items_by_id(items):
    if not isinstance(items, list):
        raise ValueError("expected a list of requirements")
    indexed = {}
    for item in items:
        if not has_text_fields(item, "id"):
            raise ValueError("each requirement needs an id")
        if item["id"] in indexed:
            raise ValueError(f"duplicate requirement {item['id']}")
        indexed[item["id"]] = item
    return indexed


def read_checkpoint(directory, revision=None):
    if revision is None:
        path = max(directory.glob("*.json"), default=None)
        if path is None:
            raise ValueError("task not found for this project")
    else:
        path = directory / f"{revision:012}.json"
        if not path.is_file():
            raise ValueError(f"checkpoint revision {revision} not found for this task")
    checkpoint = read_json(path)
    if (not isinstance(checkpoint, dict) or checkpoint.get("task") != directory.name
            or type(checkpoint.get("revision")) is not int or checkpoint["revision"] < 0
            or path.name != f"{checkpoint['revision']:012}.json"):
        raise ValueError("checkpoint task or revision does not match its history")
    items_by_id(checkpoint.get("items"))
    return checkpoint


def current_checkpoint(project, task, packet, *, complete=True):
    if task is None:
        validate_intake_binding(packet, None)
    check_project_context(project, packet)
    if task is not None:
        return reviewed_checkpoint(project, task, packet, complete=complete)


def reviewed_checkpoint(project, task, packet, *, complete=True):
    """Match the intake even after implementation has changed the source tree."""
    if project is None:
        raise ValueError("provide --project for the sealed handoff's intake task")
    checkpoint = read_checkpoint(task_directory(project, task))
    validate_checkpoint(packet, checkpoint, complete)
    return checkpoint


def validate_revision(revision, checkpoint, label):
    if type(revision) is not int or revision != checkpoint["revision"]:
        raise ValueError(f"{label} revision does not match the latest checkpoint")


def validate_intake_binding(packet, checkpoint):
    """Unbound legacy candidates are still compared by content when a checkpoint exists."""
    if "task" not in packet and "intake_revision" not in packet:
        return
    if "task" not in packet or "intake_revision" not in packet:
        raise ValueError("supply task and intake_revision together in the reviewed packet")
    if checkpoint is None:
        raise ValueError("provide --project and --task for the reviewed packet's intake")
    if packet["task"] != checkpoint["task"]:
        raise ValueError("reviewed task does not match the current checkpoint")
    validate_revision(packet["intake_revision"], checkpoint, "reviewed intake")


def validate_checkpoint(packet, checkpoint, complete):
    current = items_by_id(checkpoint["items"])
    reviewed = items_by_id(packet.get("requirements"))
    for identifier, item in reviewed.items():
        if current.get(identifier) != item:
            raise ValueError(f"{identifier}: reviewed requirement differs from the current checkpoint")
    if complete and (missing := current.keys() - reviewed.keys()):
        raise ValueError("missing checkpoint requirements: " + ", ".join(sorted(missing)))
    validate_intake_binding(packet, checkpoint)


def write_checkpoint(directory, checkpoint):
    directory.mkdir(parents=True, exist_ok=True, mode=0o700)
    destination = directory / f"{checkpoint['revision']:012}.json"
    with NamedTemporaryFile("w", encoding="utf-8", dir=directory, delete=False) as stream:
        temporary = Path(stream.name)
        try:
            json.dump(checkpoint, stream, ensure_ascii=False, indent=2)
            stream.flush()
            os.fsync(stream.fileno())
            stream.close()
            try:
                os.link(temporary, destination)
            except FileExistsError as error:
                raise ValueError(CONFLICT) from error
        finally:
            temporary.unlink(missing_ok=True)
    if read_json(destination) != checkpoint:
        raise ValueError("checkpoint could not be verified after writing")


def _validate_change(change):
    if (not isinstance(change, dict) or not ITEM_FIELDS <= change.keys()
            or change.keys() - ITEM_FIELDS - {"id"}):
        raise ValueError("each item needs source, text and status, and may specify an existing id")
    if not has_text_fields(change, *ITEM_FIELDS):
        raise ValueError("source, text and status must be nonempty strings")
    if change["status"] not in STATUSES:
        raise ValueError("unknown requirement status")


def apply_changes(checkpoint, changes):
    if not isinstance(changes, list) or not changes:
        raise ValueError("provide a nonempty JSON list of changed items")
    items = checkpoint["items"]
    existing = {item["id"]: index for index, item in enumerate(items)}
    for change in changes:
        _validate_change(change)
        if "id" in change:
            identifier = change["id"]
            if not isinstance(identifier, str) or identifier not in existing:
                raise ValueError("each updated id must exist and occur once per change list")
            items[existing.pop(identifier)] = change
        else:
            identifier = f"R{len(items) + 1:03}"
            items.append({**change, "id": identifier})
    return checkpoint


def checkpoint_delta(before, after):
    previous = {item["id"]: item for item in before["items"]}
    changes = []
    for item in after["items"]:
        old = previous.get(item["id"])
        if old != item:
            changes.append({"before": old, "after": item})
    return {"task": after["task"], "from_revision": before["revision"], "revision": after["revision"],
            "changes": changes, "context_changed": before.get("wish_context") != after.get("wish_context")}


def update_checkpoint(args, directory, current):
    if current["revision"] != args.revision:
        raise ValueError(CONFLICT)
    changes = json.loads(sys.stdin.buffer.read().decode("utf-8-sig"), object_pairs_hook=unique_keys)
    # Entries are replaced or appended, so only the list needs copying for the before-image.
    updated = apply_changes({**current, "items": current["items"].copy()}, changes)
    if args.context:
        updated["wish_context"] = read_context(args.project, args.context, "wish")
    if updated != current:
        updated["revision"] += 1
        write_checkpoint(directory, updated)
    elif (directory / f"{args.revision + 1:012}.json").exists():
        # A no-op has no atomic link to report a concurrent writer.
        raise ValueError(CONFLICT)
    return checkpoint_delta(current, updated) if args.delta else updated


@json_command()
def main():
    parser = project_parser(__doc__, help="project root")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("new")
    show = commands.add_parser("show")
    show.add_argument("task")
    show.add_argument("--since", type=int, metavar="REV", help="show effective changes from this revision")
    update = commands.add_parser("update")
    update.add_argument("task")
    update.add_argument("revision", type=int)
    update.add_argument("--delta", action="store_true", help="return only this update's effective changes")
    update.add_argument("--context", type=Path, help="project-map context --stage wish, stored separately from user items")
    args = parser.parse_args()
    if args.command == "new":
        task = str(uuid4())
        directory = task_directory(args.project, task)
        checkpoint = {"task": task, "revision": 0, "items": []}
        write_checkpoint(directory, checkpoint)
        return checkpoint
    directory = task_directory(args.project, args.task)
    current = read_checkpoint(directory)
    if args.command == "update":
        return update_checkpoint(args, directory, current)
    if args.since is None:
        return current
    if not 0 <= args.since <= current["revision"]:
        raise ValueError("expected a nonnegative revision no later than the current checkpoint")
    before = current if args.since == current["revision"] else read_checkpoint(directory, args.since)
    return checkpoint_delta(before, current)


if __name__ == "__main__":
    run_cli(main, stderr=True)
