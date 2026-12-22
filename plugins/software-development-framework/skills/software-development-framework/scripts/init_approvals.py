#!/usr/bin/env python3
"""Scaffold Framework Approvals in one explicitly selected downstream project."""
import argparse
import json
from pathlib import Path
import sys
from textwrap import indent

from approvals import POLICY, WORKFLOW
from approvals.policy import policy

ASSETS = Path(__file__).resolve().parents[1] / "assets/approvals"
PLUGIN = ASSETS.parents[3]


def destination(root, name):
    path = root
    for part in Path(name).parts:
        path /= part
        if path.is_symlink():
            raise ValueError(f"审批路径不能经过符号链接 {path}")
        if path.exists() and not (path.is_file() if path == root / name else path.is_dir()):
            raise ValueError(f"审批路径类型不符 {path}")
    return path


def workflow(suite):
    suite = suite.strip("\r\n")
    if not suite.strip() or "GITHUB_OUTPUT" not in suite or "${{" in suite:
        raise ValueError("需要写入 GITHUB_OUTPUT 的测试脚本，不接受 GitHub 表达式")
    template = (ASSETS / "framework-tests.yml.in").read_text(encoding="utf-8")
    return template.replace("          # PROJECT_TEST_SUITE", indent(suite, " " * 10)).encode()


def _create_files(root, contents):
    for name, data in contents.items():
        path = destination(root, name)
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("xb") as output:
            output.write(data)
        if path.read_bytes() != data:
            raise ValueError(f"回读不一致 {path}")


def initialize(project, mode, *, suite=None, no_save=False):
    root = project.resolve(strict=True)
    if not root.is_dir():
        raise ValueError("请指定目标项目根目录")
    if (root.is_relative_to(PLUGIN) or
            (root / "plugins/software-development-framework/plugin.json").is_file()):
        raise ValueError("请指定使用插件的项目，不能写入插件自身")
    if mode not in ("personal", "team"):
        raise ValueError("需要明确选择个人或团队模式")

    # Check every path and existing policy before creating either file.
    config = destination(root, POLICY)
    tests = destination(root, WORKFLOW)
    contents = {}
    kept = []
    if config.exists():
        kept.append(POLICY)
        raw = config.read_bytes()
    else:
        raw = contents[POLICY] = (ASSETS / f"{mode}.yml").read_bytes()
    if policy(raw)["mode"] != mode:
        raise ValueError("已有审批模式与请求不符，初始化不会覆盖已有配置")
    if tests.exists():
        kept.append(WORKFLOW)
    elif suite is not None:
        contents[WORKFLOW] = workflow(suite)

    if not no_save:
        _create_files(root, contents)

    return {"project": str(root), "mode": mode, "preview" if no_save else "created": list(contents),
            "preserved": kept, "needs_test_suite": WORKFLOW not in kept and WORKFLOW not in contents,
            "remote": "未操作 GitHub，App 和必要检查的启用状态需另行核实"}


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--project", type=Path, required=True)
    cli.add_argument("--mode", choices=["personal", "team"], required=True)
    cli.add_argument("--no-save", action="store_true")
    runners = cli.add_mutually_exclusive_group()
    runners.add_argument("--unittest", action="store_true", help="Python unittest discovery under tests/")
    runners.add_argument("--suite-stdin", action="store_true", help="embed a reviewed Bash test step from stdin")
    args = cli.parse_args()
    try:
        suite = None
        if args.unittest:
            if not (args.project / "tests").is_dir():
                raise ValueError("未找到 tests/，请核对项目实际测试入口")
            suite = (ASSETS / "unittest.sh").read_text(encoding="utf-8")
        elif args.suite_stdin:
            suite = sys.stdin.read()
        result = initialize(args.project, args.mode, suite=suite, no_save=args.no_save)
    except (OSError, ValueError) as error:
        cli.error(str(error))
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
