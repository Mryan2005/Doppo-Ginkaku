"""Fail-closed policy parsing, risk and human review accounting shared by CLI and App."""
from fnmatch import fnmatchcase
from pathlib import PurePosixPath
import re

import yaml

from review_safety import CHECKS as SAFEGUARDS
from . import POLICY, WORKFLOW

LABELS = dict(requirements="需求完成度", design="设计一致性", code_review="源码审查",
              privacy="隐私检查", security="安全检查", tests="自动化测试", architecture="架构检查", reuse="代码复用")
CATEGORIES = dict(docs="文档或注释", feature="普通功能", api="公共接口", database="数据库迁移",
                  auth="权限与身份认证", architecture="核心架构", policy="审批规则")
LEVEL = dict(docs="low", feature="normal", api="normal", database="high",
             auth="high", architecture="high", policy="high")
CONFIRM = {"api", "database", "auth", "architecture", "policy"}
DEFAULTS = {
    "version": 1, "mode": "team",
    "checks": {key: "advisory" if key == "reuse" else "required" for key in LABELS},
    "approvals": {"exclude_authors": True, "require_write_access": True, "dismiss_stale_approvals": True},
    "risk": {"low": {"approvals": 0}, "normal": {"approvals": 1}, "high": {"approvals": 2}},
    "personal_confirm": sorted(CONFIRM), "paths": {}, "timeout_minutes": 30,
    "on_check_failure": "block", "on_timeout": "block", "auto_merge": False,
}


class StrictLoader(yaml.SafeLoader):
    def compose_node(self, parent, index):
        if self.check_event(yaml.AliasEvent):
            raise ValueError("审批配置不支持 YAML 别名")
        return super().compose_node(parent, index)

    def construct_mapping(self, node, deep=False):
        data = super().construct_mapping(node, deep)
        if len(data) != len(node.value) or not all(isinstance(k, str) for k in data):
            raise ValueError("审批配置包含重复字段或非文本键")
        return data


def merge_policy(defaults, obj):
    if not isinstance(obj, dict) or obj.keys() - defaults.keys():
        raise ValueError("审批配置含未知或类型错误的字段")
    out = {}
    for key, default in defaults.items():
        item = obj.get(key, default)
        if type(item) is not type(default):
            raise ValueError(f"审批配置字段类型错误 {key}")
        out[key] = merge_policy(default, item) if isinstance(default, dict) and default else item
    return out


def validate_paths(cfg):
    if any(not isinstance(k, str) or k not in LEVEL for k in cfg["personal_confirm"]):
        raise ValueError("未知的个人确认类别")
    for k, patterns in cfg["paths"].items():
        if (k not in CONFIRM or not isinstance(patterns, list)
                or any(not isinstance(s, str) or not s.strip() for s in patterns)):
            raise ValueError("paths 需要风险类别和路径模式数组")


def policy(raw):
    if not raw or len(raw) > 65536:
        raise ValueError("缺少有效的目标分支审批配置")
    try:
        value = yaml.load(raw, Loader=StrictLoader)
    except (yaml.YAMLError, RecursionError) as exc:
        raise ValueError("无法解析审批配置") from exc

    cfg = merge_policy(DEFAULTS, value)
    if value.get("version") != 1 or value.get("mode") not in ("personal", "team"):
        raise ValueError("需要 version 1 和 personal 或 team 模式")
    if (cfg["auto_merge"] or cfg["on_check_failure"] != "block" or cfg["on_timeout"] != "block"
            or not 1 <= cfg["timeout_minutes"] <= 120):
        raise ValueError("只支持阻止失败和超时、关闭自动合并，超时范围 1 到 120 分钟")
    if set(cfg["checks"].values()) - {"advisory", "required"}:
        raise ValueError("检查级别须为 required 或 advisory")
    if any(cfg["checks"][key] != "required" for key in SAFEGUARDS):
        raise ValueError("隐私和安全检查必须为 required")
    counts = [row["approvals"] for row in cfg["risk"].values()]
    if not 0 <= counts[0] <= counts[1] <= counts[2] <= 100:
        raise ValueError("各风险级别人数必须在 0 到 100 之间，且不得随风险降低")
    validate_paths(cfg)
    return cfg


def source_tags(name, file, changed_lines, tags):
    tokens = set(re.findall(r"[a-z0-9]+", name))
    if tokens & {"migrate", "migrations", "migration", "schema", "alembic", "flyway"} or file.suffix == ".sql":
        tags.add("database")
    if tokens & {"auth", "authz", "authn", "authentication", "authorization", "permissions", "permission",
                 "acl", "rbac", "oauth", "login", "security", "identity", "jwt", "iam", "roles"}:
        tags.add("auth")
    if tokens & {"core", "architecture", "bootstrap", "kernel", "infrastructure"}:
        tags.add("architecture")
    if (tokens & {"api", "openapi", "swagger", "proto", "graphql", "routes", "public", "interfaces"}
            or re.search(r"(?m)^\s*(?:@[\w.]+\.(?:get|post|delete|put|patch|route)\(|export\s|public\s|pub\s|func\s+(?:\([^)]+\)\s+)?[A-Z]|"
                         r"(?:async )?def [^_\s]\w*\(|class [^_\s]\w*)", changed_lines)):
        tags.add("api")
    if re.search(r"(?i)\b(?:alter|create|drop)\s+(?:table|schema|index)\b", changed_lines):
        tags.add("database")
    if re.search(r"(?i)\b(?:authorize|authenticate|login_required|(?:check|has|requires?)_?permissions?|is_admin|has_role)\b", changed_lines):
        tags.add("auth")


def categories(path, changed_lines, comment, cfg):
    name = path.lower()
    file = PurePosixPath(name)
    tags = {key for key, globs in cfg["paths"].items() if any(fnmatchcase(path, g) for g in globs)}
    if (name.startswith((".github/framework/", ".github/workflows/", ".github/actions/",
                         "tools/framework-approvals/")) or name in (POLICY, WORKFLOW, ".github/codeowners")
            or "/scripts/approvals/" in name):
        return tags | {"policy"}
    if file.name == "agents.md":
        return tags | {"policy"}
    doc = file.suffix in {".md", ".rst", ".adoc"} and file.name != "skill.md" and "/skills/" not in name
    plain = file.suffix == ".txt" and (name.startswith("docs/") or file.stem in {
        "readme", "license", "changelog", "contributing"})
    if not tags and (comment or doc or plain):
        return {"docs"}
    if (set(file.parts) & {"test", "tests", "__tests__"} or file.name.startswith("test_")
            or file.name.endswith(("_test.py", "_test.go", ".spec.ts", ".test.js"))):
        return tags or {"feature"}
    source_tags(name, file, changed_lines, tags)
    return tags or {"feature"}


def requirement(cfg, tags):
    if not tags or not set(tags) <= LEVEL.keys():
        raise ValueError("未识别的变更范围")
    level = max((LEVEL[t] for t in tags), key=("low", "normal", "high").index)
    need = (int(bool(set(tags) & set(cfg["personal_confirm"]))) if cfg["mode"] == "personal"
            else cfg["risk"][level]["approvals"])
    return level, need


def voters(cfg, pr, reviews, can_write):
    """GitHub supplies chronological reviews. Comments never supersede decisions."""
    options = cfg["approvals"]
    last = {}
    for review in reviews:
        user = review.get("user") or {}
        if user.get("type") != "User" or not user.get("id") or not user.get("login"):
            continue
        if review["state"] in ("APPROVED", "CHANGES_REQUESTED", "DISMISSED"):
            last[user["id"]] = review
    approved, changes = [], []
    for reviewer, review in last.items():
        user = review["user"]
        if options["exclude_authors"] and reviewer == pr["user"]["id"]:
            continue
        if review["state"] == "DISMISSED":
            continue
        if (options["dismiss_stale_approvals"] and review["state"] == "APPROVED"
                and review.get("commit_id") != pr["head"]["sha"]):
            continue
        if options["require_write_access"] and not can_write(user):
            continue
        (approved if review["state"] == "APPROVED" else changes).append(user["login"])
    return sorted(approved), sorted(changes)
