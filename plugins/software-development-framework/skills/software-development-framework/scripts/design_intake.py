#!/usr/bin/env python3
"""Maintain a local, revisioned requirements checklist for /wish and /design."""

import json
import os
from pathlib import Path
import sys
from tempfile import NamedTemporaryFile
from uuid import uuid4

from project_context import check_project_context, read_context
from project_state import project_parser
from requirement_graph import STATUSES as STATUSES, apply_changes, items_by_id, require_ready
from requirement_history import (check_answer, checkpoint_delta, describe_impact, read_checkpoint, task_directory,
                                 undo_change, validate_revision)
from review_io import json_command, read_json, run_cli, unique_keys


CONFLICT = "checkpoint changed; read the latest revision before updating"


def current_checkpoint(project, task, packet, *, complete=True):
    if task is None:
        validate_intake_binding(packet, None)
        if complete and isinstance(packet.get("requirements"), list):
            require_ready(packet["requirements"])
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
    if complete and "revision" in checkpoint:
        require_ready(checkpoint["items"])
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


def update_checkpoint(args, directory, current):
    if current["revision"] != args.revision:
        raise ValueError(CONFLICT)
    changes = json.loads(sys.stdin.buffer.read().decode("utf-8-sig"), object_pairs_hook=unique_keys)
    updated = apply_changes(current, changes)
    if args.context:
        updated["wish_context"] = read_context(args.project, args.context, "wish")
    asked = getattr(args, "answer_to", None)
    if asked is not None:
        before = baseline(directory, current, asked)
        check_answer(before, revision_stream(directory, asked, current), current, changes, updated)
    return commit_update(args, directory, current, updated)


def commit_update(args, directory, current, updated):
    if updated != current:
        updated["revision"] += 1
        write_checkpoint(directory, updated)
    elif (directory / f"{args.revision + 1:012}.json").exists():
        # A no-op has no atomic link to report a concurrent writer.
        raise ValueError(CONFLICT)
    return checkpoint_delta(current, updated) if args.delta else updated


def change_options(commands):
    revise = commands.add_parser("revise-design", help="advance the review revision for a design-only change")
    revise.add_argument("task")
    revise.add_argument("revision", type=int)
    impact = commands.add_parser("impact", help="trace affected requirements and prior design links without authorizing work")
    impact.add_argument("task")
    impact.add_argument("--since", type=int, required=True, metavar="REV")
    impact.add_argument("--packet", type=Path, help="prior design packet bound to --since")
    impact.add_argument("--changed-file", action="append", default=[], help="project-relative coverage.files entry")
    undo = commands.add_parser("undo", help="reverse one revision while preserving unrelated changes")
    undo.add_argument("task")
    undo.add_argument("revision", type=int)
    undo.add_argument("--change", type=int, required=True)
    undo.add_argument("--delta", action="store_true")
    approve = commands.add_parser("approve", help="record the exact scope already authorized by the user")
    approve.add_argument("task")
    approve.add_argument("revision", type=int)
    approve.add_argument("--packet", type=Path, required=True)
    approve.add_argument("--allow", choices=("implement", "verify", "save-design"), action="append", required=True)
    approve.add_argument("--reference", required=True)


def progress_options(commands):
    query = commands.add_parser("status", help="read local task progress without replaying any action")
    query.add_argument("task", nargs="?")
    query.add_argument("--brief", action="store_true", help="omit source text and group next steps")
    view = commands.add_parser("kanban", help="show remaining work directly in a Codex conversation")
    scope = view.add_mutually_exclusive_group()
    scope.add_argument("task", nargs="?", help="limit the snapshot to one intake UUID")
    scope.add_argument("--checklist", action="append", metavar="FILE.md", help="project checklist, or - for stdin")
    view.add_argument("--lane", choices=("todo", "blocked", "recheck", "review"), help="show only this column")
    target = view.add_mutually_exclusive_group()
    target.add_argument("--inline-dir", type=Path, metavar="DIR", help="Codex visualization directory for this turn")
    target.add_argument("--no-save", action="store_true", help="only return grouped progress as JSON")
    entry = commands.add_parser("record", help="remember a historical independent receipt")
    entry.add_argument("task")
    entry.add_argument("revision", type=int)
    entry.add_argument("--verification", type=Path, required=True)


def baseline(directory, current, revision):
    if not 0 <= revision <= current["revision"]:
        raise ValueError("expected a nonnegative revision no later than the current checkpoint")
    return current if revision == current["revision"] else read_checkpoint(directory, revision)


def revision_stream(directory, start, current):
    for rev in range(start + 1, current["revision"] + 1):
        yield current if rev == current["revision"] else read_checkpoint(directory, rev)


def undo_checkpoint(args, directory, current):
    if args.revision != current["revision"]:
        raise ValueError(CONFLICT)
    if not 1 <= args.change <= args.revision:
        raise ValueError("choose an existing positive revision to undo")
    updated = undo_change(read_checkpoint(directory, args.change - 1), read_checkpoint(directory, args.change),
                          current, revision_stream(directory, args.change, current))
    return commit_update(args, directory, current, updated)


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
    update.add_argument("--answer-to", type=int, metavar="REV", help="check a reply against the revision when asked")
    update.add_argument("--context", type=Path, help="project-map context --stage wish, stored separately from user items")
    change_options(commands)
    progress_options(commands)
    args = parser.parse_args()
    if args.command == "kanban":
        from status_board import board
        return board(args)
    if args.command in {"status", "record"}:
        from task_progress import run
        return run(args)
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
    if args.command == "revise-design":
        validate_revision(args.revision, current, "design")
        if not current["items"]:
            raise ValueError("cannot revise an empty task")
        revised = dict(current, revision=current["revision"] + 1)
        write_checkpoint(directory, revised)
        return checkpoint_delta(current, revised)
    if args.command == "undo":
        return undo_checkpoint(args, directory, current)
    if args.command == "approve":
        from delivery_scope import issue
        validate_revision(args.revision, current, "approved intake")
        return issue(args, current)
    if args.since is None:
        return current
    before = baseline(directory, current, args.since)
    if args.command == "impact":
        return describe_impact(before, current, revision_stream(directory, args.since, current),
                               args.packet, set(args.changed_file))
    return checkpoint_delta(before, current)


if __name__ == "__main__":
    run_cli(main, stderr=True)
