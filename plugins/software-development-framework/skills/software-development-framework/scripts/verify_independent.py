"""Run a verifier's own assertions and every affected test file against the current project."""

from collections import Counter
import json
from pathlib import Path
import sys
from xml.etree.ElementTree import ParseError

from design_intake import read_checkpoint, task_directory
from dev_snapshot import project_relative_file
from project_context import check_project_context
from review_dev_change import check_current_evidence
from review_io import digest, has_text_fields, nonempty, unique_keys
from verify_dev_coverage import run_tests


def evidence_hashes(args):
    fields = ("packet", "requirements", "handoff", "design", "map", "junit", "review",
              "independent_map", "regression_plan")
    return {key: digest(path.read_bytes()) for key in fields if (path := getattr(args, key))}


def read_json(path):
    return json.loads(path.read_bytes(), object_pairs_hook=unique_keys)


def check_sessions(args, handoff, review):
    sessions = [args.developer, args.independent]
    if handoff:
        sessions.extend([handoff["designer"], *handoff.get("design_reviews", {}).values()])
    if "hidden" in review:
        sessions.append(review["hidden"]["author"])
    sessions.extend(row["review_thread"] for row in review.get("reviews", {}).values())
    if (any(not nonempty(value) or value != value.strip() for value in sessions)
            or len(set(sessions)) != len(sessions)):
        raise ValueError("independent verification needs distinct verifier, developer, design, test and review sessions")
    for receipt in (handoff or {}).get("artifact_receipts", {}).values():
        if receipt.get("review_thread") == args.independent:
            raise ValueError("an artifact reviewer cannot also be the independent verifier")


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


def check_mapping(root, mapping, rows, snapshot):
    confirmed = {key for key, row in rows.items() if row["status"] == "unverified"}
    if not isinstance(mapping, dict) or set(mapping) != confirmed:
        raise ValueError("independent map must cover exactly the confirmed requirements")
    sources, tests = set(), set()
    for key, entry in mapping.items():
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


def project_scope(args, report, acceptance, base, *, implementation=(), mapped_tests=()):
    """Rebuild the plan locally. The map pin alone does not bind the supplied list of tests."""
    root = args.project.resolve(strict=True)
    directory = str(Path(__file__).resolve().parents[2] / "project-map" / "scripts")
    sys.path.insert(0, directory)
    try:
        from pm_index import SourceIndex
        from pm_workspace import sources, workspace
        from pm_regression import git_changes, regression_plan, test_module
    finally:
        sys.path.remove(directory)
    actual = set(git_changes(root, base)) if base else set()
    snapshot = set(acceptance["snapshot"])
    if args.regression_plan:
        page, plan = _read_regression_plan(root, args.regression_plan)
        tests, changed = plan["tests"], plan["changed"]
        index = SourceIndex(root, sources(root))
        if plan != regression_plan(root, changed, max(1, len(tests)), index=index):
            raise ValueError("regression plan differs from current affected tests")
        if actual - set(changed):
            raise ValueError("regression plan omits changed files: " + ", ".join(sorted(actual - set(changed))))
        if not actual:
            # A genuine pin can accompany a deliberately narrower --change list.
            required = {name for name in snapshot if not test_module(name)} | set(implementation)
            if required - set(changed):
                full = regression_plan(root, sorted(required | set(changed)), sys.maxsize, index=index)
                omitted = set(full["tests"]) - set(tests) - set(mapped_tests)
                if omitted:
                    raise ValueError("regression plan omits tests for reviewed implementation: " + ", ".join(sorted(omitted)))
                plan = full
        report["regression_basis"] = "plan"
        report["project_context"] = page["project_context"]
    else:
        report["project_context"] = acceptance.get("project_context") or workspace(root)[0]
        report["regression_basis"] = "git" if actual else "snapshot"
        plan = regression_plan(root, sorted(actual or snapshot), sys.maxsize)
    _record_regression(report, plan, snapshot)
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


def run_file(args, name, path, report):
    command = [str(path) if arg == "{tests}" else arg for arg in args.command]
    run = report["test_files"][name] = {"sha256": digest(path.read_bytes())}
    try:
        results, failed = run_tests(args.project, command, run, private=True, strict=True)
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
    report["counts"] = Counter(row["status"] for row in rows.values())
    if any(run["status"] == "failed" for run in report["test_files"].values()):
        report["verdict"] = "fail"
    elif not report["diagnostics"] and report["counts"]["passed"] == report["confirmed"]:
        report["verdict"] = "pass"


def rerun_tests(args, report, packet, items, tests):
    """Keep the rerun and all post-run integrity checks together."""
    task = packet["acceptance"].get("task")
    paths = test_files(args, tests)
    before = {name: digest(path.read_bytes()) for name, path in paths.items()}
    results = {name: run_file(args, name, path, report) for name, path in paths.items()}
    report["rerun"] = all("test_exit_code" in run for run in report["test_files"].values())
    if evidence_hashes(args) != report["evidence_sha256"]:
        raise ValueError("verification inputs changed during execution")
    check_current_evidence(args, packet)
    if task and read_checkpoint(task_directory(args.project, task))["items"] != items:
        raise ValueError("the original checklist changed during verification")
    check_project_context(args.project, report)
    for name, path in test_files(args, tests).items():
        if before[name] != report["test_files"][name]["sha256"] or before[name] != digest(path.read_bytes()):
            raise ValueError(f"test changed during verification: {name}")
    return results


def _independent_requirements(args, report, acceptance, items):
    task = acceptance.get("task")
    revision = acceptance["intake_revision"] if task else report["evidence_sha256"].get("requirements", args.handoff_sha256)
    rows = report["requirements"] = {
        item["id"]: dict(source=item["source"], text=item["text"], revision=revision,
                         status="unverified" if item["status"] == "confirmed" else item["status"])
        for item in items
    }
    report.update(verifier=args.independent, developer=args.developer, test_files={}, task=task,
                  snapshot=acceptance["snapshot"],
                  counts=Counter(row["status"] for row in rows.values()))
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
    sources, tests = check_mapping(args.project.resolve(), read_json(args.independent_map), rows, acceptance["snapshot"])
    tests.update(project_scope(args, report, acceptance, review.get("base_revision"),
                               implementation=sources, mapped_tests=tests))
    if sources & tests:
        raise ValueError("use implementation locations separate from the test files")
    results = rerun_tests(args, report, packet, items, tests)
    record_assertions(report, results)
