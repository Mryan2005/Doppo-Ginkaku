"""Browse the packaged /train exercises without loading project state."""
import argparse
import json
import os
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
STAGES = ("wish", "design", "dev")
ROUNDS = ("prompt", "variant", "exception")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    catalog = commands.add_parser("list", help="List IDs and titles only")
    catalog.add_argument("stage", nargs="?", choices=STAGES)
    show = commands.add_parser("show", help="Read just one round of one case")
    show.add_argument("id")
    show.add_argument("round", nargs="?", choices=ROUNDS, default="prompt")
    notes = commands.add_parser("notes", help="Optional discussion points for the initial prompt")
    notes.add_argument("id")
    args = parser.parse_args()
    if any(k.endswith("_ISOLATED_REVIEW") and v == "1" for k, v in os.environ.items()):
        parser.error("isolated reviewers cannot access training")

    cases = json.loads((ROOT / "assets/cases.json").read_text(encoding="utf-8"))
    if args.command == "list":
        result = {key: row["title"] for key, row in cases.items()
                  if not args.stage or key.startswith(args.stage + "-")}
    elif args.id not in cases:
        parser.error("unknown case ID, use list to see the available cases")
    elif args.command == "notes":
        guide = json.loads((ROOT / "references/case-notes.json").read_text(encoding="utf-8"))
        result = {"id": args.id, "discussion": guide[args.id]}
    else:
        row = cases[args.id]
        result = {"id": args.id, "stage": args.id.split("-")[0], "tags": row["tags"],
                  "round": args.round, "prompt": row[args.round]}
    print(json.dumps(result, ensure_ascii=False))


if __name__ == "__main__":
    main()
