#!/usr/bin/env python3
"""Compare two existing benchmark exports. Never execute a workload or grant acceptance."""
import argparse
import math
from pathlib import Path
from statistics import median
from xml.etree.ElementTree import ParseError

from dev_junit import read_results
from review_io import digest, has_text_fields, json_command, read_json, run_cli

CONDITIONS = ("metric", "unit", "direction", "workload", "environment", "harness")


def measurement(value):
    return type(value) in (int, float) and math.isfinite(value) and value >= 0


def read_run(path, junit):
    run = read_json(path)
    if not has_text_fields(run, *CONDITIONS, "revision", "observation"):
        raise ValueError("missing benchmark conditions, revision or observation")
    unknown = run.keys() - {*CONDITIONS, "revision", "observation", "samples", "junit_sha256"}
    if unknown:
        raise ValueError("include all additional conditions in workload or environment")
    if run["direction"] not in ("higher", "lower"):
        raise ValueError("direction must be higher or lower")
    values = run.get("samples")
    if not isinstance(values, list) or len(values) < 3 or not all(map(measurement, values)):
        raise ValueError("supply at least three finite nonnegative measurements per revision")
    if not math.isfinite(median(values)):
        raise ValueError("sample median out of range")
    return run, checked_tests(run, junit)


def checked_tests(run, junit):
    if junit is None:
        if "junit_sha256" in run:
            raise ValueError("supply both original JUnit reports")
        return None
    raw = junit.read_bytes()
    if digest(raw) != run.get("junit_sha256"):
        raise ValueError("benchmark does not match JUnit report")
    results, failed, _ = read_results(raw, strict=True)
    if failed or set(results.values()) != {"passed"}:
        raise ValueError("benchmark needs a complete passing suite on both revisions")
    return results


def comparable_samples(before, after):
    left, old_tests = before
    right, new_tests = after
    for key in CONDITIONS:
        if left[key] != right[key]:
            raise ValueError(f"changed benchmark condition: {key}")
    if left["revision"] == right["revision"]:
        raise ValueError("expected different baseline and candidate revisions")
    if left["observation"] != right["observation"]:
        raise ValueError("observable results or side effects changed")
    if old_tests != new_tests:
        raise ValueError("expected identical test selectors on both revisions")
    old, new = left["samples"], right["samples"]
    if len(old) != len(new):
        raise ValueError("use the same sample count for both revisions")
    return old, new


def compare(before, after, target=None):
    old, new = comparable_samples(before, after)
    left, old_tests = before
    lower = left["direction"] == "lower"
    better, worse = (new, old) if lower else (old, new)
    signal = "overlap"
    if max(better) < min(worse):
        signal = "improved"
    elif min(better) > max(worse):
        signal = "regressed"
    result = dict(metric=left["metric"], unit=left["unit"], direction=left["direction"],
                  before=median(old), after=median(new), count=len(old),
                  ranges=[[min(old), max(old)], [min(new), max(new)]],
                  signal=signal, matched_tests=len(old_tests) if old_tests else None)
    if target is not None:
        if not measurement(target):
            raise ValueError("target must be finite and nonnegative")
        result["all_samples_meet_target"] = max(new) <= target if lower else min(new) >= target
    return result


@json_command(ParseError, OverflowError)
def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("before", type=Path)
    cli.add_argument("after", type=Path)
    cli.add_argument("--before-junit", type=Path)
    cli.add_argument("--after-junit", type=Path)
    cli.add_argument("--target", type=float, help="absolute threshold in the measurement unit")
    args = cli.parse_args()
    if bool(args.before_junit) != bool(args.after_junit):
        raise ValueError("provide both JUnit reports or neither")
    return compare(read_run(args.before, args.before_junit), read_run(args.after, args.after_junit), args.target)


if __name__ == "__main__":
    run_cli(main, stderr=True)
