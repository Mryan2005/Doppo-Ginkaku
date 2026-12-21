"""Print a GitHub repository ruleset for administrator review. Does not submit it."""
import argparse
import json
from pathlib import Path
import subprocess
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[2] /
                       "plugins/software-development-framework/skills/software-development-framework/scripts"))
from approvals import GATE


def ruleset(app_id, branch):
    ref = "refs/heads/" + branch
    if app_id <= 0 or subprocess.run(["git", "check-ref-format", ref], check=False).returncode:
        raise ValueError("provide a positive GitHub App ID and a branch name")
    return {
        "name": "Framework Approvals", "target": "branch", "enforcement": "active",
        "bypass_actors": [], "conditions": {"ref_name": {"include": [ref], "exclude": []}},
        "rules": [
            {"type": "pull_request", "parameters": {
                "required_approving_review_count": 0, "dismiss_stale_reviews_on_push": True,
                "require_code_owner_review": False, "require_last_push_approval": False,
                "required_review_thread_resolution": False,
            }},
            {"type": "required_status_checks", "parameters": {
                "strict_required_status_checks_policy": True,
                "required_status_checks": [{"context": GATE, "integration_id": app_id}],
            }},
        ],
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--app-id", type=int, required=True)
    parser.add_argument("--branch", required=True)
    args = parser.parse_args()
    print(json.dumps(ruleset(args.app_id, args.branch), indent=2))
