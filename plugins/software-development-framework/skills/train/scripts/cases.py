"""Browse the packaged /train exercises without loading project state."""
import argparse
import json
import sys

from case_library import (ROOT, ROUNDS, STAGES, check_access, create_draft,
                          draft_directory, load_cases, read_draft)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    catalog = commands.add_parser("list", help="List IDs and titles only")
    catalog.add_argument("stage", nargs="?", choices=STAGES)
    catalog.add_argument("--drafts", action="store_true")
    create = commands.add_parser("create", help="Create one local case from fresh JSON on stdin")
    create.add_argument("--no-save", action="store_true")
    show = commands.add_parser("show", help="Read just one round of one case")
    show.add_argument("id")
    show.add_argument("--drafts", action="store_true")
    show.add_argument("round", nargs="?", choices=ROUNDS, default="prompt")
    notes = commands.add_parser("notes", help="Optional discussion points for the initial prompt")
    notes.add_argument("id")
    args = parser.parse_args()
    try:
        check_access()
        if args.command == "create":
            output = create_draft(sys.stdin.buffer.read(131073), not args.no_save)
        elif getattr(args, "drafts", False):
            if args.command == "list":
                drafts = {p.stem: read_draft(p.stem) for p in sorted(draft_directory().glob("*.json"))}
            else:
                drafts = {args.id: read_draft(args.id)}
            output = select(args, drafts)
        else:
            # Corrected community prompts have new content IDs. Only redirect published lookups.
            if args.command in ("show", "notes") and args.id == "design-dd8f0cbd4f19":
                args.id = "design-4dd50ea8d48b"
            output = select(args, load_cases())
    except (ValueError, OSError) as exc:
        parser.error(str(exc))
    print(json.dumps(output, ensure_ascii=False))


def select(args, cases):
    if args.command == "list":
        result = {key: row["title"] for key, row in cases.items()
                  if not args.stage or key.startswith(args.stage + "-")}
    elif args.id not in cases:
        raise ValueError("unknown case ID, use list to see the available cases")
    elif args.command == "notes":
        guide = json.loads((ROOT / "references/case-notes.json").read_text(encoding="utf-8"))
        result = {"id": args.id, "discussion": guide.get(args.id)}
    else:
        row = cases[args.id]
        if args.round not in row:
            raise ValueError("case has no such round")
        result = {"id": args.id, "stage": args.id.split("-")[0], "tags": row["tags"],
                  "round": args.round, "prompt": row[args.round]}
    return result


if __name__ == "__main__":
    main()
