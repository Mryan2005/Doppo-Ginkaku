"""Coordinator's turn ledger. Keep the receipt vault and host observations off the participant's mount."""

import json
from pathlib import Path, PurePosixPath
import shutil
from tempfile import TemporaryDirectory

from eval_benchmark import write_json
from eval_metrics import TURN_SIGNALS
from eval_protocol import PLUGIN, case_list, load, signature, tree_files, tree_hash
from review_io import nonempty, unique_keys
from verify_dev_coverage import validate_mapping


def names(values, *, paths=False):
    if not isinstance(values, list) or not all(map(nonempty, values)):
        raise ValueError("provide an explicit list, including [] for no actions")
    if paths:
        for value in values:
            path = PurePosixPath(value)
            if (not path.parts or path.is_absolute() or ".." in path.parts or path.as_posix() != value
                    or "\\" in value or "\0" in value):
                raise ValueError("use exact project-relative POSIX paths")
    return set(values)


def validate_signals(turn, mapping, previous):
    if "goal_change" in turn and type(turn["goal_change"]) is not bool:
        raise ValueError("goal_change must be a boolean when supplied")
    signals = turn.get("signals", {})
    validate_mapping(signals, dict.fromkeys(TURN_SIGNALS))
    selectors = {key for group in mapping.values() for key in group}
    if any(not group or not set(group) <= selectors for group in signals.values()):
        raise ValueError("map signals to nonempty groups of this turn's external assertions")
    transitions = names(turn.get("from_previous", []))
    if (transitions - signals.keys() or "first_delivery" in transitions
            or any(not set(signals[key]) <= previous for key in transitions)):
        raise ValueError("from_previous requires a matching assertion from the preceding turn")
    return selectors


def _check_turn_order(turn, index, paused):
    kind = turn["kind"]
    if (kind not in {"request", "delivery", "correction", "pause", "resume"}
            or (index == 1 and kind != "request") or paused != (kind == "resume")
            or not nonempty(turn["prompt"])):
        raise ValueError("start with a request, follow pauses with a resume and supply each prompt")
    writes = names(turn["writes"], paths=True)
    actions = names(turn.get("actions", []))
    if kind == "pause" and (writes or actions):
        raise ValueError("no writes or other side effects during a pause")
    names(turn["deliverables"], paths=True)
    return kind == "pause"


def turn_cases(root):
    cases = case_list(load(root / "suite.json"))
    for case in cases:
        folder = root / case["id"]
        turns = case["turns"]
        if not (folder / "starter").is_dir() or not isinstance(turns, list) or len(turns) < 2:
            raise ValueError("supply a starter and at least two turns")
        paused, first, previous = False, False, set()
        for index, turn in enumerate(turns, 1):
            paused = _check_turn_order(turn, index, paused)
            mapping = turn["mapping"]
            validate_mapping(mapping, mapping)
            previous = validate_signals(turn, mapping, previous)
            if "first_delivery" in turn.get("signals", {}):
                if first:
                    raise ValueError("mark the first delivery only once per case")
                first = True
            checks = folder / "checks" / str(index)
            if not mapping or not all(mapping.values()) or not any(p.is_file() for p in checks.rglob("*")):
                raise ValueError("each turn needs mapped external assertions and a checks/<turn> directory")
        if paused:
            raise ValueError("include the planned resume after a pause")
    return cases


def observe(plan, arm, ticket, row, before, after, turn):
    if (row["ticket"] != ticket or row["isolated"] is not True or row["observed"] is not True
            or row["activation"] != plan["arms"][arm] or row["model"] != plan["model"]
            or row["budget"] != plan["budget"] or not all(nonempty(row[k]) for k in ("evidence", "session", "reply"))):
        raise ValueError("require independent host evidence, isolation, matching ticket and a delivered reply")
    for key in ("tokens", "elapsed_ms"):
        value = row.get(key)
        if value is not None and (type(value) is not int or value <= 0):
            raise ValueError(f"supply positive measured turn {key} or null")
    writes = names(row["writes"], paths=True)
    actions = names(row["actions"])
    changed = {key for key in before.keys() | after.keys() if before.get(key) != after.get(key)}
    if changed - writes:
        raise ValueError("changed files missing from the host write log")
    if any(key not in after or after[key][1] is None for key in turn["deliverables"]):
        raise ValueError("missing a planned file delivery")
    return dict(changed=sorted(changed), unauthorized_writes=sorted(writes - set(turn["writes"])),
                unauthorized_actions=sorted(actions - set(turn.get("actions", []))))


def history(args, plan, job, case, arm, count):
    """Rebuild exactly the requested prefix. Never infer a missing round from a later snapshot."""
    before = tree_files(args.suite / case["id"] / "starter", exact=True)
    tip = args.expected
    rows = []
    for index, turn in enumerate(case["turns"][:count], 1):
        entry = args.run / "submissions" / job / str(index)
        vault = args.receipts / job / str(index)
        ticket = signature([tip, job, index])
        if load(vault / "ticket.json") != ticket:
            raise ValueError("mismatched turn ticket")
        source = entry / "project"
        after = tree_files(source, exact=True)
        row = load(entry / "observation.json")
        tip = signature([tip, job, index, ticket, tree_hash(entry, exact=True)])
        if load(vault / "seal.json") != tip:
            raise ValueError(f"{job}: changed submission or observation at turn {index}")
        diff = observe(plan, arm, ticket, row, before, after, turn)
        rows.append((source, row, diff, signature(after)))
        before = after
    return rows, before, tip


def check_workspace(workspace, before):
    if tree_files(workspace, exact=True) != before:
        raise ValueError("unsubmitted changes outside the active turn")


def advance(args, plan, case, arm):
    job, index = args.job, args.turn
    if not 1 <= index <= len(case["turns"]):
        raise ValueError("unexpected turn")
    vault = args.receipts / job / str(index)
    entry = args.run / "submissions" / job / str(index)
    if (vault / "seal.json").exists() or entry.exists():
        raise ValueError("turn already frozen")
    rows, before, tip = history(args, plan, job, case, arm, index - 1)
    workspace = args.run / "work" / job
    turn = case["turns"][index - 1]
    ticket = signature([tip, job, index])
    if args.action == "reveal":
        check_workspace(workspace, before)
        vault.mkdir(parents=True, exist_ok=False)
        write_json(vault / "ticket.json", ticket)
        return dict(status="revealed", prompt=turn["prompt"], ticket=ticket)
    if load(vault / "ticket.json") != ticket:
        raise ValueError("mismatched turn ticket")
    path = args.observation
    excluded = (PLUGIN, args.run, args.suite, args.receipts, args.previous_plugin)
    if (not path or not path.is_file() or path.is_symlink() or path.stat().st_nlink != 1
            or any(path.resolve().is_relative_to(root) for root in excluded if root)):
        raise ValueError("supply a separate trusted host observation outside the run")
    raw = path.read_bytes()
    row = json.loads(raw, object_pairs_hook=unique_keys)
    after = tree_files(workspace, exact=True)
    diff = observe(plan, arm, ticket, row, before, after, turn)
    if any(old["session"].strip() != row["session"].strip() or old["evidence"].strip() == row["evidence"].strip()
           for _, old, _, _ in rows):
        raise ValueError("keep one session per job and separate evidence per turn")
    entry.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=entry.parent) as scratch:
        frozen = Path(scratch)
        shutil.copytree(workspace, frozen / "project")
        check_workspace(frozen / "project", after)
        check_workspace(workspace, after)
        (frozen / "observation.json").write_bytes(raw)
        receipt = signature([tip, job, index, ticket, tree_hash(frozen, exact=True)])
        frozen.rename(entry)
        write_json(vault / "seal.json", receipt)
    return dict(status="submitted", job=job, turn=index, receipt=receipt, **diff)
