#!/usr/bin/env python3
"""Prepare matched workspaces and score implementations against the same external tests."""
import argparse
from collections import Counter
import json
from pathlib import Path
import re
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory
from xml.etree.ElementTree import ParseError

from review_io import digest, nonempty, unique_keys
from verify_dev_coverage import acceptance_results, run_tests, validate_mapping


PLUGIN = Path(__file__).resolve().parents[3]
ARMS = ("baseline", "framework")


def load(path):
    return json.loads(path.read_bytes(), object_pairs_hook=unique_keys)


def signature(value):
    return digest(json.dumps(value, sort_keys=True, separators=(",", ":")).encode())


def tree_hash(root):
    """Reject links, including ones pointing at solutions or private grading material."""
    files = {}
    if not root.is_dir() or root.is_symlink():
        raise ValueError(f"expected a real directory: {root.name}")
    for path in sorted(root.rglob("*")):
        if path.is_symlink() or not (path.is_dir() or path.is_file()):
            raise ValueError("fixtures and implementations must contain only ordinary files and folders")
        if path.is_file() and "__pycache__" not in path.parts and path.suffix != ".pyc":
            files[path.relative_to(root).as_posix()] = digest(path.read_bytes())
    return signature(files)


def suite_spec(root):
    cases = load(root / "suite.json")["cases"]
    if not isinstance(cases, list) or not cases:
        raise ValueError("at least one case is required")
    ids = set()
    for case in cases:
        key, reqs = case["id"], case["requirements"]
        if not re.fullmatch(r"[a-zA-Z0-9_-]+", key) or key.casefold() in ids:
            raise ValueError("use distinct simple case IDs")
        ids.add(key.casefold())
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
    lines = [case["prompt"], *(f"{k} {v}" for k, v in case["requirements"].items())]
    return ("\n".join(lines) + "\n").encode()


def jobs(cases, trials):
    for trial in range(1, trials + 1):
        for index, case in enumerate(cases):
            pair = f"{case['id']}/{trial}"
            for arm in (ARMS if (trial + index) % 2 else ARMS[::-1]):
                yield case, pair, arm, f"{pair}/{arm}"


def conditions(args):
    if args.run.is_relative_to(PLUGIN):
        raise ValueError("use a fresh run directory outside the plugin")
    if args.suite.is_relative_to(args.run) or args.run.is_relative_to(args.suite):
        raise ValueError("keep the suite and evaluation workspaces separate")
    if not args.command or not any("{checks}" in a for a in args.command[1:]) or not any(
        "{junit}" in a for a in args.command[1:]
    ):
        raise ValueError("give the trusted test command with {checks} and {junit} after --")
    return dict(suite_sha256=tree_hash(args.suite), command_sha256=signature(args.command),
                plugin_version=load(PLUGIN / "plugin.json")["version"], plugin_sha256=tree_hash(PLUGIN))


def prepare(args):
    if not nonempty(args.model) or not nonempty(args.budget) or args.trials < 1:
        raise ValueError("pin a model, a common budget and at least one trial")
    plan = dict(conditions(args), model=args.model, budget=args.budget, trials=args.trials)
    cases = suite_spec(args.suite)
    args.run.mkdir(mode=0o700, parents=True, exist_ok=False)
    sessions = {}
    for case, _, _, job in jobs(cases, args.trials):
        shutil.copytree(args.suite / case["id"] / "starter", args.run / "work" / job)
        sessions[job] = dict(session="", model="", budget="", framework=None)
    for name, value in (("plan", plan), ("sessions", sessions)):
        (args.run / f"{name}.json").write_text(json.dumps(value, indent=2), encoding="utf-8")
    for case in cases:
        (args.run / f"{case['id']}.txt").write_bytes(prompt_bytes(case))
    return dict(status="prepared", expected=signature(plan), jobs=list(sessions), **plan)


def validate_sessions(plan, sessions, schedule):
    if set(sessions) != {job for _, _, _, job in schedule}:
        raise ValueError("missing or unexpected evaluation sessions")
    seen = set()
    for _, _, arm, job in schedule:
        row = sessions[job]
        session = row["session"]
        if not nonempty(session) or session.strip() in seen:
            raise ValueError(f"{job}: need a different fresh session per attempt")
        seen.add(session.strip())
        if (row["framework"] is not (arm == "framework") or row["model"] != plan["model"]
                or row["budget"] != plan["budget"]):
            raise ValueError(f"{job}: model, budget or plugin activation does not match the plan")


def execute(args, case, job, *, snapshot=None, timeout=120):
    source = snapshot if snapshot is not None else args.run / "work" / job
    run = dict(implementation_sha256=tree_hash(source))
    with TemporaryDirectory(prefix="framework-eval-") as temp:
        project = Path(temp) / "project"
        checks = Path(temp) / "checks"
        ignore = shutil.ignore_patterns("__pycache__", "*.pyc", ".pytest_cache")
        shutil.copytree(source, project, ignore=ignore)
        shutil.copytree(args.suite / case["id"] / "checks", checks, ignore=ignore)
        expected = tree_hash(checks)
        command = [arg.replace("{checks}", str(checks)) for arg in args.command]
        results, failed = run_tests(project, command, run, private=True, timeout=timeout, strict=snapshot is not None)
        if tree_hash(checks) != expected or tree_hash(source) != run["implementation_sha256"]:
            raise ValueError(f"{job}: tests or submitted files changed while scoring")
    selectors = {key for group in case["mapping"].values() for key in group}
    if snapshot is not None:
        selectors.update(case["regression"])
    if set(results) != selectors or not set(results.values()) <= {"passed", "failed"}:
        raise ValueError(f"{job}: missing, extra, skipped or ambiguous tests")
    failures = {key for key, outcome in results.items() if outcome == "failed"}
    if (set(run["assertion_failures"]) != failures or failed != bool(failures)
            or run["test_exit_code"] != int(failed)):
        raise ValueError(f"{job}: require successful execution or reported assertion failures, not runner errors")
    rows = acceptance_results(case["mapping"], dict.fromkeys(case["requirements"], "confirmed"), results)
    result = dict(implementation_sha256=run["implementation_sha256"], junit_sha256=run["junit_sha256"],
                  passed=not failed, requirements={key: row["status"] == "passed" for key, row in rows.items()})
    if snapshot is not None:
        result["tests"] = {key: outcome == "passed" for key, outcome in results.items()}
    return result


def paired(pairs):
    counts = Counter(pairs)
    total = sum(counts.values())
    gained, lost = counts[False, True], counts[True, False]
    both = counts[True, True]

    def score(hits):
        return dict(passed=hits, percent=round(hits * 100 / total, 2))

    return dict(total=total, baseline=score(both + lost), framework=score(both + gained),
                change_pp=round(100 * (gained - lost) / total, 2), gained=gained, lost=lost,
                both_passed=both, both_failed=counts[False, False])


def score(args):
    plan = load(args.run / "plan.json")
    if signature(plan) != args.expected or not conditions(args).items() <= plan.items():
        raise ValueError("plan, test command, suite or plugin changed; prepare a fresh evaluation")
    cases = suite_spec(args.suite)
    if any((args.run / f"{case['id']}.txt").read_bytes() != prompt_bytes(case) for case in cases):
        raise ValueError("the common task prompt changed; start a fresh evaluation")
    schedule = list(jobs(cases, plan["trials"]))
    sessions = load(args.run / "sessions.json")
    validate_sessions(plan, sessions, schedule)
    submissions = {job: tree_hash(args.run / "work" / job) for _, _, _, job in schedule}
    results = {}
    for case, pair, arm, job in schedule:
        result = execute(args, case, job)
        result["session"] = sessions[job]["session"]
        results.setdefault(pair, {})[arm] = result
    if any(tree_hash(args.run / "work" / job) != signature for job, signature in submissions.items()):
        raise ValueError("submitted implementations changed between scoring runs")
    if not conditions(args).items() <= plan.items() or sessions != load(args.run / "sessions.json"):
        raise ValueError("evaluation conditions changed while scoring")
    return dict(status="scored", **plan, cases=len(cases), pairs=results,
                tasks=paired((row["baseline"]["passed"], row["framework"]["passed"]) for row in results.values()),
                requirements=paired((passed, row["framework"]["requirements"][key]) for row in results.values()
                                    for key, passed in row["baseline"]["requirements"].items()))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    actions = parser.add_subparsers(dest="action", required=True)
    start = actions.add_parser("prepare")
    start.add_argument("--model", required=True)
    start.add_argument("--budget", required=True, help="same reasoning effort, tools and time limit for all arms")
    start.add_argument("--trials", type=int, default=1)
    start.add_argument("--benchmark", action="store_true", help="prepare four pinned arms, with at least two trials")
    submit = actions.add_parser("submit", help="freeze each benchmark delivery before any rework")
    submit.add_argument("--run", type=Path, required=True)
    submit.add_argument("--expected", required=True)
    submit.add_argument("--job", required=True)
    submit.add_argument("--claim", required=True, choices=("yes", "no", "unknown"))
    finish = actions.add_parser("score")
    finish.add_argument("--expected", required=True, help="plan fingerprint retained outside the workspaces")
    for action in (start, finish):
        action.add_argument("--suite", type=Path, required=True)
        action.add_argument("--run", type=Path, required=True)
        action.add_argument("--pstack", type=Path, help="frozen pstack adaptation directory")
        action.add_argument("--previous", type=Path, help="previous release's Framework plugin directory")
        action.add_argument("command", nargs=argparse.REMAINDER)
    args = parser.parse_args()
    if args.action != "submit" and args.command[:1] == ["--"]:
        args.command = args.command[1:]
    try:
        args.run = args.run.resolve()
        if args.action != "submit":
            args.suite = args.suite.resolve()
        if (args.action == "submit" or args.pstack or args.previous or getattr(args, "benchmark", False)
                or (args.action == "score" and "arms" in load(args.run / "plan.json"))):
            from eval_benchmark import benchmark
            result = benchmark(args)
        else:
            result = prepare(args) if args.action == "prepare" else score(args)
    except (OSError, ValueError, KeyError, TypeError, AttributeError, ParseError, subprocess.TimeoutExpired) as exc:
        print(json.dumps(dict(status="incomplete", diagnostic=str(exc)), ensure_ascii=False))
        return 2
    print(json.dumps(result, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.exit(main())
