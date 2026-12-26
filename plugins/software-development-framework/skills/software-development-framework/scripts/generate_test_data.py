#!/usr/bin/env python3
"""Build test cases and practice datasets from scenarios supplied on standard input."""

import argparse
from contextlib import ExitStack
import json
import os
from pathlib import Path
import sys

from design_file import project_target
from review_io import json_command, nonempty, run_cli, unique_keys
from sample_render import GROUPS, render_samples


def _expand(row):
    """Share one action or grading rule across distinct inputs, optionally tabular."""
    if not isinstance(row, dict) or "inputs" not in row:
        yield row
        return
    base = row.copy()
    values = base.pop("inputs")
    if ("input" in base or not nonempty(base.get("id"))
            or not isinstance(values, list) or not values):
        raise ValueError("a batch needs an id and non-empty inputs instead of input")
    if "fields" in base:
        values = _records(base.pop("fields"), values)
    for index, value in enumerate(values, 1):
        yield dict(base, id=f"{base['id']}_{index}", input=value)


def _records(fields, values):
    if (not isinstance(fields, list) or not fields or not all(map(nonempty, fields))
            or len(set(fields)) != len(fields)):
        raise ValueError("fields must be unique nonblank column names")
    for index, row in enumerate(values, 1):
        if not isinstance(row, list) or len(row) != len(fields):
            raise ValueError(f"inputs row {index} must match the number of fields")
        yield dict(zip(fields, row, strict=True))


def build(args, packet):
    if not isinstance(packet, dict) or packet.keys() != set(GROUPS[args.kind]):
        raise ValueError("expected exactly these fields: " + ", ".join(GROUPS[args.kind]))
    counts = {}
    for group, count in (("cases", args.case_count), ("samples", args.sample_count)):
        if group in packet:
            if not isinstance(packet[group], list):
                raise ValueError(f"{group} must be a list")
            packet[group] = [item for row in packet[group] for item in _expand(row)]
            counts[group] = len(packet[group])
        if count is not None and (count < 1 or counts.get(group) != count):
            raise ValueError(f"requested {count} {group}, got {counts.get(group, 0)}")
    return counts, render_samples(args.kind, packet, output_format=args.format, paired=args.paired)


def _write(target, directory, data):
    fd = os.open(target, os.O_CREAT | os.O_EXCL | os.O_RDWR | getattr(os, "O_BINARY", 0),
                 0o600, dir_fd=directory)
    with os.fdopen(fd, "w+b") as stream:
        stream.write(data)
        stream.seek(0)
        if stream.read() != data:
            raise ValueError(f"could not verify {target.name}")


def save(project, folder, files):
    """Create a fresh, private bundle only after all requested outputs validate."""
    encoded = {name: text.encode("utf-8") for name, text in files.items()}
    with project_target(project, folder, True) as (root, parent), ExitStack() as stack:
        os.mkdir(root, 0o700, dir_fd=parent)
        directory = None
        if parent is not None:
            directory = os.open(root, os.O_DIRECTORY | os.O_RDONLY | os.O_NOFOLLOW, dir_fd=parent)
            stack.callback(os.close, directory)
        for name, data in encoded.items():
            _write(Path(name) if directory is not None else root / name, directory, data)
    return [f"{folder}/{name}" for name in files]


@json_command(SyntaxError, RecursionError)
def main():
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--kind", choices=GROUPS, required=True)
    parser.add_argument("--format", choices=("jsonl", "markdown"),
                        help="override the defaults for all outputs (Markdown tests, JSONL dataset)")
    parser.add_argument("--paired", action="store_true", help="match each sample to the corresponding test input")
    parser.add_argument("--case-count", type=int, help="required number of test cases after expansion")
    parser.add_argument("--sample-count", type=int, help="required number of training samples after expansion")
    parser.add_argument("--project", type=Path, default=Path.cwd())
    output = parser.add_mutually_exclusive_group()
    output.add_argument("--out", help="new project-relative directory for the generated files")
    output.add_argument("--no-save", action="store_true", help="return the documents without writing (default)")
    args = parser.parse_args()
    packet = json.loads(sys.stdin.buffer.read(), object_pairs_hook=unique_keys)
    counts, documents = build(args, packet)
    if args.out is not None:
        return dict(status="saved", counts=counts, files=save(args.project, args.out, documents))
    return dict(status="generated", counts=counts, files=documents)


if __name__ == "__main__":
    run_cli(main, stderr=True)
