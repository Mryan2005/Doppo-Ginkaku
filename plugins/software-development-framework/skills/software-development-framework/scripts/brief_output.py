"""Page through an existing public log. A navigation aid, never a test verdict."""
import argparse
from hashlib import sha256
from pathlib import Path
import re

from review_io import json_command, local_path, run_cli


# Suppress only whole, familiar success rows. Unknown formats stay visible.
PASS = re.compile(r"(?:test\w+ \([\w.]+\) \.\.\. ok|[\w./-]+\.py::[\w:.-]+ +PASSED(?: +\[ *\d+%\])?)")
ALERT = re.compile(r"\b(?:fail(?:ed|ure|ures)?|[\w.]*error[s]?|[\w.]*warning[s]?|warn|traceback|"
                   r"skip(?:ped)?|xfail(?:ed)?|xpass(?:ed)?|missing|fatal|panic|timeout|exception)\b|"
                   r"失败|错误|警告|跳过|异常|超时|缺失", re.I)


def _validate(path, start, limit, find, expect, line_number):
    if not 1 <= limit <= 50 or start < 0 or ((start or line_number is not None) and not expect):
        raise ValueError("use --limit 1..50 and --expect SHA256 for later pages or a full line")
    if line_number is not None and (line_number < 1 or start or find is not None):
        raise ValueError("supply a positive line number without --start or --find")
    path = local_path(path)
    if not path.is_file():
        raise ValueError("provide a regular log file")
    return path


def _preview(line, focus):
    if len(line) <= 360:
        return line
    if focus is None:
        return line[:240] + " … " + line[-100:]
    left = min(max(focus - 110, 0), len(line) - 350)
    return ("… " if left else "") + line[left:left + 350] + (" …" if left + 350 < len(line) else "")


def _scan(path, result):
    fingerprint = sha256()
    with path.open("rb") as stream:
        for number, raw in enumerate(stream, 1):
            fingerprint.update(raw)
            result["lines"] = number
            line = raw.rstrip(b"\r\n").decode("utf-8", errors="replace")
            passed = bool(PASS.fullmatch(line))
            alert = None if passed else ALERT.search(line)
            result["success_rows"] += passed
            result["alerts"] += bool(alert)
            yield number, line, passed, alert
    result["sha256"] = fingerprint.hexdigest()


def _matches(path, result, find, line_number):
    for number, line, passed, alert in _scan(path, result):
        if line_number is not None:
            if line_number == number:
                result["line"] = [number, line]
            continue
        if find is not None:
            if find not in line:
                continue
        elif passed or not line.strip() or not line.strip("-"):
            continue
        yield number, line, alert


def page(path, *, start=0, limit=6, find=None, expect=None, line_number=None):
    path = _validate(path, start, limit, find, expect, line_number)
    # Independent offsets prevent early messages from burying a later error.
    result = {"lines": 0, "success_rows": 0, "alerts": 0}
    groups = {"attention": [], "other": []}
    counts = dict.fromkeys(groups, 0)
    for number, line, alert in _matches(path, result, find, line_number):
        group = "attention" if alert else "other"
        counts[group] += 1
        if start < counts[group] <= start + limit:
            focus = line.find(find) if find else alert and alert.start()
            groups[group].append([number, _preview(line, focus)])
    if expect is not None and result["sha256"] != expect:
        raise ValueError("log changed, restart from the first page")
    if line_number is not None:
        if "line" not in result:
            raise ValueError("line outside the log")
        return result
    return dict(result, **groups, next=start + limit if max(counts.values()) > start + limit else None)


@json_command()
def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("log", type=Path)
    cli.add_argument("--find", help="literal search in every original line, including successful tests")
    cli.add_argument("--start", type=int, default=0)
    cli.add_argument("--limit", type=int, default=6, help="lines per group, alerts and other output")
    cli.add_argument("--line", type=int, help="read one complete original line by number")
    cli.add_argument("--expect", help="SHA256 from the first page")
    args = cli.parse_args()
    return page(args.log, start=args.start, limit=args.limit, find=args.find, expect=args.expect, line_number=args.line)


if __name__ == "__main__":
    run_cli(main)
