"""Run a coordinator-pinned, independent holdout suite before final review."""

from collections import Counter
import json
from xml.etree.ElementTree import ParseError

from dev_snapshot import check_snapshot, project_relative_file
from review_io import digest, distinct_sessions, nonempty, unique_keys
from verify_dev_coverage import run_tests, validate_mapping


def check_suite(args):
    path = args.hidden_suite.resolve(strict=True)
    folder = path.parent
    project = args.project.resolve(strict=True)
    if folder.is_relative_to(project) or project.is_relative_to(folder):
        raise ValueError("keep the hidden suite in a separate directory outside the project")
    raw = path.read_bytes()
    if digest(raw) != args.hidden_sha256:
        raise ValueError("hidden suite differs from the coordinator's fingerprint")
    plan = json.loads(raw.decode("utf-8-sig"), object_pairs_hook=unique_keys)
    if not isinstance(plan, dict) or plan.get("handoff_sha256") != args.handoff_sha256:
        raise ValueError("hidden suite needs the same approved handoff")
    files = plan.get("files")
    if not isinstance(files, dict) or not files or not all(map(nonempty, files.values())):
        raise ValueError("pin the external test files before development")
    check_snapshot(folder, files)
    return plan, [str(folder / project_relative_file(name)) for name in files]


def _hidden_selectors(plan, packet, participants):
    if not distinct_sessions(plan.get("author"), *participants):
        raise ValueError("hidden tests need a separate author session")
    if set(plan["files"].values()) & set(packet["acceptance"]["snapshot"].values()):
        raise ValueError("hidden tests cannot copy public snapshot files")
    mapping = plan.get("mapping")
    validate_mapping(mapping, {item["id"]: item for item in packet["requirements"]})
    if not mapping or not all(mapping.values()):
        raise ValueError("map hidden tests to in-scope requirements")
    expected = {key for keys in mapping.values() for key in keys}
    public = {key for row in packet["acceptance"]["requirements"].values() for key in row.get("tests", {})}
    if public & expected:
        raise ValueError("hidden tests cannot reuse public test selectors")
    return mapping, expected


def run_hidden(args, packet, participants):
    plan, paths = check_suite(args)
    mapping, expected = _hidden_selectors(plan, packet, participants)
    command = list(args.hidden_command)
    if command.count("{hidden}") != 1 or command[0] == "{hidden}" or not any("{junit}" in arg for arg in command[1:]):
        raise ValueError("supply a trusted test command with {hidden} and {junit} arguments")
    pos = command.index("{hidden}")
    command[pos:pos+1] = paths
    run = {}
    try:
        results, failed = run_tests(args.project, command, run, private=True, strict=True)
        check_suite(args)
    except (OSError, ValueError, ParseError) as exc:
        raise ValueError("hidden execution, report or file verification failed") from exc
    outcomes = Counter(results.get(selector, "missing") for selector in expected)
    passed = outcomes["passed"]
    ok = (not failed and run["test_exit_code"] == 0 and passed == len(expected)
          and all(state == "passed" for state in results.values()))
    # Do not return test names, assertion messages, raw diagnostics or source paths.
    return {"status": "passed" if ok else "failed", "author": plan["author"],
            "requirements": sorted(mapping), "passed": passed, "total": len(expected), "outcomes": dict(outcomes),
            "suite_sha256": args.hidden_sha256, "junit_sha256": run.get("junit_sha256"),
            "test_exit_code": run["test_exit_code"]}
