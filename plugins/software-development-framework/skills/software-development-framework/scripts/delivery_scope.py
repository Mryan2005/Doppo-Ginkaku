"""Bind explicitly delegated work to a reviewed subset of an unchanged *full* intake.

The coordinator checks the user's actual authority. A receipt records that decision,
it cannot grant permission by itself. Full handoffs never opt in implicitly.
"""
import json

from project_context import check_project_context
from project_state import project_id
from requirement_graph import closure, dependencies, identifiers, items_by_id, validate_graph
from review_io import digest, fingerprint, nonempty, read_json, unique_keys


ACTIONS = {"save-design", "implement", "verify"}


def selected_items(packet, checkpoint):
    if (not isinstance(packet, dict) or not checkpoint or not nonempty(packet.get("task"))
            or packet["task"] != checkpoint["task"] or type(packet.get("intake_revision")) is not int
            or packet["intake_revision"] != checkpoint["revision"]):
        raise ValueError("a scoped delivery requires the current task and intake revision")
    ids = identifiers(packet.get("delivery_scope"), "delivery_scope")
    index = validate_graph(checkpoint["items"])
    reviewed = items_by_id(packet.get("requirements"))
    if not ids or reviewed.keys() != ids or not ids <= index.keys():
        raise ValueError("delivery_scope must name exactly the reviewed requirements in this task")
    for key, row in reviewed.items():
        if row != index[key] or row["status"] != "confirmed":
            raise ValueError(f"{key}: scoped requirement must match its current confirmed text and links")
    missing = closure(ids, dependencies(index)) - ids
    if missing:
        raise ValueError("scope omits dependencies or guards: " + ", ".join(sorted(missing)))
    return [row for row in checkpoint["items"] if row["id"] in ids]


def scope_summary(packet, checkpoint):
    items = selected_items(packet, checkpoint)
    selected = {item["id"] for item in items}
    return dict(delivery_scope=[item["id"] for item in items],
                remaining={row["id"]: row["status"] for row in checkpoint["items"] if row["id"] not in selected})


def _approval(project, current, raw, packet, actions, reference):
    selected = selected_items(packet, current)
    allowed = identifiers(actions, "allowed actions")
    if not allowed or not allowed <= ACTIONS or not nonempty(reference):
        raise ValueError("supply explicit permitted actions and an authorization reference")
    receipt = dict(project_id=project_id(project), task=current["task"], intake_revision=current["revision"],
                   intake_sha256=fingerprint(current), packet_sha256=digest(raw),
                   delivery_scope=[row["id"] for row in selected], actions=sorted(allowed),
                   authorization_reference=reference)
    return dict(receipt, approval_sha256=fingerprint(receipt))


def issue(args, current):
    raw = args.packet.read_bytes()
    packet = json.loads(raw.decode("utf-8-sig"), object_pairs_hook=unique_keys)
    if not isinstance(packet, dict) or not nonempty(packet.get("design")):
        raise ValueError("supply a scoped design packet")
    check_project_context(args.project, packet)
    return _approval(args.project, current, raw, packet, args.allow, args.reference)


def check_approval(project, current, raw, packet, approval, reference, saving):
    if not isinstance(approval, dict):
        raise ValueError("provide the explicit scope approval for this reviewed packet")
    expected = _approval(project, current, raw, packet, approval.get("actions"), reference)
    if fingerprint(approval) != fingerprint(expected):
        raise ValueError("scope approval differs from the current project, revision, reference or packet")
    missing = (ACTIONS if saving else {"implement", "verify"}) - set(approval["actions"])
    if missing:
        raise ValueError("scope does not authorize: " + ", ".join(sorted(missing)))


def authorize_seal(args, current, raw, packet):
    if not (args.project and args.task and args.mode and args.scope_approval):
        raise ValueError("delivery_scope requires --project, --task, --mode and --scope-approval")
    from review_design_logic import validate_candidate

    if errors := validate_candidate(packet, require_tests=True, require_behavior=True):
        raise ValueError("\n".join(errors))
    receipt = read_json(args.scope_approval)
    check_approval(args.project, current, raw, packet, receipt, args.authorization_reference, args.save_design is not None)
    return dict(scope_approval=receipt, delivery_scope=receipt["delivery_scope"])


def check_scoped_handoff(project, current, packet, handoff):
    raw = handoff["reviewed_packet"].encode("utf-8")
    if ("intake_revision" not in handoff or not handoff.get("mode")
            or handoff.get("delivery_scope") != scope_summary(packet, current)["delivery_scope"]):
        raise ValueError("scoped handoff does not match the reviewed scope")
    check_approval(project, current, raw, packet, handoff.get("scope_approval"),
                   handoff.get("authorization_reference"), "design_file" in handoff)
