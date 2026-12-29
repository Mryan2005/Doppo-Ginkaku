"""Count exclusive host usage. Never infer a completion, cost or token count from source size."""
import argparse
import json
import os
from pathlib import Path
import re

from review_io import json_command, nonempty, read_json, read_source, run_cli, unique_keys


def selected_model():
    """Pin the same host-approved model regardless of token tier. Never import user config into a reviewer."""
    model = os.environ.get("SDF_MODEL", "gpt-6.3-astra")
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._:/-]{0,127}", model):
        raise ValueError("SDF_MODEL must be one model ID")
    return model


def turn_usage(raw):
    """Only return measured counters. Cached input and reasoning are subsets."""
    if not isinstance(raw, dict):
        return None
    counters = {}
    for part, subset in (("input_tokens", "cached_input_tokens"), ("output_tokens", "reasoning_output_tokens")):
        count, included = raw.get(part), raw.get(subset)
        if type(count) is not int or count < 0:
            return None
        if included is not None and (type(included) is not int or not 0 <= included <= count):
            return None
        counters[part], counters[subset] = count, included
    total = counters["input_tokens"] + counters["output_tokens"]
    return dict(counters, tokens=total) if total else None


def _merge_details(details, raw):
    counts = turn_usage(raw)
    if counts is None:
        raise ValueError("invalid exclusive usage")
    for key, value in counts.items():
        if value is not None and details.setdefault(key, value) != value:
            raise ValueError("conflicting exclusive usage")


def session_counts(*sources):
    """A receipt can fill gaps in an exclusive measurement, never override one."""
    details, totals = {}, set()
    for source in sources:
        raw = source.get("usage")
        if raw is not None:
            _merge_details(details, raw)
        for value in (source.get("tokens"), raw.get("tokens") if raw else None, details.get("tokens")):
            if value is None:
                continue
            if type(value) is not int or value <= 0:
                raise ValueError("require positive exclusive token totals or null")
            totals.add(value)
    if len(totals) > 1:
        raise ValueError("inconsistent exclusive totals")
    return next(iter(totals), None), turn_usage(details)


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
        count, _ = session_counts(agent)
        counts.append(count if agent.get("complete", True) is True else None)
    total = sum(counts) if None not in counts else None
    reported = row.get("total_tokens")
    if reported is not None and (type(reported) is not int or reported != total):
        raise ValueError(f"{job}: inconsistent task total")
    return total


def measured_range(usage, *, mode, effort, workload, model, project):
    if not isinstance(usage, list) or not project.is_dir() or not all(map(nonempty, (model, workload))):
        raise ValueError("expected a project, model, workload and a JSON array of task usage records")
    scope = dict(project=str(project.resolve()), mode=mode, model=model, budget=effort, workload=workload)
    totals, sessions, sources = [], set(), set()
    for row in usage:
        if not isinstance(row, dict):
            raise ValueError("expected task usage records")
        if row.get("source") != "usage" or row.get("complete") is not True:
            continue
        if any(row.get(key) != value for key, value in scope.items()):
            continue
        try:
            count = exclusive_tokens("task", row, model, effort, sessions, sources)
        except (KeyError, TypeError, AttributeError, ValueError) as error:
            raise ValueError("invalid, repeated or incompatible session evidence in --usage") from error
        if count is not None:
            totals.append(count)
    if len(totals) < 2:
        return None
    return dict(min=min(totals), max=max(totals), samples=len(totals))


def _measurements(paths):
    """Read only explicitly named receipts, never transcripts or private prompts."""
    events = {}
    for path in paths:
        receipt = read_json(path)
        if not isinstance(receipt, dict):
            raise ValueError("expected a review receipt")
        reviews = receipt.get("reviews", {"review": receipt})
        if not isinstance(reviews, dict) or not reviews:
            raise ValueError("missing review sessions")
        for review in reviews.values():
            key = review.get("review_thread") if isinstance(review, dict) else None
            if not nonempty(key) or key in events:
                raise ValueError("missing or repeated review session")
            events[key] = review
    return events


def _host_session(agent, events, *, child):
    if not isinstance(agent, dict) or not nonempty(agent.get("session")):
        raise ValueError("invalid host session")
    if child and agent.get("subagents"):
        raise ValueError("flatten all sessions")
    row = {k: agent.get(k) for k in ("session", "model", "budget", "evidence")}
    if "complete" in agent:
        row["complete"] = agent["complete"] is True
    review = events.pop(row["session"], {})
    if (review.get("requested_model") not in (None, row["model"])
            or review.get("requested_effort") not in (None, row["budget"])):
        raise ValueError("requested reviewer model or effort differs from host observation")
    row["tokens"], usage = session_counts(agent, review)
    if usage:
        row["usage"] = usage
    return row


def task_usage(task, receipts):
    """The host declares the complete roster, including failed/retried sessions."""
    if (not isinstance(task, dict) or task.get("source") != "usage" or not isinstance(task.get("subagents"), list)
            or not all(nonempty(task.get(k)) for k in ("model", "budget"))):
        raise ValueError("expected a host usage record with model, budget and all sessions")
    events = _measurements(receipts)
    parent = _host_session(task, events, child=False)
    children = [_host_session(row, events, child=True) for row in task["subagents"]]
    if events:
        raise ValueError("review session outside the host roster")
    record = dict(parent, subagents=children, source="usage", total_tokens=task.get("total_tokens"))
    total = exclusive_tokens("task", record, task["model"], task["budget"], set(), set())
    for key in ("project", "mode", "workload"):
        if nonempty(task.get(key)):
            record[key] = task[key]
    complete = task.get("complete") is True and total is not None
    return dict(record, complete=complete, total_tokens=total if complete else None)


@json_command()
def main():
    if os.environ.get("SDF_ISOLATED_REVIEW") == "1":
        raise ValueError("only the coordinator may assemble usage")
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("record", help="sanitized host roster in JSON, or - for stdin")
    cli.add_argument("--review", type=Path, action="append", default=[], help="one design or development review receipt")
    args = cli.parse_args()
    return task_usage(json.loads(read_source(args.record), object_pairs_hook=unique_keys), args.review)


if __name__ == "__main__":
    run_cli(main)
