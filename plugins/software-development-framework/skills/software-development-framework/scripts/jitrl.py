"""Project-local JitRL retrieval and relative action values, independent of storage."""
from datetime import datetime, timezone

from experience_records import REWARD, constraints, labels, status

NEIGHBORS = 8
MAX_RESULTS = 3


def query(request, *, ranking=False):
    fields = {"tags", "context"}
    allowed = fields | {"candidates"} if ranking else fields
    if not isinstance(request, dict) or not fields <= request.keys() <= allowed:
        raise ValueError("provide tags and context, with optional candidates only for rank")
    return labels(request["tags"], "tags"), constraints(request["context"], "context")


def similarity(tags, event):
    previous = set(event["tags"])
    return len(tags & previous) / len(tags | previous)


def neighbors(history, tags, context, now):
    """Filter eligibility before selecting the nearest observations, newest on ties."""
    current = set(tags)
    matches = []
    for event in reversed(history):
        if status(event, now) != "active" or not event["applies_to"].items() <= context.items():
            continue
        score = similarity(current, event)
        if score >= 1 / 3:
            matches.append((score, event))
    matches.sort(key=lambda pair: -pair[0])
    return [event for _, event in matches[:NEIGHBORS]]


def mean_return(events):
    return sum(REWARD[event["outcome"]] for event in events) / len(events) if events else 0


def example(event):
    return {k: v for k, v in event.items() if k not in ("tags", "choice")}


def rank(history, request, *, now=None):
    tags, context = query(request, ranking=True)
    matches = neighbors(history, tags, context, now or datetime.now(timezone.utc))
    if "candidates" in request:
        choices = labels(request["candidates"], "candidates")
    else:
        choices = list(dict.fromkeys(event["choice"] for event in matches))
    return score_actions(matches, choices)


def score_actions(matches, choices):
    """Estimate Q and advantages for one decision, sharing evidence with ordinary recall."""
    baseline = mean_return(matches)
    results = []
    for choice in choices:
        observations = [item for item in matches if item["choice"] == choice]
        # Keep one example of each sign, so conflicting evidence survives summarization.
        examples = {}
        for event in observations:
            examples.setdefault(REWARD[event["outcome"]], example(event))
        value = mean_return(observations)
        results.append({
            "choice": choice, "samples": len(observations), "value": value,
            "advantage": value - baseline, "examples": list(examples.values()),
        })
    results.sort(key=lambda row: -row["advantage"])
    return {"matches": len(matches), "baseline": baseline, "results": results[:MAX_RESULTS]}
