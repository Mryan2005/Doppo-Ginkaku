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
from requirement_graph import (advisory_ids, blockers, decision_fields, impacted, require_ready,
                               requirement_counts, validate_graph)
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
    runs = data.pop("runs", None)
    for key, checks in data["self_tests"].items():
        if runs is None:
            # Older records did not identify the environment separately. Keep the
            # original verdict, but never guess its environment or reuse it.
            data["self_tests"][key] = [
                dict(selector=name, environment_sha256=None, state=checks["state"], outcome="legacy",
                     reference=checks.get("reference"), basis=checks) for name in checks["selectors"]
            ]
        else:
            for check in checks:
                check["basis"] = runs[check["basis"]]
    return data


def _encode(directory, version, data):
    # Store each run's snapshot once, regardless of how many assertions it covers.
    tests = data["self_tests"]
    runs = {c["basis"]["run"]: c["basis"] for checks in tests.values() for c in checks}
    refs = {key: [dict(c, basis=c["basis"]["run"]) for c in checks] for key, checks in tests.items()}
    data = dict(data, self_tests=refs, runs=runs,
                reports={row["reference"]: row for row in data["independent"].values()},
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


def evidence_changes(directory, current, rows):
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
    summary.update({field: row[field] for field in ("partial", "selector", "environment_sha256", "outcome")
                    if field in row})
    if reasons:
        summary.update(state="stale", previous_state=row["state"], reason=", ".join(reasons))
    return summary


def current_history(check, previous, revision):
    return (previous and previous["state"] == "independent_history" and previous["revision"] == revision
            and check["state"] not in {"failed", "incomplete", "stale"})


def _next_step(key, item, blocked, check, previous, revision, advisory):
    if item["status"] == "pending":
        return None if key in advisory else "pending"
    if item["status"] != "confirmed":
        return None
    if key in blocked:
        return "blocked by " + ", ".join(blocked[key])
    if current_history(check, previous, revision):
        scope = "scope" if previous["partial"] else "task"
        return f"previous {scope} verified; reverify for a new delivery"
    if check["state"] != "self_test_passed" or check["revision"] != revision:
        return "check implementation"
    return "verify before delivery"


def _evidence_reader(directory, current, data, project):
    # Read each file and report once even if it covers the whole project.
    rows = {id(row): row for row in data["independent"].values()}
    rows.update({id(c["basis"]): c["basis"] for checks in data["self_tests"].values() for c in checks})
    delta, changes, fingerprints, context_revision = evidence_changes(directory, current, rows.values())
    repo = repository(project)
    files = file_snapshot(project, {name for row in rows.values() for name in row["files"]})
    file_reasons = {i: _file_reasons(project, row, files) for i, row in rows.items()}

    def describe(key, row):
        basis = row.get("basis", row)
        return _describe(key, {**basis, **row}, repo, file_reasons[id(basis)], changes, fingerprints, context_revision)

    return delta, repo, describe


def _summarize(checks):
    if not checks:
        return dict(state="unknown", checks=[], reason="no development check recorded")
    latest = max(row["revision"] for row in checks)
    for row in checks:
        if row["revision"] < latest and row["state"] == "self_test_passed":
            row.update(previous_state=row["state"], state="stale", reason="not repeated for the newer revision")
    # Only the complete set can be green. Keep every reason and original outcome
    # in the details, including stale checks next to a current failure.
    priority = ("failed", "stale", "incomplete", "self_test_passed")
    worst = min(checks, key=lambda row: priority.index(row["state"]))
    refs = {c["reference"] for c in checks}
    summary = {k: worst[k] for k in ("state", "revision", "reason", "previous_state") if k in worst}
    return dict(summary, checks=checks, selectors=sorted({c["selector"] for c in checks}),
                reference=worst["reference"] if len(refs) == 1 else None)


def _brief(result, index, delta, evidence, independent, todo):
    stale = {k for group in (evidence, independent) for k, v in group.items() if v["state"] == "stale"}
    stale.update(k for k, v in evidence.items() if any(c["state"] == "stale" for c in v["checks"]))
    return dict(result, counts=requirement_counts(index, set(result.get("advisory", ()))),
                changed=[change["after"]["id"] for change in delta["changes"]],
                stale=sorted(stale), todo=Counter(todo.values()))


def status(project, directory, current, brief=False, *, include_blockers=False):
    index = validate_graph(current["items"])
    advisory = advisory_ids(current["items"])
    blocked = blockers(index)
    data = progress(directory)
    delta, repo, describe = _evidence_reader(directory, current, data, project)
    evidence, independent, todo = {}, {}, {}
    for key, item in index.items():
        evidence[key] = _summarize([describe(key, row) for row in data["self_tests"].get(key, [])])
        if key in data["independent"]:
            independent[key] = describe(key, data["independent"][key])
        step = _next_step(key, item, blocked, evidence[key], independent.get(key), current["revision"], advisory)
        if step:
            todo[key] = step
    if current != checkpoint(directory):
        raise ValueError("intake changed while reading progress")
    result = dict(task=current["task"], revision=current["revision"], repository=repo,
                  context_changed=delta["context_changed"], delivery_verified=False, scope_verified=False)
    if advisory:
        result["advisory"] = sorted(advisory)
    if brief:
        return _brief(result, index, delta, evidence, independent, todo)
    if include_blockers:
        result["blocked"] = blocked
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
        if "advisory" in report or any(report.get(name) != value for name, value in summary.items()):
            raise ValueError("partial verification does not match the selected and remaining requirements")
    else:
        advisory = advisory_ids(current["items"])
        if ("remaining" in report or rows.keys() != index.keys()
                or report.get("advisory", []) != sorted(advisory)
                or any(i["status"] == "pending" and key not in advisory for key, i in index.items())):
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
                or decision_fields(row) != decision_fields(item)):
            raise ValueError(f"verification differs from {key}")
        if expected == "pending" and any(row.get(field) for field in ("assertions", "tests", "implementation", "observation")):
            raise ValueError(f"{key}: proposals cannot have verification evidence")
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


def task_directories(project):
    root = checked_path(project_directory(project, "intake"))
    for directory in sorted(root.iterdir()) if root.exists() else []:
        try:
            task = str(UUID(directory.name))
        except ValueError:
            continue
        if task == directory.name:
            yield checked_path(directory)


def run(args):
    project = local_project(args.project)
    if args.task is None:
        candidates = [dict(task=d.name, revision=checkpoint(d)["revision"]) for d in task_directories(project)]
        if len(candidates) != 1:
            return dict(candidates=candidates, state="ambiguous" if candidates else "unknown")
        args.task = candidates[0]["task"]
    directory = task_directory(project, args.task)
    current = checkpoint(directory)
    if args.command == "record":
        return record(args, project, directory, current)
    return status(project, directory, current, args.brief)
