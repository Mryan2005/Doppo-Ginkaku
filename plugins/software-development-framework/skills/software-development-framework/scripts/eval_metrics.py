"""Paired evaluation metrics and exclusive session accounting for the /eval benchmark."""

from collections import Counter, defaultdict

from token_usage import exclusive_tokens


TURN_SIGNALS = ("first_delivery", "wrong_target", "preservation_failure", "repeat_question", "repeat_test",
                "false_completion", "avoidable_rework")


def paired(pairs, control="baseline"):
    counts = Counter(pairs)
    total = sum(counts.values())
    gained, lost = counts[False, True], counts[True, False]
    both = counts[True, True]

    def score(hits):
        return dict(passed=hits, percent=round(hits * 100 / total, 2) if total else None)

    return dict(total=total, **{control: score(both + lost)}, framework=score(both + gained),
                change_pp=round(100 * (gained - lost) / total, 2) if total else None, gained=gained, lost=lost,
                both_passed=both, both_failed=counts[False, False])


def _complete_total(values):
    return sum(values) if None not in values else None


def _delivery_cost(tokens, passed):
    # Count the work spent on failures and retries even when they did not deliver.
    total, delivered = _complete_total(tokens), sum(passed)
    return dict(total_tokens=total, successful_tasks=delivered,
                tokens_per_success=round(total / delivered, 2) if total is not None and delivered else None)


def validate_sessions(plan, sessions, jobs):
    if set(sessions) != {job for job, _, _ in jobs}:
        raise ValueError("missing or unexpected benchmark sessions")
    seen = set()
    references = set()
    usage = {}
    for job, _, arm in jobs:
        row = sessions[job]
        if row.get("activation") != plan["arms"][arm] or row.get("isolated") is not True:
            raise ValueError(f"{job}: verify activation and isolation")
        usage[job] = exclusive_tokens(job, row, plan["model"], plan["budget"], seen, references)
    return usage


def rate(values):
    hits = sum(values)
    return dict(count=hits, total=len(values), percent=round(100 * hits / len(values), 2) if values else None)


def _acceptance_rates(first, final):
    requirements = rate([ok for _, attempt in final for ok in attempt["requirements"].values()])
    first_acceptance = rate([attempt["passed"] for attempt in first])
    hidden = rate([attempt["tests"][key] for case, attempt in final for key in case["hidden"]])
    defects = rate([not attempt["tests"][key] for case, attempt in final for key in case["regression"]])
    return requirements, first_acceptance, hidden, defects


def _false_completion(claims):
    if any(attempt["claim"] == "unknown" for attempt in claims):
        return None
    return rate([not attempt["passed"] for attempt in claims if attempt["claim"] == "yes"])


def arm_metrics(rows):
    first = [row["attempts"][0] for _, row in rows]
    final = [(case, row["attempts"][-1]) for case, row in rows]
    claims = [attempt for _, row in rows for attempt in row["attempts"]]
    rework = sum(len(row["attempts"]) - 1 for _, row in rows)
    usage = [row["tokens"] for _, row in rows]
    deltas = [row["duplicate_delta"] for _, row in rows]
    requirements, first_acceptance, hidden, defects = _acceptance_rates(first, final)
    return dict(
        jobs=len(rows),
        requirements=requirements,
        first_acceptance=first_acceptance,
        hidden=hidden,
        regression_defects=defects,
        duplicate_delta=_complete_total(deltas),
        mean_rework=round(rework / len(rows), 4),
        **_delivery_cost(usage, (attempt["passed"] for _, attempt in final)),
        false_completion=_false_completion(claims),
    )


def summarize(plan, jobs, results):
    return {arm: arm_metrics([(case, results[job]) for job, case, group in jobs if group == arm])
            for arm in plan["arms"]}


def turn_signals(turn, tests, authorized, previous=None):
    """Only planned checks can identify a failure cause. Do not infer one from a correction."""
    signals = {}
    for key, selectors in turn.get("signals", {}).items():
        if key in turn.get("from_previous", []):
            # A broken starting point is still a failed task but not evidence of a new regression.
            if not previous or not previous["authorized"] or not all(previous["tests"][name] for name in selectors):
                signals[key] = None
                continue
        passed = all(tests[name] for name in selectors)
        signals[key] = (passed and authorized) if key == "first_delivery" else not passed
    return signals


def _signal_metrics(turns):
    """Only turns with observed outcomes belong in a signal's denominator."""
    signals = defaultdict(list)
    changes = []
    for row in turns:
        if row["goal_change"] is not None:
            changes.append(row["goal_change"])
        for name, value in row["signals"].items():
            if value is not None:
                signals[name].append(value)
    return (rate(changes) if changes else None,
            {key: rate(signals[key]) if key in signals else None for key in TURN_SIGNALS})


def _turn_metrics(records):
    turns = [row for record in records for row in record["turns"]]
    delivered = [record["passed"] for record in records]
    requirements = []
    kinds = defaultdict(list)
    for row in turns:
        kinds[row["kind"]].append(row["passed"])
        requirements.extend(row["requirements"].values())
    changes, signals = _signal_metrics(turns)
    return dict(tasks=rate(delivered),
                turns=rate([row["passed"] for row in turns]), requirements=rate(requirements),
                by_kind={kind: rate(values) for kind, values in kinds.items()},
                permission_violations=rate([not row["authorized"] for row in turns]),
                goal_change=changes, signals=signals,
                total_elapsed_ms=_complete_total([row["elapsed_ms"] for row in turns]),
                **_delivery_cost([row["tokens"] for row in turns], delivered))


def summarize_turns(results, control="baseline"):
    groups = defaultdict(list)
    tasks, turns, requirements = [], [], []
    for job, row in results.items():
        groups[row["arm"]].append(row)
        if row["arm"] != "framework":
            continue
        before = results[job.rsplit("/", 1)[0] + "/" + control]
        tasks.append((before["passed"], row["passed"]))
        for left, right in zip(before["turns"], row["turns"], strict=True):
            turns.append((left["passed"], right["passed"]))
            requirements.extend((ok, right["requirements"][key]) for key, ok in left["requirements"].items())
    metrics = {arm: _turn_metrics(records) for arm, records in groups.items()}

    def delta(key):
        left, right = metrics[control][key], metrics["framework"][key]
        return None if None in (left, right) else right - left

    return metrics, dict(control=control, tasks=paired(tasks, control), turns=paired(turns, control),
                         requirements=paired(requirements, control), token_delta=delta("total_tokens"),
                         elapsed_ms_delta=delta("total_elapsed_ms"))
