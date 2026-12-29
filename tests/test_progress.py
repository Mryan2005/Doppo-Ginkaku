"""Check local-only self tests, dependency invalidation and read-only status."""
from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
import os
import subprocess
import sys
import time
import unittest

from project_cli import SKILLS, run_script, script_path, temp_root


class ProgressTests(unittest.TestCase):
    def setUp(self):
        self.root = temp_root(self)
        self.project = self.root / "project"
        self.project.mkdir()
        self.env = dict(os.environ, CODEX_HOME=str(self.root / "data"))
        self.count = self.root / "runs"
        self.task = self.call("new")["task"]
        self.items = self.call("update", self.task, "0", value=[
            dict(source=name, text=name, status="confirmed") for name in ("read", "write")
        ])["items"]
        self.files = ["a.py", "b.py"]
        for f in self.files:
            (self.project / f).write_text("value = 1\n")
        (self.project / "run.py").write_text("""from pathlib import Path
import subprocess
import sys
with Path(sys.argv[1]).open('a') as log:
    log.write('run\\n')
Path(sys.argv[2]).write_text('<testsuite><testcase name="check"/></testsuite>')
""")

    def call(self, *args, value=None, project=None, tool="design_intake.py", ok=True):
        p = run_script(tool, "--project", project or self.project, *args, env=self.env,
                       input=json.dumps(value).encode())
        if not ok:
            self.assertNotEqual(p.returncode, 0)
            self.assertNotIn(b"Traceback", p.stderr)
            return
        self.assertEqual(p.returncode, 0, p.stderr or p.stdout)
        return json.loads(p.stdout)

    def check(self, i=0, *, rev=1, session="impl", environment="local", cmd="one", optional=True, ok=True):
        return self.call("--standalone", "--task", self.task, "--revision", str(rev), "--session", session,
                         "--environment", environment, "--requirement", self.items[i]["id"], "--selector", "check",
                         "--snapshot", self.files[i], "--snapshot", "run.py", *(["--reuse"] if optional else []),
                         "--", sys.executable, "-B", "run.py", self.count, "{junit}", cmd,
                         tool="dev_self_test.py", ok=ok)

    def test_resume_plan(self):
        self.assertFalse(self.check()["reused"])
        self.assertTrue(self.check()["reused"])
        for changed in [dict(cmd="two"), dict(session="new"), dict(environment="prod"), dict(optional=False)]:
            self.assertFalse(self.check(**changed)["reused"])
        self.assertEqual(len(self.count.read_text().splitlines()), 5)
        self.check(1)
        (self.project / "a.py").write_text("value = 2\n")
        before = {p: p.stat().st_mtime_ns for p in self.root.rglob("*")}
        report = self.call("status", self.task)
        self.assertEqual(before, {p: p.stat().st_mtime_ns for p in self.root.rglob("*")})
        self.assertEqual(report["evidence"]["R001"]["state"], "stale")
        self.assertIn("a.py", report["evidence"]["R001"]["reason"])
        self.assertEqual(report["evidence"]["R002"]["state"], "self_test_passed")
        self.assertFalse(self.check()["reused"])
        other = self.root / "other" / "project"
        other.mkdir(parents=True)
        self.call("status", self.task, project=other, ok=False)
        self.call("update", self.task, "1", value=[dict(self.items[0], text="different")])
        self.check(ok=False)
        self.assertFalse(self.check(rev=2)["reused"])
        self.env["SDF_ISOLATED_REVIEW"] = "1"
        self.check(ok=False)

    def test_candidates_and_isolation(self):
        only = self.call("status")
        self.assertEqual(only["task"], self.task)
        self.assertEqual(only["evidence"]["R001"]["state"], "unknown")
        other = self.call("new")["task"]
        self.assertEqual({row["task"] for row in self.call("status")["candidates"]}, {self.task, other})
        fresh = self.root / "clean"
        fresh.mkdir()
        self.assertEqual(self.call("status", project=fresh)["state"], "unknown")
        self.env["SDF_ISOLATED_REVIEW"] = "1"
        self.call("status", ok=False)
        self.call("status", self.task, ok=False)

    def test_failed_rerun_and_skips_invalidate_success(self):
        runner = self.project / "run.py"
        with runner.open("a") as stream:
            stream.write("""
scenario = Path(sys.argv[1]).with_suffix(".scenario")
if scenario.exists():
    Path(sys.argv[2]).write_text(scenario.read_text())
""")
        scenario = self.count.with_suffix(".scenario")
        for fragment in ('<failure/>', '<skipped/>', '</testcase><testcase name="check">'):
            self.assertFalse(self.check()["reused"])
            self.assertTrue(self.check()["reused"])
            scenario.write_text(f'<testsuite><testcase name="check">{fragment}</testcase></testsuite>')
            self.check(optional=False, ok=False)
            self.check(ok=False)
            scenario.unlink()
        self.assertEqual(len(self.count.read_text().splitlines()), 9)
        self.assertFalse(self.check()["reused"])

    def test_effective_decisions_and_restored_content(self):
        self.check()
        self.check(1)
        file = self.project / "b.py"
        original = file.read_bytes()
        file.write_text("changed")
        file.write_bytes(original)
        report = self.call("status", self.task)
        self.assertEqual(report["evidence"]["R001"]["state"], "self_test_passed")
        self.assertIn("b.py", report["evidence"]["R002"]["reason"])
        self.assertFalse(self.check(1)["reused"])
        self.call("update", self.task, "1", value=[dict(self.items[1], text="updated")])
        self.call("update", self.task, "2", value=[self.items[1]])
        report = self.call("status", self.task)
        self.assertEqual(report["evidence"]["R001"]["state"], "self_test_passed")
        self.assertEqual(report["evidence"]["R002"]["state"], "stale")
        self.assertFalse(self.check(rev=3)["reused"])
        self.call("update", self.task, "3", value=[
            dict(self.items[0], depends_on=["R002"]), dict(self.items[1], status="pending")
        ])
        self.check(rev=4, ok=False)
        self.assertIn("R002", self.call("status", self.task)["todo"]["R001"])

    def test_branch_and_environment_changes(self):
        subprocess.run(["git", "init", "--quiet", "-b", "first"], cwd=self.project, check=True)
        self.assertFalse(self.check()["reused"])
        self.env["CHECK_SETTING"] = "changed"
        self.assertFalse(self.check()["reused"])
        subprocess.run(["git", "symbolic-ref", "HEAD", "refs/heads/second"], cwd=self.project, check=True)
        self.assertIn("branch", self.call("status", self.task)["evidence"]["R001"]["reason"])
        self.assertFalse(self.check()["reused"])

    def test_links_and_escapes(self):
        self.check()
        sub = self.project / "sub"
        sub.symlink_to(self.project)
        for name in ("../runs", "sub/a.py"):
            self.files[0] = name
            self.check(ok=False)
        file = self.project / "a.py"
        file.unlink()
        file.symlink_to(self.project / "b.py")
        self.call("status", self.task, ok=False)
        file.unlink()
        folder = next((self.root / "data").rglob("progress"))
        target = folder.rename(self.root / "outside")
        folder.symlink_to(target, target_is_directory=True)
        self.call("status", self.task, ok=False)
        self.check(1, ok=False)

    def test_context_only_change_and_reversion_expire_self_tests(self):
        self.check()
        context = self.call("context", "--stage", "wish", tool=SKILLS / "project-map/scripts/project_map.py")
        page = self.root / "wish.json"
        page.write_text(json.dumps(context))
        self.call("update", self.task, "1", "--context", page, value=self.items)
        self.assertTrue(self.call("status", self.task, "--brief")["context_changed"])
        self.call("undo", self.task, "2", "--change", "2")
        state = self.call("status", self.task)
        self.assertEqual(state["items"], self.items)
        self.assertIn("context changed", state["evidence"]["R001"]["reason"])

    def test_interleaved_checks_do_not_erase_other_requirements(self):
        runner = self.project / "run.py"
        barrier = self.root / "other-finished"
        with runner.open("a") as stream:
            stream.write(f"""
if sys.argv[3] == "first":
    import time
    deadline = time.monotonic() + 10
    while not Path({str(barrier)!r}).exists() and time.monotonic() < deadline:
        time.sleep(0.02)
""")
        with ThreadPoolExecutor(max_workers=2) as pool:
            first = pool.submit(self.check, cmd="first")
            try:
                deadline = time.monotonic() + 8
                while not self.count.exists() and not first.done() and time.monotonic() < deadline:
                    time.sleep(0.02)
                self.assertTrue(self.count.exists())
                self.assertEqual(self.check(1)["state"], "self_test_passed")
            finally:
                barrier.touch()
            self.assertEqual(first.result()["state"], "self_test_passed")
        self.assertTrue(self.check(cmd="first")["reused"])
        self.assertTrue(self.check(1)["reused"])
        self.assertEqual(len(self.count.read_text().splitlines()), 2)

    def test_record_distinguishes_partial_history_from_full(self):
        report = dict(project_id=hashlib.sha256(os.fsencode(self.project.resolve())).hexdigest(),
                      task=self.task, intake_revision=1, verification="independent", rerun=True,
                      developer="dev", verifier="verify", verdict="pass", diagnostics=[],
                      scope_verified=False, delivery_verified=True,
                      snapshot={"a.py": hashlib.sha256((self.project / "a.py").read_bytes()).hexdigest()},
                      test_files={"run.py": dict(status="passed", test_exit_code=0,
                                                 sha256=hashlib.sha256((self.project / "run.py").read_bytes()).hexdigest())},
                      requirements={item["id"]: dict(item, revision=1, status="passed") for item in self.items})
        with script_path():
            from verify_stability import file_snapshot, repository, verification_basis
            files = file_snapshot(self.project, ["a.py", "run.py"])
            basis = verification_basis(repository(self.project), files, report)
        report["stability"] = dict(status="passed", basis_sha256=basis)
        path = self.root / "report.json"

        def record(value, ok=False):
            path.write_text(json.dumps(value))
            return self.call("record", self.task, "1", "--verification", path, ok=ok)

        for override in (dict(task="other"), dict(project_id="other"), dict(intake_revision=True),
                         dict(verification="replay"), dict(test_files={}), dict(rerun=False), dict(snapshot={"a.py": "bad"})):
            record(dict(report, **override))
        scoped = dict(report, delivery_scope=["R001"], remaining={"R002": "confirmed"},
                      requirements={"R001": report["requirements"]["R001"]},
                      scope_verified=True, delivery_verified=False)
        record(dict(scoped, scope_verified=False, delivery_verified=True))
        record(dict(scoped, remaining={}))
        record(dict(scoped, delivery_scope=["R002"]))
        self.assertEqual(record(scoped, ok=True)["recorded"], ["R001"])
        history = self.call("status", self.task)
        self.assertFalse(history["delivery_verified"] or history["scope_verified"])
        self.assertTrue(history["independent"]["R001"]["partial"])
        self.assertNotIn("R002", history["independent"])
        partial = self.call("kanban", self.task)
        self.assertEqual(partial["groups"][0]["cards"][0]["reason"], "partial")
        self.assertEqual(partial["follow_up"], 2)
        record(report, ok=True)
        history = self.call("status", self.task)
        self.assertFalse(history["independent"]["R001"]["partial"])
        self.assertEqual(self.call("kanban", self.task)["follow_up"], 0)
        self.assertFalse(self.check()["reused"])
        (self.project / "a.py").write_text("changed")
        record(report)
        self.assertEqual(self.call("status", self.task)["independent"]["R001"]["state"], "stale")
        (self.project / "a.py").write_text("value = 1\n")
        record(report)
        self.assertEqual(self.call("status", self.task)["independent"]["R001"]["state"], "stale")
        self.check()
        first = self.call("kanban", self.task)["groups"][0]["cards"][0]
        self.assertEqual(first["lane"], "review")
        self.assertEqual(first["prior"]["state"], "stale")

    def test_small_high_risk_task_one_sample(self):
        usage = self.root / "usage.json"
        usage.write_text(json.dumps([dict(source="usage", complete=True, model="model", workload="feature",
                                          project=str(self.project.resolve()), mode="standard", budget="high",
                                          tokens=42, session="s1", evidence="ref1", subagents=[])]))
        for load in ("less", "more"):
            plan = self.call("--usage", usage, "--model", "model", "--workload", "feature",
                             "--mode", "standard", "--token-load", load, "--risk", "high",
                             "--complexity", "low", "--required-test", "must.py", tool="engineering_team.py")
            self.assertEqual(plan["complexity"], "low")
            self.assertEqual(plan["risk"], "high")
            self.assertEqual(plan["testPlan"]["policy"], "full")
            self.assertEqual(plan["testPlan"]["selected"], ["must.py"])
            self.assertNotIn("measuredRange", plan["tokenPlan"])
