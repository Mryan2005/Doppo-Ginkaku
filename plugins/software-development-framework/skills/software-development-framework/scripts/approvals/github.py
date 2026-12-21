"""Small authenticated GitHub.com client. No credentials in URLs or error messages."""
import json
import re
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode, quote
from urllib.request import build_opener, HTTPRedirectHandler, Request

from . import GATE, binding


class TemporaryFailure(ValueError):
    """GitHub or the network could not supply a current result."""


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


def request(token, route, method="GET", body=None):
    headers = {"Authorization": f"Bearer {token}", "Accept": "application/vnd.github+json",
               "Content-Type": "application/json", "X-GitHub-Api-Version": "2026-03-10",
               "User-Agent": "Framework-Approvals"}
    data = None if body is None else json.dumps(body).encode()
    req = Request("https://api.github.com/" + route, data, headers, method=method)
    try:
        with build_opener(NoRedirect).open(req, timeout=20) as response:
            raw = response.read()
            return json.loads(raw) if raw else None
    except HTTPError as exc:
        error = TemporaryFailure if exc.code in (408, 429) or exc.code >= 500 else ValueError
        raise error(f"GitHub API HTTP {exc.code}") from None
    except (URLError, TimeoutError, ConnectionError):
        raise TemporaryFailure("GitHub API 无法连接") from None


def repository(name):
    if not re.fullmatch(r"[A-Za-z0-9-]+/[A-Za-z0-9._-]+", name) or name.split("/")[1] in (".", ".."):
        raise ValueError("需要 OWNER/REPO")
    return name


class GitHub:
    def __init__(self, repo, token):
        self.repo, self.token = repository(repo), token
        if not token:
            raise ValueError("需要提供 GitHub 凭据")

    def call(self, route, method="GET", body=None):
        return request(self.token, f"repos/{self.repo}/{route}", method, body)

    def pages(self, route, field=None, **filters):
        for page in range(1, 1001):
            response = self.call(route + "?" + urlencode(dict(filters, page=page, per_page=100)))
            items = response[field] if field else response
            if not isinstance(items, list):
                raise ValueError("GitHub 返回数据不完整")
            yield from items
            if len(items) < 100:
                return
        raise ValueError("GitHub 分页超出安全上限")

    def writable(self, user):
        if user.get("type") != "User":
            return False
        info = self.call("collaborators/" + quote(user["login"], safe="") + "/permission")
        return (info["user"]["id"] == user["id"] and
                (info["permission"] in ("admin", "maintain", "write") or
                 info["user"].get("permissions", {}).get("push") is True))


def effective_app(api, pr):
    name = quote(pr["base"]["ref"], safe="")
    rules = api.pages("rules/branches/" + name)
    ids = {check.get("integration_id") for rule in rules if rule["type"] == "required_status_checks"
           and rule["parameters"].get("strict_required_status_checks_policy") is True
           for check in rule["parameters"]["required_status_checks"] if check["context"] == GATE}
    if len(ids) != 1 or not all(type(i) is int and i > 0 for i in ids):
        raise ValueError("目标分支缺少绑定指定 GitHub App 且要求同步最新目标版本的必要 Merge Gate")
    return ids.pop()


def active_check(api, pr, app_id):
    sha = pr["head"]["sha"]
    runs = [r for r in api.pages(f"commits/{sha}/check-runs", "check_runs", check_name=GATE,
                                 filter="all", app_id=app_id)
            if r["name"] == GATE and r["app"]["id"] == app_id and r["head_sha"] == sha]
    latest = max(runs, key=lambda r: r["id"], default=None)
    if not latest or latest.get("external_id") != binding(pr["number"], pr["base"]["sha"], sha, pr["base"]["ref"]):
        raise ValueError("未找到绑定当前 PR、目标版本和提交的最新检查")
    return latest
