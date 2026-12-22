#!/usr/bin/env python3
"""Seal the reviewed design sent from a design agent to a different development agent."""

import argparse
import json
from pathlib import Path
import sys

from design_file import save_reviewed_design
from design_intake import read_checkpoint, task_directory, validate_checkpoint
from design_receipts import verify_design_evidence
from dev_handoff import MODES, handoff_task, load_handoff
from dev_snapshot import approved_test_snapshot
from project_context import check_project_context, source_context
from review_io import digest, reject_experience
from syntax_options import DETAIL_CHECKS


def read_json(path):
    return json.loads(path.read_bytes().decode("utf-8-sig"))


def current_checkpoint(project, task, packet):
    check_project_context(project, packet)
    if task:
        if project is None:
            raise ValueError("provide --project for the sealed handoff's intake task")
        checkpoint = read_checkpoint(task_directory(project, task))
        validate_checkpoint(packet, checkpoint, complete=True)
        return checkpoint


def seal(args):
    raw = args.packet.read_bytes()
    packet = json.loads(raw.decode("utf-8-sig"))
    syntax, logic = read_json(args.syntax), read_json(args.logic)
    artifacts = read_json(args.artifact_receipts) if args.artifact_receipts else None
    source = args.design.read_bytes()
    design_sha = verify_design_evidence(raw, packet, logic, syntax, source, DETAIL_CHECKS,
                                        artifact_receipts=artifacts, author=args.designer)
    if not args.designer.strip() or not args.authorization_reference.strip():
        raise ValueError("record the designer and the project's development authorization reference")
    if len({args.designer, syntax["review_thread"], logic["review_thread"]}) != 3:
        raise ValueError("design and its reviews need separate agent sessions")
    checkpoint = current_checkpoint(args.project, args.task, packet)
    handoff = {
        "task": args.task,
        "designer": args.designer,
        "design_reviews": {"syntax": syntax["review_thread"], "logic": logic["review_thread"]},
        "authorization_reference": args.authorization_reference,
        "design_sha256": design_sha,
        "packet_sha256": digest(raw),
        "reviewed_packet": raw.decode("utf-8"),
    }
    if args.mode:
        handoff["mode"] = args.mode
    if artifacts:
        handoff["artifact_receipts"] = artifacts
    reject_experience(packet)
    reject_experience(handoff)
    if args.save_design is not None:
        # Keep the reviewed packet byte-exact. Without a design-time map, bind
        # the source inventory at publication for the pre-edit check only.
        if "project_context" not in packet:
            handoff["pre_edit_context"] = source_context(args.project)
        handoff.update(save_reviewed_design(args.project, checkpoint, packet, source, args.save_design))
    return handoff


def verify(args):
    handoff, _, packet = load_handoff(args.handoff, args.expected, args.developer, project=args.project)
    approved_test_snapshot(packet)
    task = handoff_task(handoff, args.task)
    checkpoint = current_checkpoint(args.project, task, packet)
    result = {"designer": handoff["designer"], "developer": args.developer, "mode": handoff.get("mode"),
              "design_sha256": handoff["design_sha256"], "verdict": "ready"}
    if "design_file" in handoff:
        if "project_context" not in packet:
            check_project_context(args.project, {"project_context": handoff["pre_edit_context"]})
        result.update(design_file=handoff["design_file"], design_revision=checkpoint["revision"])
    return result


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--project", type=Path)
    cli.add_argument("--task", help="intake task, if any")
    actions = cli.add_subparsers(dest="action", required=True)
    create = actions.add_parser("seal")
    create.add_argument("design", type=Path)
    create.add_argument("packet", type=Path)
    create.add_argument("syntax", type=Path)
    create.add_argument("logic", type=Path)
    create.add_argument("--designer", required=True, help="actual design agent session or thread ID")
    create.add_argument("--mode", type=str.lower, choices=MODES,
                        help="bind the selected development mode to this revision")
    create.add_argument("--save-design", nargs="?", const=True, metavar="FILE.md",
                        help="save the reviewed bytes under the project (default docs/design/<task>-r<revision>.md)")
    create.add_argument("--authorization-reference", required=True, help="reference to approval or authorized combined request")
    create.add_argument("--artifact-receipts", type=Path, help="JSON map from external skeleton IDs to their syntax receipts")
    check = actions.add_parser("verify")
    check.add_argument("handoff", type=Path)
    check.add_argument("--expected", required=True, help="SHA-256 of the sealed handoff supplied by the coordinator")
    check.add_argument("--developer", required=True, help="actual development agent session or thread ID")
    args = cli.parse_args()
    if args.action == "seal" and args.save_design is not None and not (args.project and args.task and args.mode):
        cli.error("--save-design requires --project, --task and --mode")
    if args.task and args.project is None:
        cli.error("--task requires --project")
    try:
        handoff = seal(args) if args.action == "seal" else verify(args)
    except (OSError, ValueError, KeyError, TypeError, AttributeError, SyntaxError) as error:
        print(str(error), file=sys.stderr)
        return 1
    print(json.dumps(handoff, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.exit(main())
