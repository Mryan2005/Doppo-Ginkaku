#!/usr/bin/env python3
"""Run the independent syntax review on one exact candidate."""

import argparse
from pathlib import Path
import subprocess
import sys

from review_io import run_cli
from review_session import AGENTS, run_design_review, run_reviewer
from syntax_options import add_syntax_options, parser_arguments, syntax_checks


PROFILE = AGENTS / "syntax-compliance-reviewer.toml"
PARSER = Path(__file__).resolve().with_name("check_design_syntax.py")


def review_syntax(source, checks):
    parsed = subprocess.run(
        [sys.executable, "-B", str(PARSER), *parser_arguments(checks), "-"], input=source,
        capture_output=True, check=False, timeout=30,
    )
    diagnostic = parsed.stderr.decode("utf-8", errors="replace").strip()
    if parsed.returncode:
        return {
            "verdict": "blocked" if "SQL checking requires sqlglot" in diagnostic else "fail",
            "parser_error": diagnostic or f"syntax checker failed (exit {parsed.returncode})",
        }
    packet = {
        **checks,
        "content": source.decode("utf-8-sig"),
        "syntax_checker": {"passed": True, "diagnostics": diagnostic},
    }
    return run_reviewer(packet, profile=PROFILE)


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    add_syntax_options(cli)
    cli.add_argument("file", help="draft file or - for standard input")
    args = cli.parse_args()
    checks = syntax_checks(cli, args)

    def review(raw, receipt):
        receipt.update(review_syntax(raw, receipt["checks"]))

    receipt = dict(verdict="blocked", sha256=None, review_thread=None, diagnostics=[], checks=checks)
    return run_design_review(args.file, receipt, review)


if __name__ == "__main__":
    run_cli(main)
