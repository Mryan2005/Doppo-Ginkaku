"""Coordinator-only four-arm benchmark. The host supplies isolated sessions and usage evidence."""

from contextlib import contextmanager
import json
import re
import shutil
import sys

from eval_metrics import paired, summarize, validate_sessions
from eval_protocol import PLUGIN, conditions, execute, load, prompt_bytes, signature, suite_spec, tree_hash
from review_io import nonempty


ARMS = ("native", "pstack", "framework", "previous")
IGNORE = shutil.ignore_patterns("__pycache__", "*.pyc")


def duplicate_count(root):
    directory = str(PLUGIN / "skills/project-map/scripts")
    sys.path.insert(0, directory)
    try:
        from pm_quality import duplicate_lines, production
        return duplicate_lines(root) if production(root) else None
    except SyntaxError:
        return None
    finally:
        sys.path.remove(directory)


def schedule(cases, trials):
    for trial in range(1, trials + 1):
        for index, case in enumerate(cases):
            offset = (index + trial - 1) % len(ARMS)
            for arm in ARMS[offset:] + ARMS[:offset]:
                yield f"{case['id']}/{trial}/{arm}", case, arm


def previous_release(path, current_version):
    previous = load(path / "plugin.json")
    if previous["name"] != load(PLUGIN / "plugin.json")["name"]:
        raise ValueError("expected a previous release of the same Framework plugin")

    def version(value):
        if not re.fullmatch(r"\d+\.\d+\.\d+", value):
            raise ValueError("expected a numbered Framework release")
        return tuple(map(int, value.split(".")))

    if version(previous["version"]) >= version(current_version):
        raise ValueError("previous release must predate the current Framework")
    return previous["version"]


def pinned(args):
    if not args.pstack or not args.previous:
        raise ValueError("pin both --pstack and --previous directories for the benchmark")
    base = conditions(args)
    for path in (args.pstack.resolve(), args.previous.resolve()):
        if args.run.is_relative_to(path) or path.is_relative_to(args.run):
            raise ValueError("keep the adapters outside the benchmark run")
    previous_version = previous_release(args.previous, base["plugin_version"])
    if not any(p.is_file() for p in args.pstack.rglob("*")):
        raise ValueError("pstack adapter is empty")
    arms = dict(native="native", pstack=tree_hash(args.pstack), framework=base["plugin_sha256"],
                previous=tree_hash(args.previous))
    if len(set(arms.values())) != len(arms):
        raise ValueError("provide distinct adapter snapshots")
    return dict(base, arms=arms, previous_version=previous_version)


def validate_tags(case):
    mapped = {key for group in case["mapping"].values() for key in group}
    for tag in ("hidden", "regression"):
        keys = case[tag]
        if not isinstance(keys, list) or not all(map(nonempty, keys)) or len(keys) != len(set(keys)):
            raise ValueError(f"{case['id']}: expected a list of distinct {tag} selectors")
    if not set(case["hidden"]) <= mapped or set(case["hidden"]) & set(case["regression"]):
        raise ValueError(f"{case['id']}: map each hidden selector to a requirement and keep regression separate")


def write_json(path, value):
    with path.open("x", encoding="utf-8") as handle:
        json.dump(value, handle, indent=2, ensure_ascii=False)


def prepare(args):
    if not args.benchmark or not nonempty(args.model) or not nonempty(args.budget) or args.trials < 2:
        raise ValueError("use --benchmark with one model, one common budget and at least two trials")
    plan = dict(pinned(args), model=args.model, budget=args.budget, trials=args.trials, starters={})
    cases = suite_spec(args.suite)
    spec = load(args.suite / "suite.json")
    plan["test_timeout"] = spec.get("test_timeout", 120)
    if type(plan["test_timeout"]) is not int or plan["test_timeout"] <= 0:
        raise ValueError("test_timeout must be a positive number of whole seconds")
    plan["calibration"] = spec.get("calibration", False)
    if type(plan["calibration"]) is not bool:
        raise ValueError("calibration must be a boolean")
    for case in cases:
        validate_tags(case)
        key = case["id"]
        starter = args.suite / key / "starter"
        result = execute(args, case, key, snapshot=starter, timeout=plan["test_timeout"])
        if not all(result["tests"][test] for test in case["regression"]):
            raise ValueError(f"{key}: a regression check already fails on the starter")
        result["duplicate_lines"] = duplicate_count(starter)
        plan["starters"][key] = result
    args.run.mkdir(mode=0o700, parents=True, exist_ok=False)
    sessions = {}
    for job, case, _ in schedule(cases, args.trials):
        key = case["id"]
        workspace = args.run / "work" / job
        shutil.copytree(args.suite / key / "starter", workspace, ignore=IGNORE)
        if tree_hash(workspace) != plan["starters"][key]["implementation_sha256"]:
            raise ValueError(f"{job}: inconsistent starter, remove caches from the suite")
        sessions[job] = dict(session="", model="", budget="", activation=None, isolated=None,
                             tokens=None, subagents=None, last_submission="", evidence="")
    for case in cases:
        (args.run / f"{case['id']}.txt").write_bytes(prompt_bytes(case))
    write_json(args.run / "plan.json", plan)
    write_json(args.run / "sessions.json", sessions)
    return dict(status="prepared", expected=signature(plan), jobs=list(sessions), **plan)


def history(args, job):
    """Rebuild the digest chain from frozen copies. The host retains the tip independently."""
    folder = args.run / "submissions" / job
    tip = args.expected
    deliveries = []
    if folder.is_dir():
        for index in range(1, len(list(folder.iterdir())) + 1):
            entry = folder / str(index)
            source = entry / "project"
            claim = (entry / "claim.txt").read_text(encoding="utf-8")
            if claim not in ("yes", "no", "unknown"):
                raise ValueError(f"{job}: invalid completion claim")
            fingerprint = tree_hash(source)
            tip = signature([tip, job, index, claim, fingerprint])
            if tip != (entry / "receipt.txt").read_text(encoding="utf-8"):
                raise ValueError(f"{job}: altered submission {index}")
            deliveries.append((source, claim, fingerprint))
    return deliveries, tip


@contextmanager
def exclusive(run):
    """Serialize submission and preflight so a racing submit cannot bypass the seal."""
    lock = run / ".benchmark.lock"
    with lock.open("x", encoding="utf-8"):
        pass
    try:
        yield
    finally:
        lock.unlink()


def submit(args, plan):
    if (args.run / "sealed.json").exists():
        raise ValueError("benchmark sealed for scoring, no further submissions allowed")
    cases = [{"id": key} for key in plan["starters"]]
    if not any(job == args.job for job, _, _ in schedule(cases, plan["trials"])):
        raise ValueError("unknown benchmark job")
    deliveries, tip = history(args, args.job)
    source = args.run / "work" / args.job
    fingerprint = tree_hash(source)
    index = len(deliveries) + 1
    entry = args.run / "submissions" / args.job / str(index)
    entry.mkdir(parents=True, exist_ok=False)
    shutil.copytree(source, entry / "project", ignore=IGNORE)
    if tree_hash(entry / "project") != fingerprint:
        raise ValueError("workspace changed during submit")
    (entry / "claim.txt").write_text(args.claim, encoding="utf-8")
    receipt = signature([tip, args.job, index, args.claim, fingerprint])
    (entry / "receipt.txt").write_text(receipt, encoding="utf-8")
    return dict(status="submitted", job=args.job, delivery=index, last_submission=receipt,
                implementation_sha256=fingerprint)


def check_conditions(args, plan, cases):
    if not pinned(args).items() <= plan.items():
        raise ValueError("suite, command, Framework or adapter changed")
    for case in cases:
        if (args.run / f"{case['id']}.txt").read_bytes() != prompt_bytes(case):
            raise ValueError("the common task prompt changed")


def check_deliveries(args, jobs, sessions):
    snapshots = {}
    for job, _, _ in jobs:
        deliveries, tip = history(args, job)
        if not deliveries or tip != sessions[job]["last_submission"]:
            raise ValueError(f"{job}: missing or changed submission evidence")
        if tree_hash(args.run / "work" / job) != deliveries[-1][2]:
            raise ValueError(f"{job}: unsubmitted work")
        snapshots[job] = deliveries
    return snapshots


def seal_inputs(args, sessions, snapshots):
    manifest = {job: [(claim, fingerprint) for _, claim, fingerprint in deliveries]
                for job, deliveries in snapshots.items()}
    seal = dict(expected=args.expected, sessions_sha256=signature(sessions), submissions_sha256=signature(manifest))
    path = args.run / "sealed.json"
    if path.exists():
        if load(path) != seal:
            raise ValueError("benchmark sealed against different sessions or submissions")
    else:
        write_json(path, seal)
    return seal


def comparisons(jobs, results, metrics):
    """Pair by case and trial rather than by the rotated execution order."""
    pairs = [job.rsplit("/", 1)[0] for job, _, arm in jobs if arm == "framework"]
    current = metrics["framework"]
    output = {}
    for arm in ARMS:
        if arm == "framework":
            continue
        other = metrics[arm]
        tasks, requirements, differences = [], [], []
        for pair in pairs:
            before, after = (results[f"{pair}/{group}"]["attempts"][-1] for group in (arm, "framework"))
            tasks.append((before["passed"], after["passed"]))
            for key, left in before["requirements"].items():
                right = after["requirements"][key]
                requirements.append((left, right))
                if left != right:
                    differences.append(dict(pair=pair, requirement=key, result="gained" if right else "lost"))
        tokens = current["total_tokens"], other["total_tokens"]
        output[arm] = dict(requirements=paired(requirements), tasks=paired(tasks), differences=differences,
                           token_delta=tokens[0] - tokens[1] if None not in tokens else None)
    return output


def score(args, plan):
    with exclusive(args.run):
        cases = suite_spec(args.suite)
        check_conditions(args, plan, cases)
        jobs = list(schedule(cases, plan["trials"]))
        sessions = load(args.run / "sessions.json")
        usage = validate_sessions(plan, sessions, jobs)
        snapshots = check_deliveries(args, jobs, sessions)
        seal = seal_inputs(args, sessions, snapshots)
    results = {}
    for job, case, arm in jobs:
        deliveries = snapshots[job]
        attempts = []
        for source, claim, fingerprint in deliveries:
            result = execute(args, case, job, snapshot=source, timeout=plan["test_timeout"])
            if result["implementation_sha256"] != fingerprint:
                raise ValueError(f"{job}: submission changed during scoring")
            attempts.append(dict(result, claim=claim))
        before = plan["starters"][case["id"]]["duplicate_lines"]
        after = duplicate_count(deliveries[-1][0])
        delta = after - before if None not in (before, after) else None
        results[job] = dict(session=sessions[job]["session"], arm=arm, attempts=attempts,
                            last_submission=sessions[job]["last_submission"], duplicate_lines=after,
                            duplicate_delta=delta, tokens=usage[job])
    check_conditions(args, plan, cases)
    check_deliveries(args, jobs, sessions)
    if (sessions != load(args.run / "sessions.json") or plan != load(args.run / "plan.json")
            or seal != load(args.run / "sealed.json")):
        raise ValueError("benchmark conditions changed while scoring")
    metrics = summarize(plan, jobs, results)
    return dict(status="scored", **plan, cases=len(cases), **seal, seal_sha256=signature(seal),
                results=results, metrics=metrics, comparisons=comparisons(jobs, results, metrics))


def benchmark(args):
    if args.action == "prepare":
        return prepare(args)
    plan = load(args.run / "plan.json")
    if signature(plan) != args.expected or "arms" not in plan:
        raise ValueError("expected the original four-arm plan fingerprint")
    if args.action == "submit":
        with exclusive(args.run):
            return submit(args, plan)
    return score(args, plan)
