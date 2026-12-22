#!/usr/bin/env python3
"""Read or replace the local default UI theme. Never edit the project's files."""

import sqlite3
import sys

from design_theme import validate_theme
from project_state import project_parser, read_state, replace_state, state_path
from review_io import json_command, run_cli


@json_command(SyntaxError, sqlite3.Error)
def main():
    cli = project_parser(__doc__)
    actions = cli.add_subparsers(dest="command", required=True)
    actions.add_parser("show")
    for action in ("set", "reset"):
        parser = actions.add_parser(action)
        parser.add_argument("revision", type=int, help="current revision returned by show")
    args = cli.parse_args()
    path = state_path(args.project)
    revision, theme = read_state(path, "theme")
    if args.command != "show":
        if args.revision != revision:
            raise ValueError("stale revision: run show and merge the current preferences")
        updated = validate_theme(sys.stdin.buffer.read().decode("utf-8-sig")) if args.command == "set" else None
        if updated != theme:
            revision = replace_state(path, "theme", revision, updated)
            theme = updated
    return {"revision": revision, "theme": theme}


if __name__ == "__main__":
    run_cli(main, stderr=True)
