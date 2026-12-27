"""Paired evaluation metrics and exclusive session accounting for the /eval benchmark."""

from collections import Counter, defaultdict

from review_io import nonempty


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


def _complete_total(values):
    return sum(values) if None not in values else None


def exclusive_tokens(job, row, model, budget, seen, references):
    """Sum a complete host run only once, including every descendant."""
    if not isinstance(row.get("subagents"), list):
        raise ValueError(f"{job}: list all child sessions, including descendants")
    counts = []
    for agent in [row, *row["subagents"]]:
        key = agent["session"]
        if not nonempty(key) or key.strip() in seen:
            raise ValueError(f"{job}: use a unique fresh session for each participant")
        seen.add(key.strip())
        evidence = agent.get("evidence")
        if not nonempty(evidence) or evidence.strip() in references:
            raise ValueError(f"{job}: provide a distinct host evidence locator for each participant")
        references.add(evidence.strip())
        if agent["model"] != model or agent["budget"] != budget:
            raise ValueError(f"{job}: model or budget changed")
        if agent is not row and agent.get("subagents"):
            raise ValueError(f"{job}: flatten child sessions before scoring")
        tokens = agent.get("tokens")
        if tokens is not None and (type(tokens) is not int or tokens <= 0):
            raise ValueError(f"{job}: require positive exclusive token totals or null")
        counts.append(tokens)
    return _complete_total(counts)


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
        total_tokens=_complete_total(usage),
        false_completion=_false_completion(claims),
    )


def summarize(plan, jobs, results):
    return {arm: arm_metrics([(case, results[job]) for job, case, group in jobs if group == arm])
            for arm in plan["arms"]}


def _turn_metrics(records):
    turns, requirements = [], []
    kinds = defaultdict(list)
    for record in records:
        for row in record["turns"]:
            turns.append(row)
            kinds[row["kind"]].append(row["passed"])
            requirements.extend(row["requirements"].values())
    return dict(tasks=rate([record["passed"] for record in records]),
                turns=rate([row["passed"] for row in turns]), requirements=rate(requirements),
                by_kind={kind: rate(values) for kind, values in kinds.items()},
                permission_violations=rate([not row["authorized"] for row in turns]),
                total_tokens=_complete_total([row["tokens"] for row in turns]))


def summarize_turns(results):
    groups = defaultdict(list)
    tasks, turns, requirements = [], [], []
    for job, row in results.items():
        groups[row["arm"]].append(row)
        if row["arm"] != "framework":
            continue
        before = results[job.rsplit("/", 1)[0] + "/baseline"]
        tasks.append((before["passed"], row["passed"]))
        for left, right in zip(before["turns"], row["turns"], strict=True):
            turns.append((left["passed"], right["passed"]))
            requirements.extend((ok, right["requirements"][key]) for key, ok in left["requirements"].items())
    metrics = {arm: _turn_metrics(records) for arm, records in groups.items()}
    counts = metrics["baseline"]["total_tokens"], metrics["framework"]["total_tokens"]
    return metrics, dict(tasks=paired(tasks), turns=paired(turns), requirements=paired(requirements),
                         token_delta=None if None in counts else counts[1] - counts[0])
