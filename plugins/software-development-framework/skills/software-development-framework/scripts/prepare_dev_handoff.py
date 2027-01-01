#!/usr/bin/env python3
"""Seal the reviewed design sent from a design agent to a different development agent."""

import argparse
import json
from pathlib import Path

from design_file import save_reviewed_design
from design_intake import current_checkpoint
from delivery_scope import authorize_seal
from design_receipts import verify_design_evidence
from dev_handoff import MODES, handoff_task, load_handoff
from dev_snapshot import approved_test_snapshot
from project_context import check_project_context, source_context, workspace_module
from review_io import digest, distinct_sessions, json_command, read_json, reject_experience, run_cli, unique_keys
from syntax_options import DETAIL_CHECKS


def _check_authorization(args, syntax, logic):
    if not args.designer.strip() or not args.authorization_reference.strip():
        raise ValueError("record the designer and the project's development authorization reference")
    if not distinct_sessions(args.designer, syntax["review_thread"], logic["review_thread"]):
        raise ValueError("design and its reviews need separate agent sessions")


def seal(args):
    raw = args.packet.read_bytes()
    packet = json.loads(raw.decode("utf-8-sig"), object_pairs_hook=unique_keys)
    syntax, logic = read_json(args.syntax), read_json(args.logic)
    artifacts = read_json(args.artifact_receipts) if args.artifact_receipts else None
    source = args.design.read_bytes()
    design_sha = verify_design_evidence(raw, packet, logic, syntax, source, DETAIL_CHECKS,
                                        artifact_receipts=artifacts, author=args.designer)
    _check_authorization(args, syntax, logic)
    partial = "delivery_scope" in packet
    if not partial and args.scope_approval:
        raise ValueError("scope approval requires a reviewed delivery_scope")
    checkpoint = current_checkpoint(args.project, args.task or None, packet, complete=not partial)
    handoff = {
        "task": args.task,
        "designer": args.designer,
        "design_reviews": {"syntax": syntax["review_thread"], "logic": logic["review_thread"]},
        "authorization_reference": args.authorization_reference,
        "design_sha256": design_sha,
        "packet_sha256": digest(raw),
        "reviewed_packet": raw.decode("utf-8"),
    }
    if args.quick_dev:
        handoff["workflow"] = "quick-dev"
    if partial:
        handoff.update(authorize_seal(args, checkpoint, raw, packet))
    if checkpoint is not None:
        handoff["intake_revision"] = checkpoint["revision"]
    if args.mode:
        handoff["mode"] = args.mode
    if artifacts:
        handoff["artifact_receipts"] = artifacts
    reject_experience(packet)
    reject_experience(handoff)
    if args.save_design is not None:
        _publish_design(args, handoff, checkpoint, packet, source)
    return handoff


def _publish_design(args, handoff, checkpoint, packet, source):
    # Bind old drafts without a design-time project map at publication, before editing.
    if "project_context" not in packet:
        handoff["pre_edit_context"] = source_context(args.project)

    def bind_outputs(changes):
        # Bind the actual companion drafts, including reviewed /init text retained by the store.
        from draft_index import paired_wishes
        handoff["wish_files"] = {path: digest(changes[path][1]) for path in sorted(paired_wishes(changes))}
        # If the review explicitly read an older draft, pin exactly its replacement.
        # Never refresh unrelated source fingerprints after the review.
        pin = packet.get("project_context")
        if not pin or not (overlap := changes.keys() & set(pin["files"])):
            return
        workspace = workspace_module()
        current, files = workspace.manifest(args.project, pin["files"])
        if current != pin:
            raise ValueError("project context changed before saving")
        files.update((path, digest(changes[path][1])) for path in overlap)
        handoff["pre_edit_context"] = dict(pin, revision=workspace.source_revision(files))

    handoff.update(save_reviewed_design(args.project, checkpoint, packet, source, args.save_design,
                                        groups=args.module, before_write=bind_outputs))


def verify(args):
    handoff, _, packet = load_handoff(args.handoff, args.expected, args.developer, project=args.project)
    if args.quick_dev and "design_file" not in handoff:
        raise ValueError("quick-dev needs a saved, verified design before implementation")
    approved_test_snapshot(packet)
    task = handoff_task(handoff, args.task)
    # load_handoff already checked a sealed task, but the caller may add one to an unbound packet.
    if handoff.get("task"):
        if "design_file" in handoff and ("pre_edit_context" in handoff or "project_context" not in packet):
            check_project_context(args.project, {"project_context": handoff["pre_edit_context"]})
        else:
            check_project_context(args.project, packet)
    else:
        current_checkpoint(args.project, task, packet)
    result = {"designer": handoff["designer"], "developer": args.developer, "mode": handoff.get("mode"),
              "design_sha256": handoff["design_sha256"], "verdict": "ready"}
    if "delivery_scope" in handoff:
        result["delivery_scope"] = handoff["delivery_scope"]
    if "design_file" in handoff:
        result.update(design_file=handoff["design_file"], design_revision=handoff["design_revision"])
        if "design_files" in handoff:
            result["design_files"] = handoff["design_files"]
    return result


@json_command(KeyError, TypeError, AttributeError, SyntaxError)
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
                        help="save per requirement under docs/requirements/ and optionally export the complete draft")
    create.add_argument("--module", action="append", default=[], metavar="NAME=R001,R002")
    create.add_argument("--scope-approval", type=Path, help="exact scoped approval from design_intake.py approve")
    create.add_argument("--authorization-reference", required=True, help="reference to approval or authorized combined request")
    create.add_argument("--artifact-receipts", type=Path, help="JSON map from external skeleton IDs to their syntax receipts")
    check = actions.add_parser("verify")
    check.add_argument("handoff", type=Path)
    check.add_argument("--expected", required=True, help="SHA-256 of the sealed handoff supplied by the coordinator")
    check.add_argument("--developer", required=True, help="actual development agent session or thread ID")
    for action in (create, check):
        action.add_argument("--quick-dev", action="store_true", help="require a saved design for /quick-dev")
        action.add_argument("--no-save", action="store_true", help="read-only request, forbids development handoff")
    args = cli.parse_args()
    if args.no_save:
        cli.error("--no-save is read-only; do not seal or start development")
    if args.action == "seal" and args.quick_dev and args.save_design is None:
        cli.error("/quick-dev requires --save-design and permission to save")
    if args.action == "seal" and args.module and args.save_design is None:
        cli.error("--module requires --save-design")
    if args.action == "seal" and args.save_design is not None and not (args.project and args.task and args.mode):
        cli.error("--save-design requires --project, --task and --mode")
    if args.task and args.project is None:
        cli.error("--task requires --project")
    return seal(args) if args.action == "seal" else verify(args)


if __name__ == "__main__":
    run_cli(main)
