"""Shared suite validation, input fingerprints and isolated grading for all evaluation modes."""

from pathlib import Path
import re
import shutil
from tempfile import TemporaryDirectory

from review_io import digest, fingerprint as signature, nonempty, read_json as load
from verify_dev_coverage import acceptance_results, run_tests, validate_mapping


PLUGIN = Path(__file__).resolve().parents[3]


ARMS = ("baseline", "framework")


def jobs(cases, trials, arms=ARMS):
    for trial in range(1, trials + 1):
        for index, case in enumerate(cases):
            pair = f"{case['id']}/{trial}"
            for arm in (arms if (trial + index) % 2 else arms[::-1]):
                yield case, pair, arm, f"{pair}/{arm}"


def tree_files(root, *, exact=False):
    """Reject links, including ones pointing at solutions or private grading material."""
    files = {}
    if not root.is_dir() or root.is_symlink():
        raise ValueError(f"expected a real directory: {root.name}")
    for path in sorted(root.rglob("*")):
        if path.is_symlink() or not (path.is_dir() or path.is_file()):
            raise ValueError("fixtures and implementations must contain only ordinary files and folders")
        key = path.relative_to(root).as_posix()
        if exact:
            if path.is_file() and path.stat().st_nlink != 1:
                raise ValueError("turn snapshots cannot include hard links")
            files[key] = (path.stat().st_mode, digest(path.read_bytes()) if path.is_file() else None)
        elif path.is_file() and "__pycache__" not in path.parts and path.suffix != ".pyc":
            files[key] = digest(path.read_bytes())
    return files


def tree_hash(root, *, exact=False):
    files = tree_files(root, exact=exact)
    return signature(files)


def reject_turns(record):
    if {"turns", "multi_turn", "followups"} & record.keys():
        raise ValueError("use eval_turns.py for multi-turn cases")


def case_list(spec):
    cases = spec["cases"]
    if not isinstance(cases, list) or not cases:
        raise ValueError("at least one case is required")
    ids = set()
    for case in cases:
        key = case["id"]
        if not re.fullmatch(r"[a-zA-Z0-9_-]+", key) or key.casefold() in ids:
            raise ValueError("use distinct simple case IDs")
        ids.add(key.casefold())
    return cases


def suite_spec(root):
    spec = load(root / "suite.json")
    reject_turns(spec)
    cases = case_list(spec)
    for case in cases:
        reject_turns(case)
        key, reqs = case["id"], case["requirements"]
        if (not nonempty(case["prompt"]) or not isinstance(reqs, dict) or not reqs
                or not all(map(nonempty, reqs.values()))):
            raise ValueError(f"{key}: expected prompt and requirement text by ID")
        validate_mapping(case["mapping"], reqs)
        if set(case["mapping"]) != set(reqs) or not all(case["mapping"].values()):
            raise ValueError(f"{key}: every requirement must have a test")
        for name in ("starter", "checks"):
            folder = root / key / name
            if not folder.is_dir() or (name == "checks" and not any(p.is_file() for p in folder.rglob("*"))):
                raise ValueError(f"{key}: supply starter/ and external checks/")
    return cases


def prompt_bytes(case):
    reject_turns(case)
    lines = [case["prompt"], *(f"{k} {v}" for k, v in case["requirements"].items())]
    return ("\n".join(lines) + "\n").encode()


def fingerprints(suite, *, exact=False):
    return dict(suite_sha256=tree_hash(suite, exact=exact), plugin_version=load(PLUGIN / "plugin.json")["version"],
                plugin_sha256=tree_hash(PLUGIN, exact=exact))


def conditions(args, *, exact=False):
    if args.run.is_relative_to(PLUGIN):
        raise ValueError("use a fresh run directory outside the plugin")
    if args.suite.is_relative_to(args.run) or args.run.is_relative_to(args.suite):
        raise ValueError("keep the suite and evaluation workspaces separate")
    if not args.command or not any("{checks}" in a for a in args.command[1:]) or not any(
        "{junit}" in a for a in args.command[1:]
    ):
        raise ValueError("give the trusted test command with {checks} and {junit} after --")
    return dict(fingerprints(args.suite, exact=exact), command_sha256=signature(args.command))


def _validate_results(case, job, run, results, failed, *, include_regression):
    selectors = {key for group in case["mapping"].values() for key in group}
    if include_regression:
        selectors.update(case["regression"])
    if set(results) != selectors or not set(results.values()) <= {"passed", "failed"}:
        raise ValueError(f"{job}: missing, extra, skipped or ambiguous tests")
    failures = {key for key, outcome in results.items() if outcome == "failed"}
    if (set(run["assertion_failures"]) != failures or failed != bool(failures)
            or run["test_exit_code"] != int(failed)):
        raise ValueError(f"{job}: require successful execution or reported assertion failures, not runner errors")


def execute(args, case, job, *, snapshot=None, timeout=120, turn=None, reply=None):
    source = snapshot if snapshot is not None else args.run / "work" / job
    exact = turn is not None
    run = dict(implementation_sha256=tree_hash(source, exact=exact))
    with TemporaryDirectory(prefix="framework-eval-") as temp:
        project = Path(temp) / "project"
        checks = Path(temp) / "checks"
        ignore = shutil.ignore_patterns("__pycache__", "*.pyc", ".pytest_cache")
        check_source = args.suite / case["id"] / "checks"
        command = [arg.replace("{checks}", str(checks)) for arg in args.command]
        if exact:
            check_source /= str(turn)
            response = Path(temp) / "reply.txt"
            response.write_bytes(reply.encode())
            command = [arg.replace("{reply}", str(response)) for arg in command]
            ignore = None
        shutil.copytree(source, project, ignore=ignore)
        shutil.copytree(check_source, checks, ignore=ignore)
        expected = tree_hash(checks, exact=exact)
        results, failed = run_tests(project, command, run, private=True, timeout=timeout, strict=snapshot is not None)
        if (tree_hash(checks, exact=exact) != expected or tree_hash(source, exact=exact) != run["implementation_sha256"]
                or (exact and response.read_bytes() != reply.encode())):
            raise ValueError(f"{job}: tests or submitted files changed while scoring")
    _validate_results(case, job, run, results, failed, include_regression=snapshot is not None)
    rows = acceptance_results(case["mapping"], dict.fromkeys(case["requirements"], "confirmed"), results)
    result = dict(implementation_sha256=run["implementation_sha256"], junit_sha256=run["junit_sha256"],
                  passed=not failed, requirements={key: row["status"] == "passed" for key, row in rows.items()})
    if snapshot is not None:
        result["tests"] = {key: outcome == "passed" for key, outcome in results.items()}
    return result
