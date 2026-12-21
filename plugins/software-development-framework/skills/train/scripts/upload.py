"""Preview selected drafts, prepare GitHub connector calls or submit via gh."""
import argparse
from base64 import b64decode, b64encode
from hashlib import sha256
import json
import re
import subprocess
from urllib.parse import urlencode

from case_library import check_access, export_case, load_cases, parse_batch, read_draft


REPO = "Mryan2005/Doppo-Ginkaku"
DIRECTORY = "plugins/software-development-framework/skills/train/assets/community"
BASE = "main"


def preview(ids, fork):
    if not 1 <= len(ids) <= 10 or len(set(ids)) != len(ids):
        raise ValueError("select 1 to 10 distinct local draft IDs")
    source = REPO
    if fork:
        if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9-]{0,38}", fork):
            raise ValueError("expected the owner of an existing fork")
        source = fork + "/" + REPO.split("/")[1]
    batch = [export_case(key, read_draft(key)) for key in sorted(ids)]
    content = json.dumps(batch, indent=2, ensure_ascii=False) + "\n"
    parse_batch(content.encode(), load_cases())
    key = sha256(content.encode()).hexdigest()[:16]
    branch = "train/cases-" + key
    info = {
        "repository": REPO, "base": BASE, "source": source, "branch": branch,
        "path": f"{DIRECTORY}/{key}.json", "content": content,
        "title": f"Contribute {len(ids)} training {'case' if len(ids) == 1 else 'cases'} [{key}]",
        "body": "Add user-supplied /train exercises for review.\n\n" + ", ".join(sorted(ids)),
    }
    info["digest"] = sha256(json.dumps(info, sort_keys=True).encode()).hexdigest()
    return info


def plan(info, approved):
    if approved != info["digest"]:
        raise ValueError("approval does not match this preview")
    source, branch = info["source"], info["branch"]
    head = branch if source == REPO else source.split("/")[0] + ":" + branch
    return {
        "create_branch": {"repository_full_name": source, "branch_name": branch},
        "create_file": {"repository_full_name": source, "path": info["path"], "branch": branch,
                        "content": info["content"], "message": info["title"]},
        "create_pull_request": {"repository_full_name": REPO, "base": BASE, "head": head,
                                "title": info["title"], "body": info["body"]},
    }


def api(endpoint, method="GET", payload=None):
    command = ["gh", "api", "--hostname", "github.com", "--method", method, endpoint]
    if payload is not None:
        command.extend(["--input", "-"])
    result = subprocess.run(command, capture_output=True, timeout=45,
                            input=json.dumps(payload).encode() if payload is not None else None)
    if result.returncode:
        raise ValueError(f"GitHub {method} {endpoint} failed, check remote state before retrying")
    return json.loads(result.stdout)


def submit(calls):
    """CLI fallback. Never use a local checkout, inferred remote or the default branch for writes."""
    branch = calls["create_branch"]["branch_name"]
    file = calls["create_file"]
    source = file["repository_full_name"]
    target, upstream = f"repos/{source}", f"repos/{REPO}"
    owner = source.split("/")[0]
    if source != REPO:
        parent = api(target).get("parent", {}).get("full_name")
        if parent != REPO:
            raise ValueError("source must be an existing fork of this plugin repository")
    query = urlencode({"base": BASE, "head": owner + ":" + branch, "state": "all"})
    existing = api(f"{upstream}/pulls?{query}")
    if existing:
        return {"status": "existing", "url": existing[0]["html_url"], "state": existing[0]["state"]}

    base = api(f"{upstream}/branches/{BASE}")["commit"]["sha"]
    ref = "refs/heads/" + branch
    created = api(f"{target}/git/refs", "POST", {"ref": ref, "sha": base})
    if created["object"]["sha"] != base or created["ref"] != ref:
        raise ValueError("unexpected GitHub branch, stopped before file upload")
    stored = api(f"{target}/contents/{file['path']}", "PUT", {
        "message": file["message"], "branch": branch,
        "content": b64encode(file["content"].encode()).decode("ascii"),
    })
    sha = stored["commit"]["sha"]
    diff = api(f"{target}/compare/{base}...{sha}")
    if [(f["filename"], f["status"]) for f in diff["files"]] != [(file["path"], "added")]:
        raise ValueError("unexpected branch diff, no PR opened")
    check = api(f"{target}/contents/{file['path']}?ref={sha}")
    if b64decode(check["content"]) != file["content"].encode():
        raise ValueError("uploaded file does not match preview, no PR opened")
    fields = calls["create_pull_request"]
    pr = api(f"{upstream}/pulls", "POST", {k: fields[k] for k in ("title", "body", "base", "head")})
    if (pr["head"]["sha"] != sha or pr["base"]["ref"] != BASE
            or pr["base"]["repo"]["full_name"] != REPO):
        raise ValueError("PR response mismatch, inspect GitHub before retrying")
    return {"status": "submitted", "url": pr["html_url"], "sha": sha}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("preview", "plan", "submit"))
    parser.add_argument("ids", nargs="+")
    parser.add_argument("--fork", help="owner of an existing same-name fork")
    parser.add_argument("--approved", help="digest of the preview explicitly approved by the user")
    args = parser.parse_args()
    try:
        check_access()
        result = preview(args.ids, args.fork)
        if args.action != "preview":
            result = plan(result, args.approved)
        if args.action == "submit":
            result = submit(result)
    except (ValueError, KeyError, TypeError, OSError, subprocess.TimeoutExpired) as exc:
        parser.error(str(exc))
    print(json.dumps(result, ensure_ascii=False))


if __name__ == "__main__":
    main()
