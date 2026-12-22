"""Cross-stage accuracy and cost controls. All projects and indexes are disposable."""
import json
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch


MAP = Path(__file__).resolve().parents[1] / "plugins/software-development-framework/skills/project-map/scripts"
with patch.object(sys, "path", [str(MAP), *sys.path]):
    from pm_index import SourceIndex
    from pm_regression import git_changes, regression_plan
    from pm_workspace import manifest
    from pm_quality import duplicate_lines, cycles
    import pm_graph


class IncrementalMap(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.home = self.root / "state"
        self.project = self.root / "app"
        self.project.mkdir()
        self.env = {**os.environ, "CODEX_HOME": str(self.home)}
        self.write("data.py", 'def save_favorite(): return "INSERT INTO favorites(id) VALUES (1)"\n')
        self.write("schema.sql", "CREATE TABLE favorites(id INTEGER, owner INTEGER);\n")
        self.write("identity.py", "def current_user(): return 7\n")
        self.write("service.py", "from data import save_favorite\nclass FavoriteService:\n"
                   "    def add(self): return save_favorite()\n")
        self.write("api.py", 'from service import FavoriteService\nfrom identity import current_user\n'
                   '@app.post("/favorites")\ndef bookmark():\n    current_user()\n    return FavoriteService().add()\n')
        self.write("tests/test_api.py", "from api import bookmark\ndef test_favorite(): assert bookmark()\n")
        self.write("other.py", 'secret = "omit-me-from-index"\ndef elsewhere(): return 0\n')
        self.write("tests/test_old.py", "from other import elsewhere\ndef test_old(): assert elsewhere() == 0\n")

    def write(self, name, data):
        path = self.project / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(data)
        return path

    def run_cli(self, *args, ok=True):
        result = subprocess.run([sys.executable, "-B", MAP / "project_map.py", "--project", self.project, *args],
                                env=self.env, capture_output=True, text=True)
        if not ok:
            self.assertNotEqual(result.returncode, 0)
            return result.stderr
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertNotIn("omit-me-from-index", result.stdout)
        return json.loads(result.stdout)

    def page(self, stage, *args, **options):
        return self.run_cli("context", "--stage", stage, "--index", *args, **options)

    def test_indexed_graph_matches_full_rebuild_after_edits_renames_and_shadowing(self):
        def update():
            _, hashes = manifest(self.project)
            with patch.dict(os.environ, self.env):
                index = SourceIndex(self.project, hashes, fingerprints=hashes, persist=True)
            data = pm_graph.graph(self.project, index=index)
            index.save()
            self.assertEqual(json.loads(json.dumps(data)), json.loads(json.dumps(pm_graph.graph(self.project))))
            return index.stats

        self.write("child.py", "from service import FavoriteService\nclass Child(FavoriteService): pass\n")
        self.write("user.py", "from child import Child\ndef use(): return Child().add()\n")
        self.assertEqual(update()["reused"], 0)
        self.assertEqual(update()["parsed"], 0)
        source = self.project / "data.py"
        old = source.stat()
        source.write_text(source.read_text().replace("save_favorite", "save_fav0rite"))
        os.utime(source, ns=(old.st_atime_ns, old.st_mtime_ns))
        stats = update()
        self.assertGreaterEqual(stats["affected"], 3)
        self.assertGreaterEqual(stats["reused"], 3)
        source.rename(self.project / "other_data.py")
        self.assertEqual(update()["removed"], 1)
        self.write("data.py", "\ndef save_favorite(): pass\n")
        self.assertGreaterEqual(update()["affected"], 1)
        self.write("data.py", "not valid python:!\n")
        update()
        self.assertEqual(update()["parsed"], 0)
        (self.project / "schema.sql").unlink()
        self.assertEqual(update()["removed"], 1)

    def test_unrelated_module_does_not_change_local_shadowing(self):
        self.project = self.root / "classes"
        self.project.mkdir()
        self.write("catalog.py", "class Catalog:\n    def favorite(self): return 1\n    def select(self):\n"
                   "        def later(): return Catalog().favorite()\n        Catalog = type(self)\n        return later()\n")
        initial = self.page("design", "--query", "favorite")
        self.assertEqual(initial["sites"], [])
        self.write("other.py", "def unrelated(): pass\n")
        fresh = self.page("design", "--query", "favorite", "--no-save")
        incremental = self.page("design", "--query", "favorite")
        self.assertEqual(incremental.pop("index")["reused"], 1)
        self.assertEqual(incremental, fresh)

    def test_bounded_chinese_feature_query_and_signals(self):
        path = self.root / "requirements.json"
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
        self.project = self.root / "vocabulary"
        self.write("words.py", 'class WordEntry: pass\n@app.get("/words/{word}")\ndef word(word): return word\n')
        self.write("guard.py", "def authors(): pass\ndef current_user(): pass\n")
        self.write("schema.sql", "CREATE TABLE words(id INT);")
        checklist = self.root / "intake"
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
        self.write("more.js", "export const favorite = 1;")
        self.assertIn("changed", self.page("dev", "--expect", first["project_context"]["revision"], ok=False))
        self.assertEqual(self.page("dev")["index"]["parsed"], 0)
        self.env["CODEX_HOME"] = str(self.project / ".codex")
        self.assertIn("outside", self.page("design", ok=False))
        self.assertFalse((self.project / ".codex").exists())
        self.env["SDF_ISOLATED_REVIEW"] = "1"
        self.assertIn("isolated", self.page("verify", ok=False))
        self.assertNotIn("index", self.page("verify", "--no-save"))

    def test_regression_plan_changes_and_table_dependencies(self):
        first = self.page("verify", "--change", "schema.sql")["regression"]
        self.assertEqual(first["tests"], ["tests/test_api.py"])
        self.assertEqual(first, regression_plan(self.project, ["schema.sql"]))
        multiple = self.page("verify", "--change", "data.py", "--change", "other.py", "--test-limit", "1")
        self.assertTrue(multiple["regression"]["truncated"])
        self.assertEqual(multiple["regression"]["total"], 2)
        self.assertIn("relative", self.page("verify", "--change", "../oops.py", ok=False))
        self.assertIn("full context", self.page("verify", "--change", "data.py", "--brief", ok=False))
        (self.project / "data.py").unlink()
        self.assertEqual(self.page("verify", "--change", "data.py")["regression"]["total"], 2)

    def test_package_initializers_migrations_and_dynamic_tests(self):
        self.write("core/__init__.py", "pass\n")
        self.write("core/store.py", "def write(): pass\n")
        self.write("tests/test_core.py", "from core.store import write\ndef test_core(): write()\n")
        self.assertEqual(self.page("verify", "--change", "core/__init__.py")["regression"]["tests"],
                         ["tests/test_core.py"])
        self.write("migration.sql", "ALTER TABLE favorites DROP COLUMN owner;")
        self.assertEqual(self.page("verify", "--change", "migration.sql")["regression"]["tests"],
                         ["tests/test_api.py"])
        self.write("dyn.py", "import importlib\nmodule = importlib.import_module(target)\n")
        plan = self.page("verify", "--change", "core/store.py")["regression"]
        self.assertEqual(plan["scope"], "all-python-tests")
        self.assertIn("dyn.py", plan["gaps"])

    def test_git_diff_includes_staged_unstaged_untracked_and_deletions(self):
        def git(*cmd):
            subprocess.run(["git", *cmd], cwd=self.project, check=True, capture_output=True)
        git("init", "-q")
        git("add", ".")
        git("-c", "user.name=Test", "-c", "user.email=runner@example.invalid", "commit", "-qm", "start")
        self.write("identity.py", "def current_user(): return 8\n")
        git("add", "identity.py")
        self.write("api.py", "pass\n")
        self.write("new file.py", "pass\n")
        (self.project / "other.py").unlink()
        expected = ["api.py", "identity.py", "new file.py", "other.py"]
        self.assertEqual(git_changes(self.project, "HEAD"), expected)
        page = self.page("verify", "--base", "HEAD")
        self.assertEqual(page["regression"]["changed"], expected)
        self.assertEqual(page["tokenEstimate"]["level"], "high")
        self.assertIn("cannot collect", self.page("verify", "--base", "bogus-commit", ok=False))

    def test_quality_complexity_boundary_and_nested_branches(self):
        # Match the existing scoring rule: base 1, plus each branch in the function tree.
        path = self.write("rules.py", "def select(x):\n" + "    if x: pass\n" * 9)
        baseline = self.root / "quality.json"
        before = self.run_cli("quality", "--baseline", baseline)
        self.assertEqual(before["metrics"]["complexFunctions"], 0)
        path.write_text(path.read_text() + "    def nested():\n        if x: pass\n")
        after = self.run_cli("quality", "--before", baseline, "--limit", "50")
        self.assertEqual(after["delta"]["complexFunctions"], 1)
        sites = [row["evidence"] for row in after["examples"] if row["kind"] == "complexFunctions"]
        self.assertEqual(sites, [dict(file="rules.py", line=1, detail=11)])

    def test_quality_change_uses_same_project_and_surfaces_scope_drift(self):
        baseline = self.root / "before.json"
        first = self.run_cli("quality", "--index", "--baseline", baseline)
        self.assertEqual(first["metrics"]["duplicateLines"], 0)
        code = "def process(x):\n    value = x.strip()\n    count = len(value)\n    return count\n"
        self.write("a.py", "import b\n" + code)
        self.write("b.py", "import a\n" + code.replace("process", "another"))
        self.write("tests/test_clone.py", code)
        report = self.run_cli("quality", "--index", "--before", baseline, "--allow", "a.py", "--allow", "tests")
        self.assertEqual(report["outOfScope"], ["b.py"])
        self.assertEqual(report["delta"]["duplicateLines"], 3)
        self.assertEqual(duplicate_lines(self.project), 3)
        self.assertEqual(report["delta"]["importCycles"], 1)
        self.assertEqual(report["index"]["parsed"], 3)
        self.assertTrue(report["advisory"])
        self.assertIn("outside", self.run_cli("quality", "--baseline", self.project / "x", ok=False))
        self.assertIn("File exists", self.run_cli("quality", "--baseline", baseline, ok=False))
        self.assertIn("no-save", self.run_cli("quality", "--baseline", self.root / "none", "--no-save", ok=False))
        self.write("a.py", "if broken")
        self.assertIn("gap", self.run_cli("quality"))

    def test_inconsistent_quality_baseline_is_rejected_without_a_delta(self):
        baseline = self.root / "before.json"
        self.run_cli("quality", "--baseline", baseline)
        original = json.loads(baseline.read_text())
        for broken in (dict(original, hashes={}), dict(original, revision=None),
                       dict(original, metrics=dict(original["metrics"], duplicateLines="unknown"))):
            baseline.write_text(json.dumps(broken))
            self.assertIn("use a quality baseline", self.run_cli("quality", "--before", baseline, ok=False))

    def test_declared_rules_and_reuse_need_changed_locations_and_actual_calls(self):
        base, evidence = self.root / "before", self.root / "decisions.json"
        self.run_cli("quality", "--index", "--baseline", base)
        self.write("more.py", "from identity import current_user\ndef add(): return current_user()\n")
        row = dict(requirement="R01", file="more.py", line=2)
        call = dict(row, target="function:identity.py:1")
        evidence.write_text(json.dumps(dict(rules=[row], reuse=[call, call])))
        args = ("quality", "--index", "--before", base, "--decisions", evidence)
        self.assertEqual(self.run_cli(*args)["declared"], {"rules": 1, "reuse": 1})
        evidence.write_text(json.dumps(dict(rules=[], reuse=[dict(call, target="function:data.py:1")])))
        self.assertIn("resolved call", self.run_cli(*args, ok=False))

    def test_nested_duplicates_count_each_line_once_and_bad_baseline_has_no_delta(self):
        broken = self.write("broken.py", "if 0")
        base = self.root / "broken"
        self.run_cli("quality", "--baseline", base)
        broken.unlink()
        for i in range(12):
            self.write(f"clone{i}.py", "def outer():\n    def inner(x):\n        a = x + 1\n"
                       "        b = a + 1\n        return b\n    return inner(2)\n")
        report = self.run_cli("quality", "--before", base)
        self.assertIn("gap", report)
        self.assertIsNone(report["delta"]["duplicateLines"])
        self.assertEqual(duplicate_lines(self.project), 55)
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
