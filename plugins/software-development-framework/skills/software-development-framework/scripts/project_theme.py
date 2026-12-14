#!/usr/bin/env python3
"""Read or replace the local default UI theme. Never edit the project's files."""

import argparse
import json
from pathlib import Path
import sqlite3
import sys

from design_theme import validate_theme
from project_state import read_state, replace_state, state_path


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--project", type=Path, required=True)
    actions = cli.add_subparsers(dest="command", required=True)
    actions.add_parser("show")
    for action in ("set", "reset"):
        parser = actions.add_parser(action)
        parser.add_argument("revision", type=int, help="current revision returned by show")
    args = cli.parse_args()
    try:
        path = state_path(args.project)
        revision, theme = read_state(path, "theme")
        if args.command != "show":
            if args.revision != revision:
                raise ValueError("stale revision: run show and merge the current preferences")
            updated = validate_theme(sys.stdin.buffer.read().decode("utf-8-sig")) if args.command == "set" else None
            if updated != theme:
                revision = replace_state(path, "theme", revision, updated)
                theme = updated
        print(json.dumps({"revision": revision, "theme": theme}, ensure_ascii=False))
    except (OSError, ValueError, SyntaxError, sqlite3.Error) as error:
        print(str(error), file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")
    sys.exit(main())
