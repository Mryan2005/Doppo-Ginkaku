"""Shared input checks for development against a sealed design revision."""

import json
from pathlib import Path

from design_file import check_design_file
from design_intake import read_checkpoint, task_directory
from design_receipts import verify_artifact_receipts
from review_io import digest, reject_experience


REVIEW_MODES = ("standard", "rigorous")
MODES = ("quick", *REVIEW_MODES)


def add_handoff_options(cli):
    cli.add_argument("--handoff", type=Path, help="approved design-to-development handoff")
    cli.add_argument("--handoff-sha256", help="handoff fingerprint supplied by the coordinator")
    cli.add_argument("--developer", help="development agent thread ID (required with --handoff)")


def check_handoff_options(cli, args):
    if args.handoff:
        if getattr(args, "design", None) or not args.handoff_sha256 or not args.developer:
            suffix = ", and replaces --design" if hasattr(args, "design") else ""
            cli.error("--handoff requires --handoff-sha256 and --developer" + suffix)
    elif args.handoff_sha256:
        cli.error("--handoff-sha256 requires --handoff")
    elif args.developer and getattr(args, "mode", None) != "standard":
        cli.error("--developer requires --handoff unless reviewing a standalone Standard task")


def handoff_task(handoff, requested):
    sealed = handoff.get("task")
    if sealed and requested and sealed != requested:
        raise ValueError("task does not match the sealed handoff")
    return sealed or requested


def check_saved_design(project, handoff, packet):
    # The source tree will change during implementation. The approved document must not.
    if project is None or not handoff.get("task") or handoff.get("mode") not in MODES:
        raise ValueError("a saved design needs --project, a sealed intake task and development mode")
    revision = handoff.get("design_revision")
    current = read_checkpoint(task_directory(project, handoff["task"]))
    if type(revision) is not int or revision != current["revision"]:
        raise ValueError("saved design revision does not match the latest checkpoint")
    check_design_file(project, handoff.get("design_file"), packet["design"].encode("utf-8"))


def load_handoff(path, expected, developer, *, project=None):
    handoff_raw = path.read_bytes()
    handoff = json.loads(handoff_raw.decode("utf-8-sig"))
    if digest(handoff_raw) != expected:
        raise ValueError("handoff does not match the coordinator's fingerprint")
    if not developer.strip() or developer in (handoff["designer"], *handoff.get("design_reviews", {}).values()):
        raise ValueError("development needs a different agent session from design and its reviews")
    raw = handoff["reviewed_packet"].encode("utf-8")
    packet = json.loads(raw.decode("utf-8-sig"))
    if digest(raw) != handoff["packet_sha256"] or digest(packet["design"].encode("utf-8")) != handoff["design_sha256"]:
        raise ValueError("reviewed design does not match the handoff")
    reject_experience(handoff)
    reject_experience(packet)
    verify_artifact_receipts(packet, handoff.get("artifact_receipts"), author=handoff["designer"])
    if "design_file" in handoff or "design_revision" in handoff:
        check_saved_design(project, handoff, packet)
    return handoff, raw, packet
