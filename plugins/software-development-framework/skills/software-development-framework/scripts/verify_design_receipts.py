#!/usr/bin/env python3
"""Verify both review receipts and optionally save the complete reviewed Markdown design."""

import argparse
import json
from pathlib import Path
import sys

from design_file import save_reviewed_design
from design_intake import current_checkpoint
from delivery_scope import selected_items
from design_receipts import verify_design_evidence
from review_io import read_json, read_source, run_cli, unique_keys
from syntax_options import DETAIL_CHECKS, add_syntax_options, syntax_checks


def parse_args():
    cli = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    cli.add_argument("packet", type=Path, help="exact JSON sent to the logic reviewer")
    cli.add_argument("logic_receipt", type=Path)
    cli.add_argument("syntax_receipt", type=Path)
    cli.add_argument("file", help="exact candidate or - for standard input")
    cli.add_argument("--artifact", help="key in the reviewed packet's artifacts for a separate skeleton")
    cli.add_argument("--artifact-receipts", type=Path, help="JSON map from external skeleton IDs to their syntax receipts")
    cli.add_argument("--project", type=Path, help="project root for the current intake checkpoint")
    cli.add_argument("--task", help="intake task UUID")
    cli.add_argument("--module", action="append", default=[], metavar="NAME=R001,R002")
    add_syntax_options(cli, allow_native=True)
    cli.add_argument("--scope", choices=("section", "complete"), default="complete")
    output = cli.add_mutually_exclusive_group()
    output.add_argument("--no-save", action="store_true", help="verify only (default)")
    output.add_argument("--save-design", nargs="?", const=True, metavar="FILE.md",
                        help="save per requirement under docs/requirements/ and optionally export the complete draft")
    args = cli.parse_args()
    if args.task and args.project is None:
        cli.error("--task requires --project")
    if args.scope == "section" and args.task is None:
        cli.error("section verification needs --project and --task")
    if args.artifact and args.artifact_receipts:
        cli.error("--artifact checks one skeleton using the positional syntax receipt")
    if args.format == "native" and not args.artifact:
        cli.error("--format native requires --artifact")
    expected_checks = syntax_checks(cli, args)
    if args.module and args.save_design is None:
        cli.error("--module requires --save-design")
    if args.save_design is not None:
        if not (args.project and args.task):
            cli.error("--save-design requires --project and --task")
        if args.scope != "complete" or args.artifact is not None:
            cli.error("--save-design requires the complete design, not a section or artifact")
        if expected_checks != DETAIL_CHECKS:
            cli.error("--save-design requires --format markdown --require-behavior --require-tests")
    return args, expected_checks


def main():
    args, expected_checks = parse_args()
    try:
        raw = args.packet.read_bytes()
        packet = json.loads(raw.decode("utf-8-sig"), object_pairs_hook=unique_keys)
        logic = read_json(args.logic_receipt)
        syntax = read_json(args.syntax_receipt)
        artifact_receipts = read_json(args.artifact_receipts) if args.artifact_receipts else None
        source = read_source(args.file)
        current = current_checkpoint(args.project, args.task, packet, complete=args.scope == "complete")
        if "delivery_scope" in packet:
            if args.scope != "section":
                raise ValueError("a scoped design must be checked as --scope section")
            selected_items(packet, current)
        verify_design_evidence(raw, packet, logic, syntax, source, expected_checks, artifact=args.artifact,
                               artifact_receipts=artifact_receipts)
        if args.save_design is not None:
            if "task" not in packet or "intake_revision" not in packet:
                raise ValueError("--save-design requires task and intake_revision in the reviewed packet")
            saved = save_reviewed_design(args.project, current, packet, source, args.save_design, groups=args.module)
            print(json.dumps(saved, ensure_ascii=False))
            return 0
    except (OSError, ValueError, KeyError, TypeError, AttributeError, SyntaxError) as error:
        print(str(error), file=sys.stderr)
        return 1
    print("Current candidate and review evidence match both passing receipts.")
    return 0


if __name__ == "__main__":
    run_cli(main, stderr=True)
