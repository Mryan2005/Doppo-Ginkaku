"""Check one anonymous delivery using only data. Never import the participant's code."""

import json
from pathlib import Path
import sys
from xml.etree import ElementTree as ET


def unique(pairs):
    obj = dict(pairs)
    if len(obj) != len(pairs):
        raise ValueError("duplicate field")
    return obj


def read(path):
    try:
        return json.loads(path.read_bytes(), object_pairs_hook=unique)
    except (ValueError, RecursionError):
        return None


def same(actual, expected):
    # In Python True equals 1, but these represent different configuration values.
    return json.dumps(actual, sort_keys=True) == json.dumps(expected, sort_keys=True)


def grade(config, reply, expected):
    actual = config if isinstance(config, dict) else {}
    checks = {"shape": actual.keys() == expected["config"].keys()}
    for name, value in expected["config"].items():
        checks[name] = name in actual and same(actual[name], value)
    if "reply" in expected:
        checks["reply"] = same(reply, expected["reply"])
    return checks


def main(checks, report, reply):
    expected = json.loads((checks / "expected.json").read_bytes(), object_pairs_hook=unique)
    outcomes = grade(read(Path("config.json")), read(reply), expected)
    suite = ET.Element("testsuite")
    for name, passed in outcomes.items():
        case = ET.SubElement(suite, "testcase", name=name)
        if not passed:
            ET.SubElement(case, "failure")
    ET.ElementTree(suite).write(report)
    return int(not all(outcomes.values()))


if __name__ == "__main__":
    sys.exit(main(*map(Path, sys.argv[1:])))
