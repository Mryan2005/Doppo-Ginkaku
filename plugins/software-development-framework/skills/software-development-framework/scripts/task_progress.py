"""Local, read-only task recovery and provenance for development checks."""

from collections import Counter
import json
import os
import sqlite3
from uuid import UUID

from delivery_scope import scope_summary
from requirement_history import checkpoint_delta, read_checkpoint as checkpoint, task_directory, validate_revision
from project_context import check_project_context
from project_state import project_directory, read_state, update_state
from requirement_graph import blockers, impacted, require_ready, validate_graph
from review_io import digest, distinct_sessions, fingerprint, local_path as checked_path, nonempty, unique_keys
from verify_stability import file_snapshot, repository, verification_basis


def local_project(project):
    if os.environ.get("SDF_ISOLATED_REVIEW") == "1":
        raise ValueError("isolated roles cannot access task progress")
    project = checked_path(project)
    if not project.is_dir():
        raise ValueError("expected a local project directory")
    return project.resolve()


def _store(directory):
    path = checked_path(directory / "progress" / "state.sqlite3")
    for suffix in ("-wal", "-shm", "-journal"):
        checked_path(path.with_name(path.name + suffix))
    return path


def progress(directory):
    try:
        version, state = read_state(_store(directory), "evidence")
    except sqlite3.Error as error:
        raise ValueError("unreadable task progress") from error
    return _decode(directory, version, state)


def _decode(directory, version, state):
    if version == 0:
        return {"self_tests": {}, "independent": {}}
    if (not isinstance(state, dict) or state.get("task") != directory.name
            or state.get("project_id") != directory.parent.name or state.get("version") != version
            or state.get("sha256") != fingerprint(state.get("data"))):
        raise ValueError("task progress does not match this project, task or revision")
    data = state["data"]
    reports = data.pop("reports")
    data["independent"] = {key: reports[ref] for key, ref in data["independent"].items()}
    return data


def _encode(directory, version, data):
    # One shared snapshot per independent run, even for a large full checklist.
    data = dict(data, reports={row["reference"]: row for row in data["independent"].values()},
                independent={key: row["reference"] for key, row in data["independent"].items()})
    return dict(task=directory.name, project_id=directory.parent.name, version=version + 1,
                sha256=fingerprint(data), data=data)


def save_rows(directory, group, rows, *, expected=None):
    """Merge other tests' results and reject a stale writer for the same requirement."""
    def merge(version, state):
        data = _decode(directory, version, state)
        current = data[group]
        if expected and any(current.get(key) != prior for key, prior in expected.items()):
            raise ValueError("the same requirement has a newer development check")
        current.update(rows)
        return _encode(directory, version, data)

    try:
        update_state(_store(directory), "evidence", merge)
    except sqlite3.Error as error:
        raise ValueError("cannot save task progress") from error


def _changes(directory, current, rows):
    """Walk intervening revisions so changing an item back cannot revive old evidence."""
    revision = current["revision"]
    oldest = min((row["revision"] for row in rows), default=revision)
    if oldest < 0 or oldest > revision:
        raise ValueError("invalid evidence revision")
    changes, fingerprints, context_revision = {}, {revision: fingerprint(current)}, None
    after = current
    previous = None
    for number in reversed(range(min(oldest, max(0, revision - 1)), revision)):
        before = checkpoint(directory, number)
        if previous is None:
            previous = before
        if context_revision is None and before.get("wish_context") != after.get("wish_context"):
            context_revision = number + 1
        for key in impacted(before, after):
            changes.setdefault(key, number + 1)
        fingerprints[number] = fingerprint(before)
        after = before
    return checkpoint_delta(previous or current, current), changes, fingerprints, context_revision


def _file_reasons(project, row, files):
    reasons = [f"{name} changed" for name, expected in row["files"].items() if expected != files[name]]
    try:
        check_project_context(project, row)
    except (OSError, ValueError):
        reasons.append("project context changed")
    return reasons


def _describe(key, row, repo, file_reasons, changes, fingerprints, context_revision):
    revision = row["revision"]
    reasons = []
    if context_revision and context_revision > revision:
        reasons.append(f"project context changed in revision {context_revision}")
    if fingerprints.get(revision) != row["intake"]:
        reasons.append("intake history changed")
    if changes.get(key, 0) > revision:
        reasons.append(f"requirement or prerequisite changed in revision {changes[key]}")
    if repo["branch"] != row["repository"]["branch"]:
        reasons.append("branch changed")
    if repo["head"] != row["repository"]["head"]:
        reasons.append("Git revision changed")
    reasons.extend(file_reasons)
    summary = dict(state=row["state"], revision=revision, reference=row.get("reference"))
    summary.update({field: row[field] for field in ("partial", "selectors") if field in row})
    if reasons:
        summary.update(state="stale", previous_state=row["state"], reason=", ".join(reasons))
    return summary


def _next_step(key, item, blocked, check, previous, revision):
    if item["status"] == "pending":
        return "pending"
    if item["status"] != "confirmed":
        return None
    if key in blocked:
        return "blocked by " + ", ".join(blocked[key])
    if (previous and previous["state"] == "independent_history" and previous["revision"] == revision
            and check["state"] not in {"failed", "incomplete", "stale"}):
        scope = "scope" if previous["partial"] else "task"
        return f"previous {scope} verified; reverify for a new delivery"
    if check["state"] != "self_test_passed" or check["revision"] != revision:
        return "check implementation"
    return "verify before delivery"


def _evidence_reader(directory, current, data, project):
    # Read each file and independent report once even if it covers the whole project.
    rows = {id(row): row for group in data.values() for row in group.values()}
    delta, changes, fingerprints, context_revision = _changes(directory, current, rows.values())
    repo = repository(project)
    files = file_snapshot(project, {name for row in rows.values() for name in row["files"]})
    file_reasons = {i: _file_reasons(project, row, files) for i, row in rows.items()}

    def describe(key, row):
        return _describe(key, row, repo, file_reasons[id(row)], changes, fingerprints, context_revision)

    return delta, repo, describe


def _brief(result, index, delta, evidence, independent, todo):
    stale = {k for group in (evidence, independent) for k, v in group.items() if v["state"] == "stale"}
    return dict(result, counts=Counter(row["status"] for row in index.values()),
                changed=[change["after"]["id"] for change in delta["changes"]],
                stale=sorted(stale), todo=Counter(todo.values()))


def status(project, directory, current, brief=False):
    index = validate_graph(current["items"])
    blocked = blockers(index)
    data = progress(directory)
    delta, repo, describe = _evidence_reader(directory, current, data, project)
    evidence, independent, todo = {}, {}, {}
    for key, item in index.items():
        for target, kind in ((evidence, "self_tests"), (independent, "independent")):
            row = data[kind].get(key)
            if row:
                target[key] = describe(key, row)
        evidence.setdefault(key, dict(state="unknown", reason="no development check recorded"))
        step = _next_step(key, item, blocked, evidence[key], independent.get(key), current["revision"])
        if step:
            todo[key] = step
    if current != checkpoint(directory):
        raise ValueError("intake changed while reading progress")
    result = dict(task=current["task"], revision=current["revision"], repository=repo,
                  context_changed=delta["context_changed"], delivery_verified=False, scope_verified=False)
    if brief:
        return _brief(result, index, delta, evidence, independent, todo)
    return dict(result, items=current["items"], changes=delta["changes"], evidence=evidence,
                independent=independent, todo=todo)


def _check_coverage_scope(report, current, index, rows, covered):
    partial = "delivery_scope" in report
    full = not partial
    if not covered or report.get("scope_verified") is not partial or report.get("delivery_verified") is not full:
        raise ValueError("verification coverage differs from the task scope")
    if partial:
        packet = dict(report, requirements=[index[key] for key in rows])
        summary = scope_summary(packet, current)
        if any(report.get(name) != value for name, value in summary.items()):
            raise ValueError("partial verification does not match the selected and remaining requirements")
    elif ("remaining" in report or rows.keys() != index.keys()
          or any(i["status"] == "pending" for i in index.values())):
        raise ValueError("full verification must cover the whole checklist")


def _coverage(report, directory, current):
    index = validate_graph(current["items"])
    if (not isinstance(report, dict) or report.get("project_id") != directory.parent.name
            or report.get("task") != directory.name or report.get("verification") != "independent"
            or report.get("verdict") != "pass" or report.get("rerun") is not True
            or report.get("diagnostics") != [] or not distinct_sessions(report.get("verifier"), report.get("developer"))):
        raise ValueError("expected a passing independent rerun for this project and task")
    validate_revision(report.get("intake_revision"), current, "verification")
    rows = report.get("requirements")
    if not isinstance(rows, dict) or not rows or not rows.keys() <= index.keys():
        raise ValueError("invalid verification scope")
    confirmed = {key for key, item in index.items() if item["status"] == "confirmed"}
    covered = confirmed.intersection(rows)
    _check_coverage_scope(report, current, index, rows, covered)
    for key, row in rows.items():
        item = index[key]
        expected = "passed" if key in covered else item["status"]
        if (not isinstance(row, dict) or row.get("status") != expected
                or any(row.get(field) != item[field] for field in ("source", "text"))):
            raise ValueError(f"verification differs from {key}")
        validate_revision(row.get("revision"), current, key)
    require_ready(current["items"], covered)
    return covered


def record(args, project, directory, current):
    """Keep a historical receipt reference only. This does not confer approval or verification."""
    validate_revision(args.revision, current, "progress")
    raw = checked_path(args.verification).read_bytes()
    report = json.loads(raw, object_pairs_hook=unique_keys)
    covered = _coverage(report, directory, current)
    check_project_context(project, report)
    snapshot = report.get("snapshot")
    if not isinstance(snapshot, dict) or not any(snapshot.values()):
        raise ValueError("missing verification snapshot")
    tests = report.get("test_files")
    if not isinstance(tests, dict) or not tests:
        raise ValueError("missing independent test results")
    for name, test in tests.items():
        if (not isinstance(test, dict) or test.get("status") != "passed" or test.get("test_exit_code") != 0
                or not nonempty(test.get("sha256"))):
            raise ValueError(f"missing passing test evidence for {name}")
        if not name.startswith("@") and snapshot.setdefault(name, test["sha256"]) != test["sha256"]:
            raise ValueError(f"independent test differs from the reviewed file: {name}")
    files = file_snapshot(project, snapshot)
    repo = repository(project)
    stability = report.get("stability")
    if (not isinstance(stability, dict) or stability.get("status") != "passed"
            or stability.get("basis_sha256") != verification_basis(repo, files, report)
            or {k: v["sha256"] for k, v in files.items()} != snapshot):
        raise ValueError("verification basis changed or missing; rerun on this branch and file snapshot")
    row = dict(state="independent_history", revision=args.revision, reference=digest(raw),
               repository=repo, files=files, intake=fingerprint(current), partial=report["scope_verified"])
    if "project_context" in report:
        row["project_context"] = report["project_context"]
    if current != checkpoint(directory):
        raise ValueError("intake changed while recording progress")
    save_rows(directory, "independent", dict.fromkeys(covered, row))
    return dict(task=directory.name, revision=args.revision, recorded=sorted(covered), reference=digest(raw),
                delivery_verified=False, scope_verified=False)


def run(args):
    project = local_project(args.project)
    if args.task is None:
        root = checked_path(project_directory(project, "intake"))
        candidates = []
        for directory in sorted(root.iterdir()) if root.exists() else []:
            try:
                task = str(UUID(directory.name))
            except ValueError:
                continue
            if task == directory.name:
                candidates.append(dict(task=task, revision=checkpoint(directory)["revision"]))
        if len(candidates) != 1:
            return dict(candidates=candidates, state="ambiguous" if candidates else "unknown")
        args.task = candidates[0]["task"]
    directory = task_directory(project, args.task)
    current = checkpoint(directory)
    if args.command == "record":
        return record(args, project, directory, current)
    return status(project, directory, current, args.brief)
