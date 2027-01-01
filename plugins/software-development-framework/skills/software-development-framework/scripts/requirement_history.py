"""Compare immutable checkpoints without reviving old approvals or erasing later decisions."""
from uuid import UUID

from counterexamples import case_pairs
from project_state import project_directory
from requirement_graph import (blockers, changed_ids, closure, dependencies, identifiers, impacted,
                               items_by_id, retire_item, validate_graph)
from review_io import local_path, read_json


def task_directory(project, task):
    if not isinstance(task, str):
        raise ValueError("expected an intake task UUID")
    return local_path(project_directory(project, "intake") / str(UUID(task)))


def read_checkpoint(directory, revision=None):
    if revision is None:
        path = max(directory.glob("*.json"), default=None)
        if path is None:
            raise ValueError("task not found for this project")
    else:
        path = directory / f"{revision:012}.json"
        if not path.is_file():
            raise ValueError(f"checkpoint revision {revision} not found for this task")
    if not local_path(path).is_file():
        raise ValueError("expected a regular revision file")
    checkpoint = read_json(path)
    if (not isinstance(checkpoint, dict) or checkpoint.get("task") != directory.name
            or type(checkpoint.get("revision")) is not int or checkpoint["revision"] < 0
            or path.name != f"{checkpoint['revision']:012}.json"):
        raise ValueError("checkpoint task or revision does not match its history")
    validate_graph(checkpoint.get("items"))
    return checkpoint


def validate_revision(revision, checkpoint, label):
    if type(revision) is not int or revision != checkpoint["revision"]:
        raise ValueError(f"{label} revision does not match the latest checkpoint")


def checkpoint_delta(before, after):
    previous = {item["id"]: item for item in before["items"]}
    changes = []
    for item in after["items"]:
        old = previous.get(item["id"])
        if old != item:
            changes.append({"before": old, "after": item})
    return {"task": after["task"], "from_revision": before["revision"], "revision": after["revision"],
            "changes": changes, "context_changed": before.get("wish_context") != after.get("wish_context")}


def undo_change(before, after, current, later):
    previous = items_by_id(before["items"])
    changed = changed_ids(before, after)
    context = before.get("wish_context") != after.get("wish_context")
    last = after
    for checkpoint in later:
        if changed.intersection(changed_ids(last, checkpoint)) or (
            context and last.get("wish_context") != checkpoint.get("wish_context")
        ):
            raise ValueError("a later revision also changed this decision; resolve it explicitly")
        last = checkpoint
    # An added ID stays reserved. Reverting a replacement retires it and revives its predecessors.
    items = [previous.get(row["id"], retire_item(row)) if row["id"] in changed else row
             for row in current["items"]]
    validate_graph(items)
    updated = dict(current, items=items)
    if context:
        updated.pop("wish_context", None)
        if "wish_context" in before:
            updated["wish_context"] = before["wish_context"]
    if updated == current:
        raise ValueError("no effective change to undo")
    return updated


def _coverage(packet, before):
    if not packet:
        return {}
    value = read_json(packet)
    if (not isinstance(value, dict) or value.get("task") != before["task"]
            or type(value.get("intake_revision")) is not int or value["intake_revision"] != before["revision"]):
        raise ValueError("impact needs a design packet bound to the baseline task and revision")
    index = items_by_id(before["items"])
    reviewed = items_by_id(value.get("requirements"))
    links = value.get("coverage")
    if (any(index.get(k) != row for k, row in reviewed.items())
            or not isinstance(links, dict) or links.keys() - reviewed.keys()):
        raise ValueError("impact packet does not match baseline requirements")
    for key, entry in links.items():
        if not isinstance(entry, dict) or not isinstance(entry.get("section", ""), str):
            raise ValueError("expected design coverage with section names")
        for field in ("tests", "files"):
            identifiers(entry.get(field, []), field)
        case_pairs(key, entry)
    return links


def _history_impact(before, revisions):
    affected = set()
    context = False
    last = before
    for current in revisions:
        context |= last.get("wish_context") != current.get("wish_context")
        affected.update(impacted(last, current))
        last = current
    return affected, context


def check_answer(before, revisions, current, changes, updated):
    """A reply may cross unrelated revisions but must not silently replace a newer decision."""
    original = items_by_id(before["items"])
    if any(row.get("id") not in original for row in changes):
        raise ValueError("an answer must name existing IDs from the question revision")
    affected, context = _history_impact(before, revisions)
    if context or before.get("wish_context") != updated.get("wish_context"):
        raise ValueError("the project context changed since the question; recheck the answer")
    answers = {row["id"] for row in changes}
    # A reply can redirect a guard or remove it altogether. Include its original
    # targets as well as new outcomes covered by a global guard since the question.
    related = set()
    for version in (before, current, updated):
        edges = dependencies(items_by_id(version["items"]))
        related.update(closure(answers, edges))
        related.update(key for key, needs in edges.items() if needs & answers)
    stale = affected & related
    if stale:
        raise ValueError("recheck the answer against intervening changes to " + ", ".join(sorted(stale)))


def _verification_links(index, affected, links):
    """Recheck applicable guards without marking them edited or expanding to unrelated consumers."""
    active = {key for key in affected if index[key]["status"] == "confirmed"}
    guards = {key for key in closure(active, dependencies(index))
              if index[key].get("kind") == "guard" and index[key]["status"] == "confirmed"}
    review = affected | guards
    selected = sorted(review & links.keys())
    report = dict(sections=sorted({links[k]["section"] for k in selected if links[k].get("section")}),
                  tests=sorted({t for k in selected for t in links[k].get("tests", [])}),
                  unmapped_requirements=sorted(review - links.keys()))
    if guards:
        report["recheck_guards"] = sorted(guards)
    pairs = {k: links[k]["counterexamples"] for k in selected
             if "counterexamples" in links[k] and index[k]["status"] == "confirmed"}
    if pairs:
        report["counterexamples"] = pairs
    return report


def describe_impact(before, after, revisions, packet, files):
    """Advisory only. A return to identical text does not invalidate the intervening history."""
    links = _coverage(packet, before)
    changed = changed_ids(before, after)
    affected, context = _history_impact(before, revisions)
    index = validate_graph(after["items"])
    file_hits = {key for key, row in links.items() if files.intersection(row.get("files", []))}
    missing = files - {f for row in links.values() for f in row.get("files", [])}
    # Never infer a narrow retest from an unrecognised change or a changed project pin.
    if context or missing:
        affected.update(index)
    affected.update(impacted(before, after, affected | file_hits))
    blocked = blockers(index)
    focus = {k: index[k]["focus"] for k in sorted(affected) if "focus" in index[k]}
    return dict(task=after["task"], from_revision=before["revision"], revision=after["revision"],
                **({"focus": focus} if focus else {}),
                changed=sorted(changed), affected=sorted(affected - changed),
                unaffected=sorted(index.keys() - affected), blocked=blocked,
                recheck_handoff=bool(files or after["revision"] != before["revision"]),
                context_changed=context, unmapped_files=sorted(missing),
                **_verification_links(index, affected, links))
