"""Apply JitRL to a small policy over Framework actions, never to model tokens."""
from collections import defaultdict
from math import exp

from experience_records import ACTIONS, label
from jitrl import MAX_RESULTS, neighbors, query, score_actions, similarity


def applicable(history, stage, tags, context, now):
    if context.get("stage", stage) != stage:
        raise ValueError("context.stage must match recall stage")
    current = {**context, "stage": stage}
    # An explicit general lesson is a fallback, never another vote in a specific situation.
    specific = [r for r in history if r["tags"] != ["*"]]
    matches = neighbors(specific, tags, current, now)
    if matches:
        return similarity(set(tags), matches[0]), matches
    return 0, neighbors(history, ["*"], current, now)


def policy(topic, matches):
    # Uniform prior, beta=1. Unknown actions retain Q=0 and cannot win by default.
    ranking = score_actions(matches, ACTIONS)
    rows = ranking["results"]
    total = sum(exp(row["advantage"]) for row in rows)
    for row in rows:
        row["weight"] = exp(row["advantage"]) / total
    first, second = rows[:2]
    decision = {"topic": topic, "action": None, "training_ids": [r["id"] for r in matches]}
    if first["value"] <= 0:
        decision["reason"] = "insufficient"
    elif first["weight"] == second["weight"]:
        decision["reason"] = "tie"
    else:
        decision["action"] = first["choice"]
        # A rejected sample can affect the score, never supply a recommended detail.
        sample = next(e for e in first["examples"] if e["outcome"] == "accepted")
        details = sample["details"]
        decision.update(detail=details["detail"], samples=first["samples"])
        if "unless" in details:
            decision["unless"] = details["unless"]
    discouraged = [row["choice"] for row in rows if row["value"] < 0]
    if discouraged:
        decision["discouraged"] = discouraged
    return decision, ranking


def rank_topic(history, stage, request, now):
    if not isinstance(request, dict) or "topic" not in request:
        raise ValueError("training rank requires one topic")
    data = dict(request)
    topic = label(data.pop("topic"), "topic", fold=True)
    tags, context = query(data)
    records = [r for r in history if r["details"]["topic"] == topic]
    _, matches = applicable(records, stage, tags, context, now)
    decision, ranking = policy(topic, matches)
    return {**ranking, "decision": decision}


def hints(history, stage, tags, context, now):
    # Select neighbors per decision so unrelated questions cannot alter its baseline.
    groups = defaultdict(list)
    for event in history:
        groups[event["details"]["topic"]].append(event)
    relevant = []
    for topic, records in groups.items():
        score, matches = applicable(records, stage, tags, context, now)
        if matches:
            relevant.append((score, topic, matches))
    relevant.sort(key=lambda item: -item[0])
    return {"matched_topics": len(relevant),
            "training_hints": [policy(topic, matches)[0]
                               for _, topic, matches in relevant[:MAX_RESULTS]]}
