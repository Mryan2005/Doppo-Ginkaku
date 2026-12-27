"""Resolve static regression gaps against the independent verifier's own evidence."""

from dev_snapshot import project_relative_file
from review_io import fingerprint, has_text_fields, read_json


def _saved_design(handoff, snapshot, name):
    if (handoff and name == handoff.get("design_file") and name.endswith(".md")
            and snapshot.get(name) and snapshot[name] == handoff["design_sha256"]):
        return dict(status="unrelated", reason="Exact saved copy of the approved design",
                    evidence=name, sha256=snapshot[name], source="handoff")


def _exclusion(root, name, decision, snapshot):
    if not has_text_fields(decision, "evidence"):
        raise ValueError("supply a file:line reference for the exclusion")
    path, _, line = decision["evidence"].rpartition(":")
    target = root / project_relative_file(path)
    deleted = name in snapshot and snapshot[name] is None
    if ((path != name and not (deleted and path in snapshot))
            or path != target.relative_to(root).as_posix() or target.resolve() != target
            or not target.is_file() or not line.isdecimal()):
        raise ValueError("reference a current line in the gap file or, for a deletion, the reviewed snapshot")
    lines = target.read_text(encoding="utf-8-sig").splitlines()
    if not 1 <= int(line) <= len(lines) or not lines[int(line) - 1].strip():
        raise ValueError("exclusion evidence points to a blank or missing line")
    return dict(status="unrelated", reason=decision["reason"], evidence=decision["evidence"])


def _coverage(report, results, decision):
    if not has_text_fields(decision, "requirement", "selector"):
        raise ValueError("identify a requirement and an independent JUnit selector")
    key, selector = decision["requirement"], decision["selector"]
    row = report["requirements"].get(key, {})
    assertion = row.get("assertions", {}).get(selector)
    if not assertion:
        raise ValueError("assertion not present in this independent map")
    name = assertion["file"]
    if results[name].get(selector) != "passed" or report["test_files"][name]["status"] != "passed":
        raise ValueError("independent assertion or test file did not pass")
    return dict(status="covered", reason=decision["reason"], requirement=key, selector=selector, file=name)


def _review_key(args, report):
    # Exclude the decision file itself and transient paths/timings from the next run.
    fields = ("project_id", "project_context", "task", "intake_revision", "delivery_scope",
              "verifier", "developer", "mode", "base_revision", "regression", "snapshot")
    inputs = {key: report[key] for key in fields if key in report}
    sources = {key: sha for key, sha in report.get("evidence_sha256", {}).items() if key != "gap_review"}
    tests = {name: run["sha256"] for name, run in report.get("test_files", {}).items()}
    return fingerprint([inputs, sources, tests, getattr(args, "command", [])])


def _decisions(path, revision, key, gaps):
    if not path:
        return {}
    data = read_json(path)
    if not isinstance(data, dict) or data.get("revision") != revision:
        raise ValueError("gap review needs the current project_context revision")
    if data.get("basis_sha256") != key:
        raise ValueError("gap review differs from the current task, scope, plan or verification inputs")
    decisions = data.get("gaps")
    if not isinstance(decisions, dict) or decisions.keys() - set(gaps):
        raise ValueError("expected a mapping of current regression gaps only")
    return decisions


def _decision(name, decisions, args, report, handoff, results):
    if name not in decisions:
        approved = _saved_design(handoff, report["snapshot"], name)
        if approved:
            return approved
    decision = decisions.get(name)
    if not has_text_fields(decision, "status", "reason"):
        raise ValueError("supply --gap-review with a decision and reason")
    if decision["status"] == "covered":
        return _coverage(report, results, decision)
    if decision["status"] == "unrelated":
        return _exclusion(args.project.resolve(), name, decision, report["snapshot"])
    raise ValueError("expected covered or unrelated")


def review_gaps(args, report, handoff, results):
    """A missing decision never suppresses a regression test or hides its failure."""
    gaps = report["regression"]["gaps"]
    key = _review_key(args, report)
    summary = report["gap_review"] = dict(basis_sha256=key, covered={}, unrelated={}, unverified={})
    try:
        decisions = _decisions(getattr(args, "gap_review", None), report["project_context"]["revision"], key, gaps)
    except (ValueError, OSError) as error:
        report["diagnostics"].append(str(error))
        decisions = {}
    for name in gaps:
        try:
            evidence = _decision(name, decisions, args, report, handoff, results)
            summary[evidence["status"]][name] = evidence
        except (OSError, ValueError) as error:
            summary["unverified"][name] = str(error)
            report["diagnostics"].append(f"unverified regression gap {name}: {error}")
