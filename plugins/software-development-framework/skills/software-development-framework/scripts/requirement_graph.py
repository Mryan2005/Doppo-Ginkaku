"""Pure intake operations. Keep project lookups, revisions and writes at the CLI boundary."""
from collections import Counter, defaultdict
from graphlib import CycleError, TopologicalSorter
from itertools import count
import re

from review_io import has_text_fields, nonempty


STATUSES = {"confirmed", "pending", "excluded", "deferred"}
PROPOSALS = ("suggestion", "inference")
KINDS = {"outcome", "guard", *PROPOSALS}
FIELDS = {"source", "text", "status"}
LINKS = ("depends_on", "protects", "supersedes")
OPTIONAL = {"kind", "focus", "preliminary", "business_flows", *LINKS}
PRELIMINARY_FIELDS = {"flow": "总体流程", "modules": "模块分工", "rationale": "方案取舍"}
FOCUS_IDENTITY = {"target", "entry", "artifact"}


def advisory_ids(items):
    """Classify from a validated full checklist before narrowing any test or delivery scope."""
    notes = {row["id"] for row in items if row.get("kind") in PROPOSALS and row["status"] == "pending"
             and not any(row.get(field) for field in LINKS)}
    if notes:
        # References from a retired item are history, including after undoing a replacement.
        notes.difference_update(target for row in items if row["status"] != "excluded"
                                for field in LINKS for target in row.get(field, ()))
    return notes


def requirement_counts(rows, advisory):
    """Only the summary gets a separate bucket. Source and evidence rows retain their status."""
    counts = Counter()
    for key, row in rows.items():
        state = row["status"]
        counts["advisory" if state == "pending" and key in advisory else state] += 1
    return counts


def active_coverage(links, *, proposal=False):
    """A proposal with files attached is tied to actual work, even without a test selector."""
    return bool(links) and (not isinstance(links, dict) or (proposal and bool(links.get("files")))
                            or "counterexamples" in links
                            or any(links.get(k) for k in ("section", "tests", "verification")))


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


def identifiers(value, label):
    if (not isinstance(value, list) or not all(nonempty(v) and v == v.strip() for v in value)
            or len(set(value)) != len(value)):
        raise ValueError(f"{label} needs a list of distinct IDs")
    return set(value)


def decision_fields(item):
    """Keep the user's wording and any explicit target together in reviews and result rows."""
    return {key: item[key] for key in ("source", "text", "focus") if key in item}


def validate_comparison(comparison):
    """Keep evidence for a recommendation separate from requirement status and approval."""
    if (not has_text_fields(comparison, "gap", "direction")
            or comparison.keys() != {"current", "references", "gap", "direction"}):
        raise ValueError("comparison needs current, references, gap and direction")
    references = comparison["references"]
    if not isinstance(references, list) or not references:
        raise ValueError("comparison needs at least one user-specified reference")
    fields = [comparison["gap"], comparison["direction"]]
    for row in (comparison["current"], *references):
        if not has_text_fields(row, "source", "text") or row.keys() != {"source", "text"}:
            raise ValueError("each side of a comparison needs source and text")
        fields.extend(row.values())
    if any("\x00" in field for field in fields):
        raise ValueError("comparison needs plain Markdown text")


def validate_focus(focus):
    """Context for ambiguous corrections. Authority and guards live outside this description."""
    if not has_text_fields(focus, "target") or focus.keys() - FOCUS_IDENTITY - {"baseline", "aspect", "keep", "comparison"}:
        raise ValueError("focus needs a target and only entry, artifact, baseline, aspect, keep or comparison")
    if not all(nonempty(focus[k]) for k in focus.keys() - {"keep", "comparison"}):
        raise ValueError("focus descriptions must be nonempty strings")
    identifiers(focus.get("keep", []), "focus.keep")
    if "comparison" in focus:
        validate_comparison(focus["comparison"])


def validate_preliminary(plan, status):
    """A high-level proposal accompanies a confirmed need. It grants no authority."""
    if status != "confirmed":
        raise ValueError("preliminary design needs a confirmed requirement")
    if (not has_text_fields(plan, "flow", "modules") or plan.keys() - PRELIMINARY_FIELDS.keys()
            or any(not nonempty(text) or any(mark in text for mark in ("\x00", "```", "~~~"))
                   for text in plan.values())):
        raise ValueError("preliminary needs plain text flow, modules and optional rationale")


def validate_item(item):
    if not has_text_fields(item, *FIELDS):
        raise ValueError("source, text and status must be nonempty strings")
    if item["status"] not in STATUSES:
        raise ValueError("unknown requirement status")
    if "focus" in item:
        validate_focus(item["focus"])
    flows = identifiers(item.get("business_flows", []), "business_flows")
    if any(not re.fullmatch(r"B[0-9]{3,}", key) for key in flows):
        raise ValueError("business_flows needs distinct B001-style process IDs")
    if "preliminary" in item:
        validate_preliminary(item["preliminary"], item["status"])
    kind = item.get("kind", "outcome")
    if not nonempty(kind) or kind not in KINDS:
        raise ValueError("unknown requirement kind")
    if kind in PROPOSALS and item["status"] == "confirmed":
        raise ValueError("suggestions and inferences stay pending until explicitly adopted as outcome or guard")
    if "protects" in item and item["protects"] and kind != "guard":
        raise ValueError("only a guard can protect requirements")


def _validate_links(index, key, item, field, section):
    targets = identifiers(item.get(field, []), field)
    if key in targets:
        raise ValueError(f"{key}: self-reference creates a cycle")
    # A scoped packet can refer to retired IDs or protect additional out-of-scope
    # targets. Only the full checkpoint can verify those links and inbound guards.
    if section and field != "depends_on":
        targets.intersection_update(index)
    if unknown := targets - index.keys():
        raise ValueError(f"{key}: unknown {field}: {', '.join(sorted(unknown))}")
    if item["status"] != "excluded":
        for target in targets:
            retired = index[target]["status"] == "excluded"
            if field == "supersedes" and not retired:
                raise ValueError(f"{target}: already superseded by {key}")
            if field != "supersedes" and retired:
                raise ValueError(f"{key}: explicitly redirect {field} from excluded {target}")


def validate_graph(items, *, section=False):
    index = items_by_id(items)
    for item in index.values():
        validate_item(item)
    for key, item in index.items():
        for field in LINKS:
            _validate_links(index, key, item, field, section)
    try:
        TopologicalSorter(dependencies(index)).prepare()
        TopologicalSorter({k: v.get("supersedes", []) for k, v in index.items()}).prepare()
    except CycleError as error:
        raise ValueError("requirement cycle: " + " -> ".join(error.args[1])) from error
    return index


def _reserve(changes, existing):
    reserved = set(existing)
    for change in changes:
        if not isinstance(change, dict):
            raise ValueError("each change must be an object")
        if "new_id" not in change:
            continue
        key = change["new_id"]
        if ("id" in change or not nonempty(key) or not key.isprintable()
                or key != key.strip() or any(ch.isspace() for ch in key)):
            raise ValueError("use new_id for a stable ID without whitespace, not together with id")
        if key in reserved:
            raise ValueError(f"{key}: requirement ID already used")
        reserved.add(key)
    return reserved


def retire_item(item):
    retired = dict(item, status="excluded")
    retired.pop("preliminary", None)
    return retired


def _merge_focus(old, patch, rewritten):
    if any(old[k] != patch[k] for k in old.keys() & patch.keys() & FOCUS_IDENTITY) and old.keys() - patch.keys():
        raise ValueError("when changing targets, restate the whole focus or use another requirement")
    if "comparison" in old and "comparison" not in patch:
        if rewritten or any(old.get(k) != value for k, value in patch.items()):
            raise ValueError("recheck the comparison for the new scope or clear it with comparison: null")
    result = {**old, **patch}
    if "comparison" in patch and patch["comparison"] is None:
        result.pop("comparison")
    return result


def _amend(previous, change):
    if change.get("op") == "withdraw" and set(change) == {"id", "op", "source"}:
        return retire_item(dict(previous, source=change["source"]))
    if not FIELDS <= change.keys() or change.keys() - FIELDS - OPTIONAL - {"id"}:
        raise ValueError("each item needs source, text and status, and may specify an existing id")
    if "supersedes" in change and change["supersedes"] != previous.get("supersedes", []):
        raise ValueError("replacement history is immutable; use a new ID")
    result = {**previous, **change}
    patch = change.get("focus", {})
    if "focus" in previous and isinstance(patch, dict):
        rewritten = any(previous[k] != change[k] for k in ("source", "text"))
        result["focus"] = _merge_focus(previous["focus"], patch, rewritten)
    if result.get("preliminary") is None or (
            result["status"] != "confirmed" and result.get("preliminary") == previous.get("preliminary")):
        result.pop("preliminary", None)
    elif "preliminary" not in change and result != previous:
        raise ValueError("recheck the preliminary design for the new scope or clear it with preliminary: null")
    return result


def _addition(change, original, reserved, numbers):
    if change.keys() - FIELDS - OPTIONAL - {"new_id"}:
        raise ValueError("unexpected requirement fields")
    row = change.copy()
    key = row.pop("new_id", None)
    if key is None:
        key = next(name for name in numbers if name not in reserved)
        reserved.add(key)
    replaced = identifiers(row.get("supersedes", []), "supersedes")
    if replaced and (row.get("status") != "confirmed" or not replaced <= original.keys()
                     or any(original[k]["status"] == "excluded" for k in replaced)):
        raise ValueError("only confirmed new items can replace existing active IDs")
    return key, row, replaced


def apply_changes(checkpoint, changes):
    if not isinstance(changes, list) or not changes:
        raise ValueError("provide a nonempty JSON list of changed items")
    original = items_by_id(checkpoint["items"])
    updated = original.copy()
    reserved = _reserve(changes, original)
    touched, retire = set(), set()
    numbers = (f"R{i:03}" for i in count(1))
    for change in changes:
        if "id" in change:
            key = change["id"]
            if not nonempty(key) or key not in original or key in touched:
                raise ValueError("each updated id must exist and occur once per change list")
            touched.add(key)
            updated[key] = _amend(original[key], change)
            if original[key].get("kind") not in PROPOSALS and updated[key].get("kind") in PROPOSALS:
                raise ValueError(f"{key}: cannot reclassify a requirement or guard as a proposal")
            continue
        key, row, replaced = _addition(change, original, reserved, numbers)
        retire.update(replaced)
        updated[key] = dict(id=key, **row)
    for key in retire:
        if key in touched and updated[key].get("status") != "excluded":
            raise ValueError(f"{key}: cannot both amend and replace an active requirement")
        updated[key] = retire_item(updated[key])
    items = list(updated.values())
    validate_graph(items)
    return dict(checkpoint, items=items)


def dependencies(index):
    """An unqualified protection applies to all active outcomes, never to unrelated proposals."""
    result = {k: set(item.get("depends_on", ())) for k, item in index.items()}
    outcomes = {k for k, item in index.items()
                if item.get("kind", "outcome") == "outcome" and item["status"] != "excluded"}
    for key, item in index.items():
        if item.get("kind") != "guard" or item["status"] == "excluded":
            continue
        for target in item.get("protects") or outcomes:
            if target in result:
                result[target].add(key)
    return result


def closure(seeds, edges):
    found = set(seeds)
    stack = list(found)
    while stack:
        for node in edges.get(stack.pop(), ()):
            if node not in found:
                found.add(node)
                stack.append(node)
    return found


def blockers(index):
    """Resolve pending and deferred prerequisites once in dependency order."""
    graph = dependencies(index)
    waiting = {}
    for key in TopologicalSorter(graph).static_order():
        missing = set()
        for need in graph[key]:
            if index[need]["status"] != "confirmed":
                missing.add(need)
            missing.update(waiting.get(need, ()))
        if missing:
            waiting[key] = missing
    return {k: sorted(values) for k, values in waiting.items() if index[k]["status"] == "confirmed"}


def require_ready(items, selected=None, *, section=False):
    """Respect dependencies everywhere, including manual checklists without a task."""
    if not any(OPTIONAL.intersection(row) for row in items):
        return  # Legacy standalone acceptance maps may only carry an ID and status.
    index = validate_graph(items, section=section)
    for key, missing in blockers(index).items():
        if selected is None or key in selected:
            raise ValueError(f"{key}: unresolved dependencies or guards: {', '.join(missing)}")


def changed_ids(before, after):
    previous = items_by_id(before["items"])
    return {item["id"] for item in after["items"] if previous.get(item["id"]) != item}


def impacted(before, after, extra=()):
    """Include callers in BOTH versions even when an edge has just been removed."""
    changed = changed_ids(before, after) | set(extra)
    found = set(changed)
    for checkpoint in (before, after):
        reverse = defaultdict(set)
        for caller, needs in dependencies(items_by_id(checkpoint["items"])).items():
            for key in needs:
                reverse[key].add(caller)
        found.update(closure(changed, reverse))
    return found
