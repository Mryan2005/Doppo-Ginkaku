"""Shared input checks for development against a sealed design revision."""

import json
from pathlib import Path

from delivery_scope import check_scoped_handoff
from design_file import check_design_file, read_markdown, saved_hashes
from design_intake import reviewed_checkpoint, validate_intake_binding, validate_revision
from design_receipts import verify_artifact_receipts
from draft_index import ROOT, component, paired_wishes
from requirement_graph import require_ready
from review_io import digest, distinct_sessions, reject_experience, unique_keys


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


def _wish_hashes(handoff, designs):
    """Legacy handoffs bind only the approved design, never an inferred companion."""
    if not handoff or "wish_files" not in handoff:
        return {}
    wishes = handoff["wish_files"]
    if not isinstance(wishes, dict) or wishes.keys() != paired_wishes(designs):
        raise ValueError("requirement drafts do not match the saved designs")
    return wishes


def sealed_drafts(handoff):
    designs = saved_hashes(handoff)
    return designs | _wish_hashes(handoff, designs)


def check_paired_wishes(project, wishes):
    for path, sha in wishes.items():
        raw = read_markdown(project, path)
        if raw is None or digest(raw) != sha:
            raise ValueError(f"{path}: requirement draft changed since the design was sealed")


def check_saved_design(project, handoff, packet):
    hashes = saved_hashes(handoff)
    check_paired_wishes(project, _wish_hashes(handoff, hashes))
    if "design_files" not in handoff:
        check_design_file(project, handoff.get("design_file"), packet["design"].encode("utf-8"))
        return
    from requirement_drafts import reviewed_designs

    expected = {component(key): raw for key, raw in reviewed_designs(packet).items()}
    if handoff["design_file"] not in hashes:
        raise ValueError("missing primary design file")
    for name, sha in hashes.items():
        if name.startswith(ROOT + "/"):
            rel = Path(name).relative_to(ROOT)
            if (len(rel.parts) not in (3, 4) or rel.parts[0] != handoff["task"]
                    or rel.name != "design.md" or rel.parent.name not in expected):
                raise ValueError("unexpected design file in handoff")
            raw = expected.pop(rel.parent.name)
        elif name == handoff["design_file"]:
            raw = packet["design"].encode()
        else:
            raise ValueError("unexpected export in handoff")
        if digest(raw) != sha:
            raise ValueError("design file does not match the reviewed section")
        check_design_file(project, name, raw)
    if expected:
        raise ValueError("missing requirement designs")


def check_handoff_scope(project, handoff, packet):
    task = handoff.get("task")
    saved = any(key in handoff for key in ("design_file", "design_revision", "design_files", "wish_files"))
    if handoff.get("workflow") == "quick-dev" and not saved:
        raise ValueError("quick-dev requires a saved design")
    if saved and (project is None or not task or handoff.get("mode") not in MODES):
        raise ValueError("a saved design needs --project, a sealed intake task and development mode")
    partial = "delivery_scope" in packet
    if partial and (not task or project is None or handoff.get("mode") not in MODES):
        raise ValueError("scoped delivery requires a project, task and mode")
    if not partial and ("delivery_scope" in handoff or "scope_approval" in handoff):
        raise ValueError("scope approval without a reviewed scope")
    if not task:
        if "intake_revision" in handoff:
            raise ValueError("a sealed intake revision requires a task")
        validate_intake_binding(packet, None)
        require_ready(packet.get("requirements", []))
        return
    # Legacy handoffs have no intake revision. Always compare the entire reviewed checklist.
    current = reviewed_checkpoint(project, task, packet, complete=not partial)
    if partial:
        check_scoped_handoff(project, current, packet, handoff)
    if saved:
        validate_revision(handoff.get("design_revision"), current, "saved design")
        check_saved_design(project, handoff, packet)
    if "intake_revision" in handoff:
        validate_revision(handoff["intake_revision"], current, "sealed intake")


def design_sessions(handoff):
    """One syntax reviewer may check several skeletons, but cannot take a delivery role."""
    reviews = handoff.get("design_reviews", {})
    designer = handoff["designer"]
    if not distinct_sessions(designer, *reviews.values()):
        raise ValueError("design and its reviews need separate agent sessions")
    ids = {designer, *reviews.values()}
    for receipt in handoff.get("artifact_receipts", {}).values():
        if receipt.get("kind") == "native":
            continue
        thread = receipt.get("review_thread")
        if not distinct_sessions(thread) or thread in {designer, reviews.get("logic")}:
            raise ValueError("a skeleton needs an independent syntax reviewer")
        ids.add(thread)
    return ids


def rigorous_participants(handoff, participants):
    if (not handoff or not handoff.get("authorization_reference")
            or set(handoff.get("design_reviews", {})) != {"syntax", "logic"}):
        return False
    design = design_sessions(handoff)
    return design <= participants and len(participants - design) == 1 and distinct_sessions(*participants)


def load_handoff(path, expected, developer, *, project=None):
    handoff_raw = path.read_bytes()
    handoff = json.loads(handoff_raw.decode("utf-8-sig"), object_pairs_hook=unique_keys)
    if digest(handoff_raw) != expected:
        raise ValueError("handoff does not match the coordinator's fingerprint")
    raw = handoff["reviewed_packet"].encode("utf-8")
    packet = json.loads(raw.decode("utf-8-sig"), object_pairs_hook=unique_keys)
    if digest(raw) != handoff["packet_sha256"] or digest(packet["design"].encode("utf-8")) != handoff["design_sha256"]:
        raise ValueError("reviewed design does not match the handoff")
    reject_experience(handoff)
    reject_experience(packet)
    verify_artifact_receipts(packet, handoff.get("artifact_receipts"), author=handoff["designer"])
    if not distinct_sessions(developer, *design_sessions(handoff)):
        raise ValueError("development needs a different agent session from design and its reviews")
    check_handoff_scope(project, handoff, packet)
    return handoff, raw, packet
