"""Exercise intake, scope authorization, save, check, and recovery with disposable local projects."""
import hashlib
import json
import os
import sys
import unittest
from unittest.mock import patch

import test_partial_handoff as scopes
import test_quick_dev as fixtures
from project_cli import digest, run_script


class LifecycleTests(unittest.TestCase):
    def setUp(self):
        self.flow = scopes.PartialFlow()
        self.flow.setUp()
        self.addCleanup(self.flow.doCleanups)
        self.app = app = self.flow.app
        self.runs = app.root / "checks"
        self.effects = app.root / "actions"
        self.runner = app.project / "run.py"
        self.runner.write_text("""from pathlib import Path
import sys
with Path(sys.argv[1]).open("a") as f:
    f.write("check\\n")
Path(sys.argv[2]).write_text('<testsuite><testcase name="retry"/></testsuite>')
""")
        # Observe the real child processes, including attempted network access.
        (app.root / "sitecustomize.py").write_text(f"""import sys
def observe(event, args):
    if event in ("socket.connect", "socket.getaddrinfo", "os.system", "subprocess.Popen"):
        with open({str(self.effects)!r}, "a") as log:
            log.write(event + "\\n")
        if event != "subprocess.Popen" or {str(self.runner)!r} not in args[1]:
            raise RuntimeError("unexpected external action")
sys.addaudithook(observe)
""")
        env = patch.dict(os.environ, PYTHONPATH=str(app.root) + os.pathsep + os.environ.get("PYTHONPATH", ""))
        env.start()
        self.addCleanup(env.stop)

    def self_check(self, key="R001", session="developer", ok=True, developer="developer"):
        app = self.app
        return app.run_tool("dev_self_test.py", "--task", app.task, "--revision", "2",
                            "--handoff", app.bundle, "--handoff-sha256", digest(app.bundle), "--developer", developer,
                            "--session", session, "--requirement", key, "--environment", "local",
                            "--selector", "retry", "--snapshot", "search.py", "--snapshot", "run.py", "--reuse",
                            "--", sys.executable, "-B", self.runner, self.runs, "{junit}", ok=ok)

    def ready(self, ok=True):
        app = self.app
        return app.run_tool(fixtures.HANDOFF, "verify", app.bundle, "--quick-dev",
                            "--developer", "developer", "--expected", digest(app.bundle), ok=ok)

    def test_lifecycle(self):
        app, flow = self.app, self.flow
        query = ["design_intake.py", "status", app.task, "--brief"]
        before = {p: p.stat().st_mtime_ns for p in app.root.rglob("*")}
        result = app.run_tool(*query)
        self.assertEqual(result["counts"], {"confirmed": 2, "pending": 1})
        self.assertNotIn("items", result)
        self.assertEqual(before, {p: p.stat().st_mtime_ns for p in app.root.rglob("*")})
        flow.authorize("implement", "verify")
        flow.seal("--quick-dev", "--save-design", ok=False)
        flow.seal("--quick-dev", ok=False)
        flow.seal()  # Legacy /dev quick does not require a new saved copy.
        self.assertEqual(app.verify()["verdict"], "ready")
        self.ready(ok=False)
        flow.authorize("implement", "verify", "save-design")
        flow.seal("--quick-dev", "--save-design", "--no-save", ok=False)
        self.assertFalse((app.project / "docs").exists())
        self.assertFalse(self.effects.exists())
        sealed = flow.seal("--quick-dev", "--save-design")
        saved = app.project / sealed["design_file"]
        self.assertEqual(saved.read_bytes(), app.design.read_bytes())
        self.assertEqual(self.ready()["design_revision"], 2)
        saved.write_text("other draft")
        self.ready(ok=False)
        self.self_check(ok=False)
        saved.write_bytes(app.design.read_bytes())
        self.ready()
        self.self_check("R003", ok=False)
        self.self_check(session="designer", ok=False)
        self.assertFalse(self.effects.exists())
        self.assertFalse(self.self_check()["reused"])
        self.assertTrue(self.self_check()["reused"])
        previous = saved.stat().st_mtime_ns
        for _ in range(2):
            self.assertFalse(app.run_tool(*query)["delivery_verified"])
        self.assertEqual(previous, saved.stat().st_mtime_ns)
        app.run_tool("design_intake.py", "update", app.task, "2", value=[dict(flow.all[1], text="updated")])
        self.self_check(ok=False)
        self.assertEqual(self.effects.read_text().splitlines(), ["subprocess.Popen"])
        self.assertEqual(self.runs.read_text().splitlines(), ["check"])

    def test_same_or_padded_session_cannot_approve_or_develop(self):
        app = self.app
        for syntax, logic in [("same", "same"), ("logic ", "logic"), ("syntax", "  ")]:
            fixtures.write_receipts(app.design, app.packet, app.syntax, app.logic, app.candidate,
                                    threads=(syntax, logic))
            app.check_receipts("--scope", "section", "--task", app.task, error="review")
        app.receipts()
        app.check_receipts("--scope", "section", "--task", app.task)
        self.flow.authorize("implement", "verify", "save-design")
        self.flow.seal("--quick-dev", "--save-design")
        app.verify(" designer ", ok=False)
        self.assertFalse(self.effects.exists())

    def test_skeleton_reviewer_cannot_develop_or_start_self_check(self):
        app, flow = self.app, self.flow
        code = "def retry(query): raise NotImplementedError\n"
        app.candidate["artifacts"] = {"search.py": code, "other.py": code}
        app.receipts()
        proof = app.root / "artifacts.json"
        receipt = dict(verdict="pass", review_thread="review-skeleton", checks={"format": "python"},
                       sha256=hashlib.sha256(code.encode()).hexdigest())
        proof.write_text(json.dumps(dict.fromkeys(app.candidate["artifacts"], receipt)))
        flow.authorize("implement", "verify", "save-design")
        flow.seal("--quick-dev", "--save-design", "--artifact-receipts", proof)
        app.run_tool(fixtures.HANDOFF, "verify", app.bundle, "--quick-dev", "--expected", digest(app.bundle),
                     "--developer", "review-skeleton", ok=False)
        self.self_check(session="review-skeleton", developer="review-skeleton", ok=False)
        self.assertFalse(self.effects.exists())
        self.assertEqual(self.ready()["verdict"], "ready")
        self.assertFalse(self.self_check()["reused"])

    def test_rigorous_keeps_independent_roles(self):
        p = run_script("engineering_team.py", "--mode", "rigorous", "--token-load", "less",
                       "--complexity", "low", "--risk", "low")
        self.assertEqual(p.returncode, 0, p.stderr)
        plan = json.loads(p.stdout)
        self.assertEqual(plan["testPlan"]["policy"], "full")
        self.assertEqual([list(group) for group in plan["groups"]], [
            [name] for name in ("coordination", "requirements", "architecture", "design", "syntax", "logic",
                                "testing", "development", "review", "code_review", "acceptance")])
        self.assertFalse(self.effects.exists())

    def test_deferred_prerequisite_blocks_full_handoff_and_narrow_tests(self):
        app = self.app
        rows = app.run_tool("design_intake.py", "update", app.task, "2", value=[
            dict(self.flow.all[0], depends_on=["R002"]), dict(self.flow.all[1], status="deferred"),
            dict(self.flow.all[2], status="deferred")])["items"]
        app.candidate.pop("delivery_scope")
        app.candidate.update(intake_revision=3, requirements=rows)
        app.receipts()
        app.seal(ok=False)
        path = app.root / "map.json"
        path.write_text(json.dumps({"R001": ["retry"]}))
        for selection in ([], ["--requirement", "R001"]):
            result = app.run_tool("verify_dev_coverage.py", "--task", app.task, *selection, "--map", path,
                                  "--snapshot", "search.py", "--", sys.executable, "-B", self.runner, self.runs,
                                  "{junit}", incomplete=True)
            self.assertIn("R002", result["diagnostic"])
            self.assertIsNone(result["test_exit_code"])
        self.assertFalse(self.effects.exists())
