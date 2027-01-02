"""The deployed GitHub App alone creates and updates the merge gate."""
import base64
from contextlib import contextmanager
import re
from tempfile import TemporaryDirectory
import time

from approvals import GATE, WORKFLOW, IncompleteEvidence, binding
from approvals.gate import gate, result, static_checks
from approvals.github import TemporaryFailure
from approvals.policy import voters
from approvals.repository import git, inspect_change, revision
from review import collect_spec, inspect_reviews
from review_safety import CHECKS as SAFEGUARDS


@contextmanager
def fetch(api, pr):
    """Fetch advertised refs into a fresh bare repository with an ephemeral installation token."""
    ref = pr["base"]["ref"]
    number = int(pr["number"])
    with TemporaryDirectory(prefix="approvals-git-") as root:
        git(root, "init", "--bare", "--quiet")
        git(root, "check-ref-format", "refs/heads/"+ref)
        auth = base64.b64encode(("x-access-token:" + api.token).encode()).decode()
        git(root, "fetch", "--quiet", "--no-tags", "--no-recurse-submodules", f"https://github.com/{api.repo}.git",
            f"+refs/heads/{ref}:refs/heads/target", f"+refs/pull/{number}/head:refs/heads/candidate",
            auth="Authorization: Basic " + auth)
        for key, branch in (("base", "target"), ("head", "candidate")):
            if revision(root, "refs/heads/"+branch) != pr[key]["sha"]:
                raise ValueError("PR 已更新，等待新版本")
        yield root


def identity(pr):
    return binding(pr["number"], pr["base"]["sha"], pr["head"]["sha"], pr["base"]["ref"])


def dispatch(api, pr):
    response = api.call("actions/workflows/framework-tests.yml/dispatches", "POST", {
        "ref": pr["base"]["ref"], "inputs": {"pr": str(pr["number"]), "head": pr["head"]["sha"]}})
    run_id = response["workflow_run_id"]
    if type(run_id) is not int or run_id <= 0:
        raise ValueError("无法绑定 GitHub Actions 运行")
    return run_id


def test_status(api, run_id, base):
    run = api.call(f"actions/runs/{run_id}")
    if (run["id"] != run_id or run["event"] != "workflow_dispatch" or run["run_attempt"] != 1
            or run["path"] != WORKFLOW or run["head_sha"] != base["sha"] or run["head_branch"] != base["ref"]):
        raise ValueError("Actions 的运行、工作流或目标分支版本不符")
    if run["status"] != "completed":
        return result("waiting", f"Actions 运行 {run_id}")
    return completed_test_status(api, run_id, run)


def completed_test_status(api, run_id, run):
    jobs = list(api.pages(f"actions/runs/{run_id}/jobs", "jobs", filter="latest"))
    reports = [m.groups() for job in jobs if (m := re.fullmatch(r"Framework result (\d+)/(\d+)", job["name"]))]
    if len(reports) != 1 or not any(job["name"] == "Framework tests" for job in jobs):
        return result("failed", f"Actions {run_id} 未提供唯一的测试计数与测试任务")
    count, total = map(int, reports[0])
    passed = (count == total > 0 and run["conclusion"] == "success"
              and all(job["conclusion"] == "success" for job in jobs))
    state = "passed" if passed else "timed_out" if run["conclusion"] == "timed_out" else "failed"
    note = f"{count}/{total} 项测试 · Actions {run_id} · {run['conclusion']}"
    if not passed:
        note += " " + "、".join(j["name"] for j in jobs if j["conclusion"] != "success")
    return result(state, note)


def human_status(api, pr, cfg, state, event):
    if cfg["mode"] == "team":
        return voters(cfg, pr, api.pages(f"pulls/{pr['number']}/reviews"), api.writable)
    user = pr["user"]
    sender = event.get("sender", {})
    if (event["kind"] == "confirm" and state.get("can_confirm")
            and event.get("check_id") == state["id"] and event.get("binding") == identity(pr)
            and event.get("sha") == pr["head"]["sha"] and sender.get("type") == "User"
            and sender.get("id") == user["id"] and user["type"] == "User"
            and (not cfg["approvals"]["require_write_access"] or api.writable(user))):
        state["confirmation"] = dict(binding=identity(pr), actor=user["id"], check_id=state["id"],
                                     login=user["login"], at=int(time.time()), delivery=event["delivery"])
    record = state.get("confirmation")
    if (record and record["binding"] == identity(pr) and record["actor"] == user["id"]
            and record["check_id"] == state["id"] and user["type"] == "User"
            and (not cfg["approvals"]["require_write_access"] or api.writable(user))):
        return [user["login"]], []
    return [], []


def update(api, state, data):
    api.call(f"check-runs/{state['id']}", "PATCH", data)
    state["can_confirm"] = any(item["identifier"] == "confirm-version" for item in data.get("actions", []))
    state["conclusion"] = data.get("conclusion")


def block(api, state, reason):
    update(api, state, dict(status="completed", conclusion="failure", actions=[],
                            output=dict(title="🔴 禁止合并", summary=reason)))


def check_event(event, state, api, pr):
    if event["kind"] in ("confirm", "rerun"):
        return (state.get("id") == event.get("check_id") and identity(pr) == event.get("binding")
                and event.get("sha") == pr["head"]["sha"])
    if event["kind"] == "comment":
        return event["sha"] == pr["head"]["sha"] and api.writable(event["sender"])
    return True


def current_pull_request(api, number):
    pr = api.call(f"pulls/{number}")
    base, head = pr["base"], pr["head"]
    if (base["repo"]["full_name"].lower() != api.repo.lower() or pr["number"] != number
            or not all(re.fullmatch("[a-f0-9]{40}", x["sha"]) for x in (base, head))):
        raise ValueError("PR 来源不符")
    return pr


def process(api, number, event, state, targets, save):
    """The sole worker serializes events. Old jobs never retarget a decision onto another SHA."""
    pr = current_pull_request(api, number)
    base, head = pr["base"], pr["head"]
    if base["ref"] not in targets or pr["state"] != "open":
        if state.get("id") and state.get("conclusion") == "success":
            block(api, state, "PR 已关闭或目标已更改")
        state.clear()
        save(state)
        return
    if not check_event(event, state, api, pr):
        return
    key = identity(pr)
    legacy = "workflow" in state and any(
        name not in state["cfg"]["checks"] or ("reviews" in state and name not in state["reviews"])
        for name in SAFEGUARDS
    )
    if state.get("key") != key or legacy or event["kind"] in ("rerun", "comment", "reopen"):
        if state.get("id") and state.get("conclusion") == "success":
            block(api, state, "已有新版本或已请求重审")
        run = api.call("check-runs", "POST", dict(name=GATE, head_sha=head["sha"], external_id=key,
                                                   status="in_progress"))
        state.clear()
        state.update(key=key, id=run["id"], started=time.time(), due=time.time()+20)
        save(state)
    try:
        evaluate(api, pr, event, state, save)
    except TemporaryFailure:
        # Do not accept stale evidence. A polling event can resume the same bound workflow.
        state["due"] = time.time()+30
        save(state)
        block(api, state, "暂时无法核对 GitHub 证据，稍后自动复查")
        save(state)
        raise
    except Exception as error:
        # Never expose raw git, test, reviewer or authentication diagnostics to contributors.
        state["due"] = None
        state["error"] = type(error).__name__
        block(api, state, str(error) if isinstance(error, IncompleteEvidence) else "独立证据缺失或处理异常。请核对目标分支配置、需求设计、Actions 与 App 日志，重新发起审查。")
        save(state)
        raise


def collect_evidence(api, pr, state, save):
    base, head, number = pr["base"], pr["head"], pr["number"]
    if "workflow" not in state:
        with fetch(api, pr) as root:
            cfg, change = inspect_change(root, base["sha"], head["sha"])
            state.update(cfg=cfg, change={k: v for k, v in change.items() if k != "diff"})
        state["workflow"] = dispatch(api, pr)
        save(state)
    cfg, change = state["cfg"], state["change"]
    deadline = state["started"] + cfg["timeout_minutes"] * 60
    tests = test_status(api, state["workflow"], base)
    finished = tests["state"] != "waiting"
    if finished and "reviews" not in state and time.time() < deadline:
        with fetch(api, pr) as root:
            _, full = inspect_change(root, base["sha"], head["sha"])
            if full["categories"] != change["categories"]:
                raise ValueError("变更类别已变化")
            simple = full["automated_only"]
            spec = None if simple else collect_spec(root, full, number)
        state["reviews"], state["threads"] = inspect_reviews(full, spec, tests)
        save(state)
    checks = {**state.get("reviews", static_checks(change)), "tests": tests}
    return checks, deadline, finished


def confirm_snapshot(api, pr, state, tests, save):
    base, head, number = pr["base"], pr["head"], pr["number"]
    # A required GitHub check belongs to a commit, not exclusively to one pull request.
    if any(p["number"] != number and p["head"]["sha"] == head["sha"]
           for p in api.pages("pulls", state="open")):
        block(api, state, "同一提交关联多个开放 PR，请分别使用独立提交")
        state["due"] = time.time()+120
        save(state)
        return False
    if test_status(api, state["workflow"], base) != tests:
        raise ValueError("测试证据发生变化")
    final = api.call(f"pulls/{number}")
    if (identity(final) != state["key"] or final["state"] != "open" or final["draft"]
            or final["base"]["ref"] != base["ref"]):
        raise ValueError("提交或目标版本已变动")
    return True


def evaluate(api, pr, event, state, save):
    base, _head, number = pr["base"], pr["head"], pr["number"]
    if "error" in state:
        return
    checks, deadline, finished = collect_evidence(api, pr, state, save)
    cfg, change = state["cfg"], state["change"]
    if "expired" not in state and time.time() >= deadline:
        state["expired"] = True
    if finished and "reviews" in state and time.time() < deadline:
        state["expired"] = False
    if state.get("expired"):
        update(api, state, dict(status="completed", conclusion="timed_out", actions=[],
                               output=dict(title="🔴 禁止合并 · 自动审查超时", summary="请核对执行环境后重审当前版本。")))
        state["due"] = None
        save(state)
        return
    latest = api.call(f"pulls/{number}")
    if identity(latest) != state["key"] or latest["state"] != "open" or latest["base"]["ref"] != base["ref"]:
        block(api, state, "审查期间 PR 已变化，需要重新核验")
        state["due"] = time.time()+1
        save(state)
        return
    approved, objections = human_status(api, latest, cfg, state, event)
    payload = gate(cfg, change, checks, approved, objections, draft=latest["draft"])
    if payload.get("conclusion") == "success":
        if not confirm_snapshot(api, pr, state, checks["tests"], save):
            return
    payload["details_url"] = f"https://github.com/{api.repo}/actions/runs/{state['workflow']}"
    update(api, state, payload)
    state["due"] = time.time() + (180 if finished else 20)
    save(state)
