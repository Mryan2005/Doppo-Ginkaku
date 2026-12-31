"""Run a verifier's own assertions and every affected test file against the current project."""

from collections import Counter
from pathlib import Path
import sys
from xml.etree.ElementTree import ParseError

from counterexamples import independent_observations
from design_intake import items_by_id, read_checkpoint, task_directory
from dev_handoff import design_sessions
from dev_scope import reviewed_change
from dev_snapshot import project_relative_file
from project_context import check_project_context, workspace_module
from requirement_graph import decision_fields, requirement_counts
from review_dev_change import check_current_evidence
from review_io import digest, distinct_sessions, has_text_fields, local_path, nonempty, read_json
from verify_dev_coverage import run_tests
from verify_gaps import review_gaps
from verify_stability import stable_inputs


def evidence_hashes(args):
    fields = ("packet", "requirements", "handoff", "design", "map", "junit", "review",
              "independent_map", "regression_plan", "gap_review")
    return {key: digest(path.read_bytes()) for key in fields if (path := getattr(args, key, None))}


def check_sessions(args, handoff, review):
    sessions = [args.developer, args.independent]
    if handoff:
        sessions.extend(design_sessions(handoff))
    if "hidden" in review:
        sessions.append(review["hidden"]["author"])
    sessions.extend(row["review_thread"] for row in review.get("reviews", {}).values())
    if not distinct_sessions(*sessions):
        raise ValueError("independent verification needs distinct verifier, developer, design, test and review sessions")


def regular_file(root, name):
    path = root / project_relative_file(name)
    if path.relative_to(root).as_posix() != name or path.resolve() != path or not path.is_file():
        raise ValueError(f"expected a regular file in the declared scope: {name}")
    return path


def _implementation_files(root, key, locations, snapshot):
    if not isinstance(locations, list) or not locations or not all(map(nonempty, locations)):
        raise ValueError(f"{key}: identify the current implementation with file:line references")
    for location in locations:
        name, _, number = location.rpartition(":")
        if not number.isdecimal() or not snapshot.get(name):
            raise ValueError(f"{key}: expected an implementation line in the reviewed snapshot: {location}")
        lines = regular_file(root, name).read_text(encoding="utf-8-sig").splitlines()
        if not 1 <= int(number) <= len(lines) or not lines[int(number) - 1].strip():
            raise ValueError(f"{key}: invalid or blank implementation line: {location}")
        yield name


def _independent_cases(key, acceptance, assertions, row):
    if pairs := acceptance.get("counterexamples", {}).get(key):
        linked = independent_observations(key, pairs, acceptance["requirements"][key]["cases"], assertions)
        row["counterexamples"] = pairs
        for selector, name in linked.items():
            row["assertions"][selector]["case"] = name


def check_mapping(root, mapping, rows, snapshot, acceptance=None):
    confirmed = {key for key, row in rows.items() if row["status"] == "unverified"}
    if not isinstance(mapping, dict) or set(mapping) != confirmed:
        raise ValueError("independent map must cover exactly the confirmed requirements")
    sources, tests = set(), set()
    for key, entry in mapping.items():
        if not isinstance(entry, dict):
            raise ValueError(f"{key}: expected an independent map entry")
        locations = entry.get("implementation")
        assertions = entry.get("assertions")
        sources.update(_implementation_files(root, key, locations, snapshot))
        if not isinstance(assertions, dict) or not assertions:
            raise ValueError(f"{key}: supply independent assertions")
        for selector, assertion in assertions.items():
            if not nonempty(selector) or not has_text_fields(assertion, "file", "expected"):
                raise ValueError(f"{key}: each assertion needs a JUnit selector, file and expected behavior")
            tests.add(assertion["file"])
        rows[key].update(implementation=locations, assertions={
            selector: dict(file=assertion["file"], expected=assertion["expected"], result="unverified")
            for selector, assertion in assertions.items()
        })
        _independent_cases(key, acceptance or {}, assertions, rows[key])
    return sources, tests


def _read_regression_plan(root, path):
    page = read_json(path)
    if page.get("stage") != "verify" or "project_context" not in page:
        raise ValueError("use a project-map context --stage verify regression plan")
    check_project_context(root, page)
    plan = page["regression"]
    tests, changed = plan["tests"], plan["changed"]
    if (not isinstance(tests, list) or not isinstance(changed, list) or not changed
            or not all(map(nonempty, tests + changed)) or type(plan["total"]) is not int
            or plan["truncated"] is not False or plan["total"] != len(tests)):
        raise ValueError("incomplete or truncated regression plan; export all affected tests")
    return page, plan


def _record_regression(report, plan, snapshot):
    missing = set(plan["changed"]) - snapshot
    if missing:
        raise ValueError("reviewed snapshot omits changed files: " + ", ".join(sorted(missing)))
    report["regression"] = plan
    if plan["gapCount"]:
        report["warnings"] = ["Static analysis has gaps; manually check the affected behaviors and tests."]


def _include_reviewed_sources(root, plan, required, mapped_tests, index):
    """A snapshot also pins unchanged dependencies. Require evidence before running extra suites."""
    from pm_regression import regression_plan
    changed = set(plan["changed"])
    if required <= changed:
        return plan
    full = regression_plan(root, sorted(required | changed), sys.maxsize, index=index)
    omitted = set(full["tests"]) - set(plan["tests"]) - set(mapped_tests)
    if omitted:
        raise ValueError(f"Unconfirmed scope for {len(omitted)} snapshot tests. Check the edit baseline or "
                         "supply a reviewed --regression-plan: " + ", ".join(sorted(omitted)[:5]))
    return full


def _change_basis(root, base, acceptance, report):
    from pm_regression import git_changes
    if base:
        report.update(base_revision=base, git_changes=sorted(git_changes(root, base)))
    if "edit_scope" in acceptance:
        return "edit_scope", set(acceptance["edit_scope"]["changed"])
    return "git", set(report.get("git_changes", ()))


def project_scope(args, report, acceptance, base, *, implementation=(), mapped_tests=()):
    """Rebuild the plan locally. The map pin alone does not bind the supplied list of tests."""
    root = args.project.resolve(strict=True)
    directory = str(Path(__file__).resolve().parents[2] / "project-map" / "scripts")
    sys.path.insert(0, directory)
    try:
        from pm_index import SourceIndex
        from pm_workspace import sources, workspace
        from pm_regression import regression_plan
    finally:
        sys.path.remove(directory)
    basis, actual = _change_basis(root, base, acceptance, report)
    snapshot = set(acceptance["snapshot"])
    if args.regression_plan:
        page, plan = _read_regression_plan(root, args.regression_plan)
        tests, changed = plan["tests"], plan["changed"]
        planned = set(changed)
        if missing := actual - planned:
            raise ValueError("regression plan omits changed files: " + ", ".join(sorted(missing)))
        if (basis == "edit_scope" or base) and (extra := planned - actual):
            raise ValueError("regression plan includes unchanged files: " + ", ".join(sorted(extra)[:5]))
        index = SourceIndex(root, sources(root))
        if plan != regression_plan(root, changed, max(1, len(tests)), index=index):
            raise ValueError("regression plan differs from current affected tests")
        report["regression_basis"] = "plan"
        report["project_context"] = page["project_context"]
    else:
        report["project_context"] = acceptance.get("project_context") or workspace(root)[0]
        report["regression_basis"] = basis if actual else "snapshot"
        seeds = actual or (snapshot & (set(implementation) | set(mapped_tests)))
        if not seeds:
            raise ValueError("Need verified changes or independent source locations for regression planning")
        index = SourceIndex(root, sources(root))
        plan = regression_plan(root, sorted(seeds), sys.maxsize, index=index)
    if not actual:
        plan = _include_reviewed_sources(root, plan, snapshot | set(implementation), mapped_tests, index)
    _record_regression(report, plan, snapshot)
    if plan["gapCount"]:
        # Unindexed configuration and fixtures still contribute to the gap review revision.
        extra = set(report["project_context"]["files"])
        extra.update(name for name, value in acceptance["snapshot"].items() if value is not None)
        check_project_context(root, report)
        report["project_context"] = workspace(root, extra)[0]
    return set(plan["tests"])


def test_files(args, names):
    project = args.project.resolve(strict=True)
    folder = args.independent_map.resolve(strict=True).parent
    paths = {}
    for name in sorted(names):
        if name.startswith("@"):
            path = regular_file(folder, name[1:])
            if path.is_relative_to(project):
                raise ValueError("keep verifier probes outside the project")
        else:
            path = regular_file(project, name)
        paths[name] = path
    return paths


def run_file(args, name, path, report, project):
    command = [str(path) if arg == "{tests}" else arg for arg in args.command]
    run = report["test_files"][name] = {"sha256": digest(path.read_bytes())}
    try:
        results, failed = run_tests(project, command, run, private=True, strict=True)
    except (OSError, ValueError, ParseError) as error:
        run["diagnostic"] = str(error)
        results, failed = {}, False
    run["outcomes"] = Counter(results.values())
    if failed:
        run["status"] = "failed"
    elif not results or run.get("test_exit_code") != 0 or set(results.values()) != {"passed"}:
        run["status"] = "unverified"
    else:
        run["status"] = "passed"
    if run["status"] != "passed":
        reason = run.get("diagnostic") or f"exit {run.get('test_exit_code')}, outcomes {dict(run['outcomes'])}"
        report["diagnostics"].append(f"{name}: {reason}")
    return results


def _record_requirement(report, results, key, row):
    for selector, assertion in row["assertions"].items():
        assertion["result"] = results[assertion["file"]].get(selector, "missing")
        if assertion["result"] != "passed":
            report["diagnostics"].append(f"{key}: {selector} {assertion['result']}")
        if assertion["result"] == "missing":
            report["test_files"][assertion["file"]]["selector_examples"] = list(results[assertion["file"]])[:8]
    states = {assertion["result"] for assertion in row["assertions"].values()}
    if "failed" in states:
        row["status"] = "failed"
    elif states == {"passed"} and all(report["test_files"][a["file"]]["status"] == "passed"
                                       for a in row["assertions"].values()):
        row["status"] = "passed"


def record_assertions(report, results):
    """Count a requirement only if its selectors and their entire test files passed."""
    rows = report["requirements"]
    for key, row in rows.items():
        if "assertions" not in row:
            continue
        _record_requirement(report, results, key, row)
    report["counts"] = requirement_counts(rows, set(report.get("advisory", ())))
    if any(run["status"] == "failed" for run in report["test_files"].values()):
        report["verdict"] = "fail"
    elif not report["diagnostics"] and report["counts"]["passed"] == report["confirmed"]:
        report["verdict"] = "pass"


def _fingerprints(args, report, paths):
    root = args.project.resolve()
    pin, manifest = workspace_module().manifest(root, report["project_context"]["files"])
    if pin != report["project_context"]:
        raise ValueError("project context changed during regression planning")
    files = {root / name: value for name, value in manifest.items()}
    files.update({root / name: value for name, value in report["snapshot"].items()})
    for path in paths.values():
        if path not in files:
            files[path] = digest(path.read_bytes())
    for key, value in report["evidence_sha256"].items():
        files[local_path(getattr(args, key))] = value
    return files


def _current_items(args, acceptance, handoff, items):
    if not (task := acceptance.get("task")):
        return
    current = read_checkpoint(task_directory(args.project, task))
    if current["revision"] != acceptance["intake_revision"]:
        raise ValueError("the original checklist revision changed during verification")
    selected = current["items"]
    if handoff and "delivery_scope" in handoff:
        indexed = items_by_id(selected)
        selected = [indexed[key] for key in handoff["delivery_scope"]]
    if selected != items:
        raise ValueError("the original checklist changed during verification")


def _check_git_basis(args, report):
    if "base_revision" not in report:
        return
    # Imported by project_scope from the sibling project-map scripts.
    from pm_regression import git_changes
    base = report["base_revision"]
    commit, diff = reviewed_change(args, base, report)
    if (commit != base or digest(diff.encode()) != read_json(args.review)["diff_sha256"]
            or git_changes(args.project, base) != report["git_changes"]):
        raise ValueError("Git baseline or changes differ from the independent review")


def rerun_tests(args, report, packet, items, tests):
    """Keep the rerun and all post-run integrity checks together."""
    root = args.project.resolve(strict=True)
    paths = test_files(args, tests)
    files = _fingerprints(args, report, paths)
    acceptance = packet["acceptance"]
    if task := acceptance.get("task"):
        checkpoint = task_directory(root, task) / f"{acceptance['intake_revision']:012}.json"
        files[checkpoint] = digest(checkpoint.read_bytes())
    results = {}
    with stable_inputs(root, files, report) as (project, check):
        for name, original in paths.items():
            path = original if name.startswith("@") else project / name
            check(original, path)
            try:
                results[name] = run_file(args, name, path, report, project)
            finally:
                check(original, path)
        report["rerun"] = all("test_exit_code" in run for run in report["test_files"].values())
        if evidence_hashes(args) != report["evidence_sha256"]:
            raise ValueError("verification inputs changed during execution")
        handoff, _ = check_current_evidence(args, packet)
        _check_git_basis(args, report)
        _current_items(args, acceptance, handoff, items)
        check_project_context(root, report)
        review_gaps(args, report, handoff, results)
    return results


def _independent_requirements(args, report, acceptance, items):
    task = acceptance.get("task")
    revision = acceptance["intake_revision"] if task else report["evidence_sha256"].get("requirements", args.handoff_sha256)
    rows = report["requirements"] = {
        item["id"]: dict(**decision_fields(item), revision=revision,
                         status="unverified" if item["status"] == "confirmed" else item["status"])
        for item in items
    }
    report.update(verifier=args.independent, developer=args.developer, test_files={}, task=task,
                  snapshot=acceptance["snapshot"],
                  counts=requirement_counts(rows, set(report.get("advisory", ()))))
    return rows


def run_independent(args, report, packet, items, handoff):
    acceptance = packet["acceptance"]
    rows = _independent_requirements(args, report, acceptance, items)
    review = read_json(args.review) if args.review else {}
    check_sessions(args, handoff, review)
    if handoff:
        report["design_sessions"] = {"design": handoff["designer"], **handoff.get("design_reviews", {})}
    if "hidden" in review:
        report["test_author"] = review["hidden"]["author"]
    if not args.independent_map:
        raise ValueError("provide the verifier's --independent-map")
    if (args.command[1:].count("{tests}") != 1
            or not any("{junit}" in arg for arg in args.command[1:])):
        raise ValueError("provide a trusted test command with {tests} and {junit} after --")
    sources, tests = check_mapping(args.project.resolve(), read_json(args.independent_map), rows,
                                   acceptance["snapshot"], acceptance)
    tests.update(project_scope(args, report, acceptance, review.get("base_revision"),
                               implementation=sources, mapped_tests=tests))
    if sources & tests:
        raise ValueError("use implementation locations separate from the test files")
    results = rerun_tests(args, report, packet, items, tests)
    record_assertions(report, results)
