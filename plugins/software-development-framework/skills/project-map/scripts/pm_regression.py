"""Plan candidate Python regression files from current sources, never from a prior verdict."""
from collections import defaultdict
import os
from pathlib import Path
import subprocess

from pm_index import SourceIndex, callers, dependencies
from pm_sources import index_sources
from pm_workspace import BUILDS, sources


def git_changes(root: Path, base: str) -> list[str]:
    def git(*cmd):
        result = subprocess.run(["git", *cmd], cwd=root, capture_output=True, check=False)
        if result.returncode:
            raise ValueError("cannot collect Git changes; verify the project root and base commit")
        return result.stdout

    commit = git("rev-parse", "--verify", "--end-of-options", base+"^{commit}").decode().strip()
    tracked = git("diff", "--no-ext-diff", "--no-textconv", "--relative", "--no-renames",
                  "--name-only", "-z", commit, "--", ".")
    added = git("ls-files", "--others", "--exclude-standard", "-z", "--", ".")
    return sorted({os.fsdecode(raw) for raw in (tracked+added).split(b"\0") if raw})


def changed_paths(root, changed):
    paths = set()
    for name in changed:
        if (not isinstance(name, str) or not name or Path(name).is_absolute() or name == "."
                or ".." in Path(name).parts or Path(name).as_posix() != name):
            raise ValueError("expected normalized project-relative change paths")
        path = root / name
        if path.resolve() != path or (path.exists() and not path.is_file()):
            raise ValueError("change paths must be regular project files or deleted paths")
        paths.add(name)
    return sorted(paths)


def test_module(name):
    filename = Path(name).name
    return filename.endswith(".py") and (filename.startswith("test_") or filename.endswith("_test.py"))


def regression_plan(root: Path, changed: list[str], limit: int = 50, *, index=None) -> dict:
    """Conservative reverse import closure plus table consumers and shared fixture changes."""
    return regression_context(root, changed, limit, index=index)["regression"]


def reverse_dependencies(rows, changed):
    units = index_sources([*rows, *changed])
    reverse, consumers = defaultdict(set), defaultdict(set)
    gaps = set()
    for file, facts in rows.items():
        for dep in dependencies(file, facts["imports"], units):
            reverse[dep].add(file)
        for table, _, _, _, refs, *_ in facts["tables"]:
            consumers[table.casefold()].add(file)
            for parent, _ in refs:
                consumers[parent.casefold()].add(file)
        if facts.get("incomplete") or facts["warnings"]:
            gaps.add(file)
    return reverse, consumers, gaps


def dev_test_scope(changed, tests, rows, reverse, consumers):
    """Classify complete candidates only when each changed file has a direct test."""
    direct, candidates = set(changed), set(tests)
    for file in changed:
        adjacent = reverse[file].copy()
        for table, *_ in rows[file]["tables"]:
            adjacent.update(consumers[table.casefold()])
        if file not in candidates and candidates.isdisjoint(adjacent):
            return {}
        direct.update(adjacent)
    via_caller = {test for file in direct for test in reverse[file] if test in candidates}
    scope = {test: "direct" if test in direct else "via-caller" if test in via_caller else "indirect"
             for test in tests}
    return {"devTestScope": scope}


def regression_context(root, changed, limit, *, index=None, development=False):
    root = root.resolve(strict=True)
    changed = changed_paths(root, changed)
    if not changed or limit < 1:
        raise ValueError("regression planning requires changed files and a positive test limit")
    index = index or SourceIndex(root, sources(root))
    rows = index.rows
    reverse, consumers, gaps = reverse_dependencies(rows, changed)
    broad = bool(gaps)  # Unknown imports/SQL can hide an upstream test.
    seeds = set(changed)
    for file in changed:
        name = Path(file).name
        if name == "conftest.py" or name in BUILDS or name.startswith("requirements"):
            broad = True
        if file not in rows or (file.endswith(".sql") and not rows[file]["tables"]):
            gaps.add(file)
            if file.endswith((".sql", ".py")):
                broad = True  # Deleted schema / import may no longer be discoverable.
        for table, *_ in rows.get(file, {}).get("tables", []):
            seeds.update(consumers[table.casefold()])
    affected = callers(seeds, reverse)
    tests = sorted(file for file in rows if test_module(file) and (broad or file in affected))
    plan = dict(changed=changed, tests=tests[:limit], total=len(tests), truncated=len(tests) > limit,
                scope="all-python-tests" if broad else "static", gapCount=len(gaps), gaps=sorted(gaps)[:8])
    report = dict(regression=plan)
    if development and not (broad or gaps or plan["truncated"]):
        report.update(dev_test_scope(changed, tests, rows, reverse, consumers))
    return report
