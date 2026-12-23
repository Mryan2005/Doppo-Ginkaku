"""Validate compact, attributable observations before they can influence a choice."""

from datetime import datetime
import math
import re


REWARD = {"accepted": 1, "rejected": -1, "passed": 1, "failed": -1}
ACTIONS = ("suggest", "ask", "avoid")
TRAINING = {f"train-{stage}": stage for stage in ("wish", "design", "dev")}
FIELDS = {
    **{scope: ("example", "topic", "detail") for scope in TRAINING},
    "design": (), "theme": (),
    "requirements": ("omission", "correction"),
    "wording": ("meaning", "boundary"),
    "architecture": ("duplication", "cause"),
    "coding": ("pitfall",),
    "debugging": ("symptom", "cause", "fix"),
    "testing": ("boundary",),
    "performance": ("metric", "unit", "direction", "workload"),
    "tokens": ("context", "workload"),
}
MEASURED = {"performance": "benchmark", "tokens": "usage"}
LEGACY = {"id", "tags", "choice", "outcome", "evidence"}


def label(value, field, limit=80, *, fold=False):
    if fold and isinstance(value, str):
        value = value.casefold()
    if not isinstance(value, str) or not value.strip() or len(value) > limit or not value.isprintable():
        raise ValueError(f"{field} must be a nonempty single line of up to {limit} characters")
    return value.strip()


def labels(values, field):
    if not isinstance(values, list) or not 1 <= len(values) <= 12:
        raise ValueError(f"{field} must contain 1 to 12 short strings")
    return list(dict.fromkeys(label(item, field, fold=True) for item in values))


def constraints(data, field):
    if not isinstance(data, dict) or not 1 <= len(data) <= 8:
        raise ValueError(f"{field} needs 1 to 8 explicit context constraints")
    result = {label(k, field, 40): label(v, field) for k, v in data.items()}
    if len(result) != len(data):
        raise ValueError(f"{field} has duplicate keys")
    return result


def timestamp(value):
    if not isinstance(value, str) or not re.fullmatch(
            r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d(?:\.\d{1,6})?(?:Z|[+-](?:[01]\d|2[0-3]):[0-5]\d)", value):
        raise ValueError("expires_at needs an ISO 8601 timestamp with timezone")
    fmt = "%Y-%m-%dT%H:%M:%S.%f%z" if "." in value else "%Y-%m-%dT%H:%M:%S%z"
    return datetime.strptime(value, fmt)


def source_ref(data, scope, outcome):
    if not isinstance(data, dict) or set(data) != {"kind", "ref"}:
        raise ValueError("source requires kind and ref")
    kind = label(data["kind"], "source.kind")
    allowed = (MEASURED[scope],) if scope in MEASURED else ("user", "test", "incident", "analysis")
    if kind not in allowed or (kind == "user") != (outcome in ("accepted", "rejected")):
        raise ValueError("source.kind must match scope and outcome")
    return {"kind": kind, "ref": label(data["ref"], "source.ref", 160)}


def details(data, scope, outcome):
    fields = FIELDS[scope]
    expected = set(fields)
    if scope in TRAINING and isinstance(data, dict) and "unless" in data:
        expected.add("unless")
    if scope in MEASURED:
        expected.update(("before", "after", "quality_preserved"))
    if not isinstance(data, dict) or set(data) != expected:
        raise ValueError(f"{scope} details require " + ", ".join(sorted(expected)))
    result = {k: label(data[k], k, 160) for k in fields}
    if scope in TRAINING:
        result["topic"] = label(data["topic"], "topic", fold=True)
        if "unless" in data:
            result["unless"] = label(data["unless"], "unless", 160)
    if scope in MEASURED:
        return _measured_details(data, result, scope, outcome)
    return result


def _measured_details(data, result, scope, outcome):
    for key in ("before", "after"):
        n = data[key]
        if type(n) is not int and not (scope == "performance" and type(n) is float and math.isfinite(n)):
            raise ValueError(f"{scope} {key} needs a finite number, integer for tokens")
        if n < 0:
            raise ValueError(f"{scope} {key} cannot be negative")
        result[key] = n
    direction = result.get("direction", "lower")
    quality = data["quality_preserved"]
    if direction not in ("lower", "higher") or type(quality) is not bool:
        raise ValueError("use lower/higher direction and boolean quality_preserved")
    before, after = result["before"], result["after"]
    improved = after < before if direction == "lower" else after > before
    if (outcome == "passed") != (improved and quality):
        raise ValueError("outcome conflicts with measurements or quality check")
    return {**result, "quality_preserved": quality}


def _check_fields(data, scope, stored):
    """Accept legacy records only when reading the two original histories."""
    legacy = stored and scope in ("design", "theme")
    required = LEGACY | {"source", "applies_to"}
    if FIELDS[scope]:
        required.add("details")
    optional = {"expires_at"}
    if stored:
        optional.add("invalidated")
    if not isinstance(data, dict):
        raise ValueError("feedback requires an object")
    fields = data.keys() - optional
    if fields != required and not (legacy and fields == LEGACY):
        raise ValueError("feedback requires " + ", ".join(sorted(required)) + " and optional expires_at")


def _check_training(record, scope):
    if record["source"]["kind"] != "user":
        raise ValueError("training requires explicit user feedback")
    if record["choice"] not in ACTIONS:
        raise ValueError("training choice must be suggest, ask or avoid")
    if record["applies_to"].get("stage") != TRAINING[scope]:
        raise ValueError("training needs a matching applies_to.stage")
    if "*" in record["tags"] and record["tags"] != ["*"]:
        raise ValueError("use * alone for an explicit stage-wide rule")


def check_record(data, scope="design", *, stored=False):
    _check_fields(data, scope, stored)
    outcome = label(data["outcome"], "outcome")
    if outcome not in REWARD:
        raise ValueError("outcome must be accepted, rejected, passed or failed")
    record = {
        "id": label(data["id"], "id", 120), "tags": labels(data["tags"], "tags"),
        "choice": label(data["choice"], "choice", fold=True), "outcome": outcome,
        "evidence": label(data["evidence"], "evidence", 160),
    }
    if "source" in data:
        record["source"] = source_ref(data["source"], scope, outcome)
        record["applies_to"] = constraints(data["applies_to"], "applies_to")
    if scope in TRAINING:
        _check_training(record, scope)
    if scope == "wording":
        where = record["applies_to"]
        if record["choice"] != "interpret" or outcome != "accepted":
            raise ValueError("wording requires an explicitly accepted user interpretation")
        if (where.get("stage") not in TRAINING.values() or not {"module", "phrase"} <= where.keys()
                or "*" in where.values()):
            raise ValueError("wording needs an exact stage, module and phrase")
    if "details" in data:
        record["details"] = details(data["details"], scope, outcome)
    if "expires_at" in data:
        timestamp(data["expires_at"])
        record["expires_at"] = data["expires_at"]
    if "invalidated" in data:
        record["invalidated"] = label(data["invalidated"], "invalidation reason", 160)
    return record


def status(event, now):
    if "invalidated" in event:
        return "invalidated"
    if "source" not in event or "applies_to" not in event:
        return "legacy"
    if "expires_at" in event and timestamp(event["expires_at"]) <= now:
        return "expired"
    return "active"
