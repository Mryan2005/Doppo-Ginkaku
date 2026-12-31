"""Cross-stage accuracy and cost controls. All projects and indexes are disposable."""
import json
import os
import subprocess
import unittest
from unittest.mock import patch

if __package__:
    from .map_fixture import MapCase
else:
    from map_fixture import MapCase

from pm_index import SourceIndex
from pm_regression import git_changes, regression_plan
from pm_workspace import manifest
from pm_quality import duplicate_lines, cycles
import pm_graph


class IncrementalMap(MapCase):
    def setUp(self):
        super().setUp("app")
        self.save("data.py", 'def save_favorite(): return "INSERT INTO favorites(id) VALUES (1)"\n')
        self.save("schema.sql", "CREATE TABLE favorites(id INTEGER, owner INTEGER);\n")
        self.save("identity.py", "def current_user(): return 7\n")
        self.save("service.py", "from data import save_favorite\nclass FavoriteService:\n"
                   "    def add(self): return save_favorite()\n")
        self.save("api.py", 'from service import FavoriteService\nfrom identity import current_user\n'
                   '@app.post("/favorites")\ndef bookmark():\n    current_user()\n    return FavoriteService().add()\n')
        self.save("tests/test_api.py", "from api import bookmark\ndef test_favorite(): assert bookmark()\n")
        self.save("other.py", 'secret = "omit-me-from-index"\ndef elsewhere(): return 0\n')
        self.save("tests/test_old.py", "from other import elsewhere\ndef test_old(): assert elsewhere() == 0\n")

    def run_cli(self, *args, ok=True):
        text = self.output(*args, ok=ok)
        if not ok:
            return text
        self.assertNotIn("omit-me-from-index", text)
        return json.loads(text)

    def page(self, stage, *args, **options):
        return self.run_cli("context", "--stage", stage, "--index", *args, **options)

    def test_indexed_graph_matches_full_rebuild_after_edits_renames_and_shadowing(self):
        def update():
            _, hashes = manifest(self.root)
            with patch.dict(os.environ, self.env):
                index = SourceIndex(self.root, hashes, fingerprints=hashes, persist=True)
            data = pm_graph.graph(self.root, index=index)
            index.save()
            self.assertEqual(json.loads(json.dumps(data)), json.loads(json.dumps(pm_graph.graph(self.root))))
            return index.stats

        self.save("child.py", "from service import FavoriteService\nclass Child(FavoriteService): pass\n")
        self.save("user.py", "from child import Child\ndef use(): return Child().add()\n")
        self.assertEqual(update()["reused"], 0)
        self.assertEqual(update()["parsed"], 0)
        source = self.root / "data.py"
        old = source.stat()
        source.write_text(source.read_text().replace("save_favorite", "save_fav0rite"))
        os.utime(source, ns=(old.st_atime_ns, old.st_mtime_ns))
        stats = update()
        self.assertGreaterEqual(stats["affected"], 3)
        self.assertGreaterEqual(stats["reused"], 3)
        source.rename(self.root / "other_data.py")
        self.assertEqual(update()["removed"], 1)
        self.save("data.py", "\ndef save_favorite(): pass\n")
        self.assertGreaterEqual(update()["affected"], 1)
        self.save("data.py", "not valid python:!\n")
        update()
        self.assertEqual(update()["parsed"], 0)
        (self.root / "schema.sql").unlink()
        self.assertEqual(update()["removed"], 1)

    def test_unrelated_module_does_not_change_local_shadowing(self):
        self.root = self.work / "classes"
        self.root.mkdir()
        self.save("catalog.py", "class Catalog:\n    def favorite(self): return 1\n    def select(self):\n"
                   "        def later(): return Catalog().favorite()\n        Catalog = type(self)\n        return later()\n")
        initial = self.page("design", "--query", "favorite")
        self.assertEqual(initial["sites"], [])
        self.save("other.py", "def unrelated(): pass\n")
        fresh = self.page("design", "--query", "favorite", "--no-save")
        incremental = self.page("design", "--query", "favorite")
        self.assertEqual(incremental.pop("index")["reused"], 1)
        self.assertEqual(incremental, fresh)

    def test_bounded_chinese_feature_query_and_signals(self):
        path = self.work / "requirements.json"
        path.write_text(json.dumps({"items": [{"id": "R1", "text": "允许收藏词典。"},
                                              {"id": "R2", "text": "禁止收藏词典"},
                                              {"id": "R3", "text": "允许收藏词典"}]}))
        page = self.page("design", "--task", "增加词典收藏功能", "--limit", "7", "--requirements", path)
        self.assertLessEqual(len(page["items"]), 7)
        self.assertTrue({"tables", "interfaces", "classes", "identity", "reuse", "tests"} <= page["counts"].keys())
        self.assertIn("current_user", [row["name"] for row in page["items"]])
        self.assertIn("POST /favorites", [row["name"] for row in page["items"]])
        self.assertIn("favorites", [row["name"] for row in page["items"]])
        self.assertTrue(any(row.get("upstream", {}).get("tests") for row in page["items"]))
        self.assertEqual({row["kind"] for row in page["requirementSignals"]["items"]},
                         {"possible_duplicate", "possible_conflict"})
        brief = self.page("dev", "--task", "增加词典收藏功能", "--brief", "--limit", "2")
        self.assertEqual(brief["index"]["parsed"], 0)
        self.assertEqual(len(brief["targets"]), 2)
        self.assertNotIn("upstream", json.dumps(brief))
        self.assertNotIn("omit-me-from-index", next(self.home.rglob("context.json")).read_text())

    def test_domain_terms_and_neutral_clause_before_conflict(self):
        self.root = self.work / "vocabulary"
        self.save("words.py", 'class WordEntry: pass\n@app.get("/words/{word}")\ndef word(word): return word\n')
        self.save("guard.py", "def authors(): pass\ndef current_user(): pass\n")
        self.save("schema.sql", "CREATE TABLE words(id INT);")
        checklist = self.work / "intake"
        checklist.write_text(json.dumps([dict(id=str(i), text=t) for i, t in enumerate(
            ["词典收藏", "允许词典收藏", "禁止词典收藏", "允许词典收藏"])]))
        result = self.page("wish", "--task", "给词典添加收藏功能", "--requirements", checklist, "--limit", "10")
        names = [r["name"] for r in result["items"]]
        self.assertTrue({"WordEntry", "current_user", "GET /words/{word}", "words"} <= set(names))
        self.assertNotIn("authors", names)
        self.assertIn({"kind": "possible_conflict", "ids": ["1", "2"]}, result["requirementSignals"]["items"])
        self.assertIn({"kind": "possible_duplicate", "ids": ["1", "3"]}, result["requirementSignals"]["items"])

    def test_cache_is_optional_external_and_not_reviewer_input(self):
        self.assertNotIn("index", self.page("wish", "--task", "收藏", "--no-save"))
        self.assertFalse(self.home.exists())
        first = self.page("wish", "--task", "收藏")
        cache = next(self.home.rglob("context.json"))
        before = cache.read_bytes()
        self.assertNotIn("index", self.page("wish", "--no-save"))
        self.assertEqual(cache.read_bytes(), before)
        cache.write_text('{"version":')
        self.assertEqual(first, self.page("wish", "--task", "收藏"))
        self.save("more.js", "export const favorite = 1;")
        self.assertIn("changed", self.page("dev", "--expect", first["project_context"]["revision"], ok=False))
        self.assertEqual(self.page("dev")["index"]["parsed"], 0)
        self.env["CODEX_HOME"] = str(self.root / ".codex")
        self.assertIn("outside", self.page("design", ok=False))
        self.assertFalse((self.root / ".codex").exists())
        self.env["SDF_ISOLATED_REVIEW"] = "1"
        self.assertIn("isolated", self.page("verify", ok=False))
        self.assertNotIn("index", self.page("verify", "--no-save"))

    def test_regression_plan_changes_and_table_dependencies(self):
        first = self.page("verify", "--change", "schema.sql")["regression"]
        self.assertEqual(first["tests"], ["tests/test_api.py"])
        self.assertEqual(first, regression_plan(self.root, ["schema.sql"]))
        multiple = self.page("verify", "--change", "data.py", "--change", "other.py", "--test-limit", "1")
        self.assertTrue(multiple["regression"]["truncated"])
        self.assertEqual(multiple["regression"]["total"], 2)
        self.assertIn("relative", self.page("verify", "--change", "../oops.py", ok=False))
        self.assertIn("full context", self.page("verify", "--change", "data.py", "--brief", ok=False))
        (self.root / "data.py").unlink()
        deleted = self.page("verify", "--change", "data.py")["regression"]
        self.assertEqual(deleted["tests"], ["tests/test_api.py"])
        self.assertIn("data.py", deleted["gaps"])

    def test_package_initializers_migrations_and_dynamic_tests(self):
        self.save("core/__init__.py", "pass\n")
        self.save("core/store.py", "def write(): pass\n")
        self.save("tests/test_core.py", "from core.store import write\ndef test_core(): write()\n")
        self.assertEqual(self.page("verify", "--change", "core/__init__.py")["regression"]["tests"],
                         ["tests/test_core.py"])
        self.save("migration.sql", "ALTER TABLE favorites DROP COLUMN owner;")
        self.assertEqual(self.page("verify", "--change", "migration.sql")["regression"]["tests"],
                         ["tests/test_api.py"])
        self.save("dyn.py", "import importlib\nmodule = importlib.import_module(target)\n")
        for stage in ("dev", "verify"):
            plan = self.page(stage, "--change", "core/store.py")["regression"]
            self.assertEqual(plan["scope"], "static")
            self.assertEqual(plan["tests"], ["tests/test_core.py"])
            self.assertIn("dyn.py", plan["gaps"])

    def test_shared_inputs_keep_gaps_instead_of_scheduling_the_repository(self):
        for path in ("conftest.py", "pyproject.toml", "requirements-dev.txt", "broken.py"):
            with self.subTest(path=path):
                self.save(path, "def (" if path == "broken.py" else "")
                plan = regression_plan(self.root, [path])
                self.assertIn(path, plan["gaps"])
                self.assertEqual(plan["tests"], [])
                self.assertEqual(regression_plan(self.root, [path, "data.py"])["tests"], ["tests/test_api.py"])

    def test_git_diff_includes_staged_unstaged_untracked_and_deletions(self):
        def git(*cmd):
            subprocess.run(["git", *cmd], cwd=self.root, check=True, capture_output=True)
        git("init", "-q")
        git("add", ".")
        git("-c", "user.name=Test", "-c", "user.email=runner@example.invalid", "commit", "-qm", "start")
        self.save("identity.py", "def current_user(): return 8\n")
        git("add", "identity.py")
        self.save("api.py", "pass\n")
        self.save("new file.py", "pass\n")
        (self.root / "other.py").unlink()
        expected = ["api.py", "identity.py", "new file.py", "other.py"]
        self.assertEqual(git_changes(self.root, "HEAD"), expected)
        page = self.page("verify", "--base", "HEAD")
        self.assertEqual(page["regression"]["changed"], expected)
        self.assertEqual(page["tokenEstimate"]["level"], "high")
        self.assertIn("cannot collect", self.page("verify", "--base", "bogus-commit", ok=False))

    def test_quality_complexity_boundary_and_nested_branches(self):
        # Match the existing scoring rule: base 1, plus each branch in the function tree.
        path = self.save("rules.py", "def select(x):\n" + "    if x: pass\n" * 9)
        baseline = self.work / "quality.json"
        before = self.run_cli("quality", "--baseline", baseline)
        self.assertEqual(before["metrics"]["complexFunctions"], 0)
        path.write_text(path.read_text() + "    def nested():\n        if x: pass\n")
        after = self.run_cli("quality", "--before", baseline, "--limit", "50")
        self.assertEqual(after["delta"]["complexFunctions"], 1)
        sites = [row["evidence"] for row in after["examples"] if row["kind"] == "complexFunctions"]
        self.assertEqual(sites, [dict(file="rules.py", line=1, detail=11)])

    def test_quality_change_uses_same_project_and_surfaces_scope_drift(self):
        baseline = self.work / "before.json"
        first = self.run_cli("quality", "--index", "--baseline", baseline)
        self.assertEqual(first["metrics"]["duplicateLines"], 0)
        code = "def process(x):\n    value = x.strip()\n    count = len(value)\n    return count\n"
        self.save("a.py", "import b\n" + code)
        self.save("b.py", "import a\n" + code.replace("process", "another"))
        self.save("tests/test_clone.py", code)
        report = self.run_cli("quality", "--index", "--before", baseline, "--allow", "a.py", "--allow", "tests")
        self.assertEqual(report["outOfScope"], ["b.py"])
        self.assertEqual(report["delta"]["duplicateLines"], 3)
        self.assertEqual(duplicate_lines(self.root), 3)
        self.assertEqual(report["delta"]["importCycles"], 1)
        self.assertEqual(report["index"]["parsed"], 3)
        self.assertTrue(report["advisory"])
        self.assertIn("outside", self.run_cli("quality", "--baseline", self.root / "x", ok=False))
        self.assertIn("File exists", self.run_cli("quality", "--baseline", baseline, ok=False))
        self.assertIn("no-save", self.run_cli("quality", "--baseline", self.work / "none", "--no-save", ok=False))
        self.save("a.py", "if broken")
        self.assertIn("gap", self.run_cli("quality"))

    def test_inconsistent_quality_baseline_is_rejected_without_a_delta(self):
        baseline = self.work / "before.json"
        self.run_cli("quality", "--baseline", baseline)
        original = json.loads(baseline.read_text())
        for broken in (dict(original, hashes={}), dict(original, revision=None),
                       dict(original, metrics=dict(original["metrics"], duplicateLines="unknown"))):
            baseline.write_text(json.dumps(broken))
            self.assertIn("use a quality baseline", self.run_cli("quality", "--before", baseline, ok=False))

    def test_declared_rules_and_reuse_need_changed_locations_and_actual_calls(self):
        base, evidence = self.work / "before", self.work / "decisions.json"
        self.run_cli("quality", "--index", "--baseline", base)
        self.save("more.py", "from identity import current_user\ndef add(): return current_user()\n")
        row = dict(requirement="R01", file="more.py", line=2)
        call = dict(row, target="function:identity.py:1")
        evidence.write_text(json.dumps(dict(rules=[row], reuse=[call, call])))
        args = ("quality", "--index", "--before", base, "--decisions", evidence)
        self.assertEqual(self.run_cli(*args)["declared"], {"rules": 1, "reuse": 1})
        evidence.write_text(json.dumps(dict(rules=[], reuse=[dict(call, target="function:data.py:1")])))
        self.assertIn("resolved call", self.run_cli(*args, ok=False))

    def test_nested_duplicates_count_each_line_once_and_bad_baseline_has_no_delta(self):
        broken = self.save("broken.py", "if 0")
        base = self.work / "broken"
        self.run_cli("quality", "--baseline", base)
        broken.unlink()
        for i in range(12):
            self.save(f"clone{i}.py", "def outer():\n    def inner(x):\n        a = x + 1\n"
                       "        b = a + 1\n        return b\n    return inner(2)\n")
        report = self.run_cli("quality", "--before", base)
        self.assertIn("gap", report)
        self.assertIsNone(report["delta"]["duplicateLines"])
        self.assertEqual(duplicate_lines(self.root), 55)
        self.assertEqual(report["metrics"]["duplicateLines"], 55)

    def test_cycles_do_not_confuse_shared_dependencies_and_long_chains(self):
        graph = {str(i): [str(i + 1)] for i in range(2500)}
        graph["2500"] = ["1500"]
        groups = list(cycles(graph))
        self.assertEqual(len(groups), 1)
        self.assertEqual(len(groups[0]), 1001)
        self.assertEqual(list(cycles({"a": ["b", "c"], "b": ["c"], "c": []})), [])


if __name__ == "__main__":
    unittest.main()
