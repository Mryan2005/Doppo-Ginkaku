#!/usr/bin/env python3
"""Assign the active roles to independent host sessions and check their separation."""
import argparse
import json
from pathlib import Path
import sys

from review_io import nonempty, unique_keys


PROFILES = {
    "coordination": "coordination", "requirements": "requirements", "architecture": "architecture",
    "design": "design", "development": "implementation", "testing": "dev-hidden-tester",
    "review": "dev-requirements-reviewer", "code_review": "dev-code-reviewer",
    "syntax": "syntax-compliance-reviewer", "logic": "logic-compliance-reviewer", "acceptance": "acceptance",
}
GROUPS = {
    "quick": [("development",), ("acceptance",)],
    "standard": [("coordination", "requirements", "architecture", "design"),
                 ("development",), ("review",), ("acceptance",)],
    "rigorous": [(role,) for role in ("coordination", "requirements", "architecture", "design", "syntax",
                                      "logic", "testing", "development", "review", "code_review", "acceptance")],
}


def schedule(mode):
    return [{role: f"agents/{PROFILES[role]}.toml" for role in group} for group in GROUPS[mode]]


def check_sessions(mode, sessions, verification=None):
    group = {role: index for index, roles in enumerate(GROUPS[mode]) for role in roles}
    if not isinstance(sessions, dict) or sessions.keys() != group.keys():
        raise ValueError("supply an actual host session ID for every planned role")
    assigned = {}
    for role, session in sessions.items():
        if not nonempty(session) or session != session.strip() or assigned.setdefault(session, group[role]) != group[role]:
            raise ValueError(f"{role} needs a separate host session")
    if verification is not None:
        if (verification.get("mode") != mode or verification.get("verification") != "independent"
                or verification.get("verifier") != sessions["acceptance"]
                or verification.get("developer") != sessions["development"]):
            raise ValueError("verification does not identify the assigned developer and verifier")
        for role in ("design", "syntax", "logic"):
            if mode == "rigorous" and verification.get("design_sessions", {}).get(role) != sessions[role]:
                raise ValueError(f"handoff differs from assigned {role}")
        if mode == "rigorous" and verification.get("test_author") != sessions["testing"]:
            raise ValueError("hidden suite differs from assigned author")
        for role, key in (("review", "requirements"), ("code_review", "code")):
            if role in sessions and verification.get("reviews", {}).get(key) != sessions[role]:
                raise ValueError(f"review receipt differs from assigned {role}")
    return len(assigned)


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--mode", type=str.lower, required=True, choices=tuple(GROUPS))
    cli.add_argument("--sessions", type=Path, help="role-to-session JSON from the host")
    cli.add_argument("--verification", type=Path, help="cross-check the independent /verify output")
    args = cli.parse_args()
    result = dict(mode=args.mode, groups=schedule(args.mode))
    if args.verification and not args.sessions:
        cli.error("--verification needs --sessions")
    try:
        if args.sessions:
            ids = json.loads(args.sessions.read_bytes(), object_pairs_hook=unique_keys)
            verification = json.loads(args.verification.read_bytes(), object_pairs_hook=unique_keys) if args.verification else None
            if args.verification and not isinstance(verification, dict):
                raise ValueError("expected independent verification report")
            result["distinct_sessions"] = check_sessions(args.mode, ids, verification)
    except (OSError, ValueError, AttributeError) as error:
        print(error, file=sys.stderr)
        return 1
    # This result concerns role assignment only. It must not double as a delivery verdict.
    print(json.dumps(result))
    return 0


if __name__ == "__main__":
    sys.exit(main())
