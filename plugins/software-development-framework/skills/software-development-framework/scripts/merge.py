#!/usr/bin/env python3
"""Local preflight and user-authorized GitHub operations. No check publishing privileges."""
import argparse
import json
import os
from pathlib import Path
import sys

from approvals import POLICY
from approvals.github import GitHub, active_check, effective_app
from approvals.gate import static_checks
from approvals.policy import requirement
from approvals.repository import base_policy, git, inspect_change, revision


def _approval_check(api, pr, command, app_id):
    issuer = effective_app(api, pr) if command == "merge" or not app_id else app_id
    if app_id and issuer != app_id:
        raise ValueError("Ruleset 的 App 与指定 App 不一致")
    return active_check(api, pr, issuer)


def remote(api, number, command, expected=None, authorized=False, app_id=None, post_request=False):
    pr = api.call(f"pulls/{number}")
    if pr["state"] != "open" or pr["base"]["repo"]["full_name"].lower() != api.repo.lower():
        raise ValueError("需要当前仓库的开放 PR")
    sha = pr["head"]["sha"]
    if command == "review":
        if not post_request:
            raise ValueError("需明确获准在 PR 发布复查请求，或在 GitHub 点击重新运行")
        api.call(f"issues/{number}/comments", "POST", {"body": "/framework review " + sha})
        return {"requested": True, "head": sha}
    run = _approval_check(api, pr, command, app_id)
    if command == "status":
        return dict(head=sha, base=pr["base"]["sha"], check_id=run["id"], status=run["status"],
                    conclusion=run["conclusion"], summary=run["output"]["summary"])
    if command != "merge" or not authorized or expected != sha:
        raise ValueError("需要用户明确授权合并当前完整 head SHA")
    if run["status"] != "completed" or run["conclusion"] != "success":
        raise ValueError("当前版本尚未通过 Framework Approvals")
    current = api.call(f"pulls/{number}")
    if (current["draft"] or current["state"] != "open" or current.get("mergeable") is not True
            or current["head"]["sha"] != sha or current["base"]["sha"] != pr["base"]["sha"]
            or current["base"]["ref"] != pr["base"]["ref"]):
        raise ValueError("PR 已变动或不可合并")
    result = api.call(f"pulls/{number}/merge", "PUT", {"sha": sha})
    if result.get("merged") is not True:
        raise ValueError("GitHub 未合并此版本")
    return {"merged": True, "sha": result["sha"]}


def local(root, base, command):
    target = revision(root, base)
    # A template, working-tree edit or candidate PR cannot opt the base branch in.
    if not git(root, "ls-tree", "-z", target, "--", POLICY):
        return dict(base=target, policy_present=False, preflight_only=True,
                    note="目标分支无审批配置。按项目实际规则和 GitHub 必要检查核对合并条件。")
    if command == "policy":
        return dict(base=target, policy_present=True, policy=base_policy(root, target))
    cfg, change = inspect_change(root, target, revision(root, "HEAD"))
    level, count = requirement(cfg, change["categories"])
    return dict(preflight_only=True, policy_present=True, dirty=bool(git(root, "status", "--porcelain")),
                base=target, head=change["head"], paths=change["paths"], categories=change["categories"],
                mode=cfg["mode"], risk=level, required_approvals=count, local_checks=static_checks(change),
                pending="远端独立审查、测试与人工审批以 GitHub App 为准")


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    actions = cli.add_subparsers(dest="command", required=True)
    for name in ("policy", "check"):
        cmd = actions.add_parser(name)
        cmd.add_argument("--project", type=Path, default=Path.cwd())
        cmd.add_argument("--base", required=True, help="fetched target branch or immutable SHA")
    for name in ("review", "status", "merge"):
        cmd = actions.add_parser(name)
        if name == "review":
            cmd.add_argument("--post-request", action="store_true", help="post a visible PR review request comment")
        cmd.add_argument("--repo", required=True)
        cmd.add_argument("--pr", type=int, required=True)
        cmd.add_argument("--app-id", type=int, help="trusted integration ID while configuring the ruleset")
    cmd.add_argument("--expected-head", required=True)
    cmd.add_argument("--authorized", action="store_true", help="only after explicit user authorization for this PR")
    args = cli.parse_args()
    try:
        if args.command in ("check", "policy"):
            result = local(args.project, args.base, args.command)
        else:
            api = GitHub(args.repo, os.environ.get("GH_TOKEN") or os.environ.get("GITHUB_TOKEN"))
            result = remote(api, args.pr, args.command, getattr(args, "expected_head", None),
                            getattr(args, "authorized", False), args.app_id, getattr(args, "post_request", False))
        print(json.dumps(result, ensure_ascii=False, indent=2))
    except (OSError, ValueError, KeyError, TypeError, SyntaxError, RecursionError) as error:
        print(json.dumps({"blocked": True, "reason": str(error)}, ensure_ascii=False))
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
