"""An explicitly approved subset must stay narrow from review to independent delivery."""
import json
import subprocess
import sys
import unittest

import test_quick_dev as fixtures
from project_cli import digest


class PartialFlow(unittest.TestCase):
    def setUp(self):
        self.app = a = fixtures.QuickDevelopmentTests()
        a.setUp()
        self.addCleanup(a.doCleanups)
        self.all = a.run_tool("design_intake.py", "update", a.task, "1", value=[
            dict(source="later", text="later", status="pending"),
            dict(source="also confirmed", text="another", status="confirmed")
        ])["items"]
        a.candidate.update(task=a.task, intake_revision=2, delivery_scope=["R001"])
        a.receipts()
        self.approval = a.root / "scope.json"

    def authorize(self, *modes, ok=True):
        a = self.app
        value = a.run_tool("design_intake.py", "approve", a.task, "2", "--packet", a.packet,
                           "--reference", "combined request", *(arg for m in modes for arg in ("--allow", m)), ok=ok)
        if ok:
            self.approval.write_text(json.dumps(value))

    def seal(self, *flags, ok=True):
        a = self.app
        result = a.run_tool(fixtures.HANDOFF, "--task", a.task, "seal", a.design, a.packet, a.syntax, a.logic,
                            "--mode", "quick", "--designer", "designer", "--authorization-reference",
                            "combined request", "--scope-approval", self.approval, *flags, ok=ok)
        if ok:
            a.bundle.write_text(json.dumps(result))
        return result

    def test_approval_is_exact_and_revision_bound(self):
        a = self.app
        a.seal(ok=False)
        self.authorize("implement", "verify")
        self.seal("--save-design", ok=False)
        self.assertFalse((a.project / "docs").exists())
        self.seal()
        self.assertEqual(a.verify()["delivery_scope"], ["R001"])
        a.candidate["evidence"].append({"source": "other", "text": "new"})
        a.receipts()
        self.seal(ok=False)
        a.run_tool("design_intake.py", "update", a.task, "2", value=[dict(self.all[1], text="changed outside")])
        a.verify(ok=False)

    def test_incomplete_dependency_or_unknown_scope_cannot_be_approved(self):
        a = self.app
        for ids in ([], ["R001", "R001"], ["R004"], ["R002"], ["R003"], ["R001", "R003"]):
            with self.subTest(scope=ids):
                a.candidate["delivery_scope"] = ids
                a.receipts()
                self.authorize("implement", "verify", ok=False)
        updated = a.run_tool("design_intake.py", "update", a.task, "2", value=[dict(a.items[0], depends_on=["R002"])])
        a.candidate.update(intake_revision=3, delivery_scope=["R001"], requirements=updated["items"][:1])
        a.receipts()
        a.run_tool("design_intake.py", "approve", a.task, "3", "--packet", a.packet,
                   "--reference", "combined request", "--allow", "implement", "--allow", "verify", ok=False)

    def test_protections_and_action_restrictions(self):
        a = self.app
        self.authorize("save-design")
        self.seal(ok=False)
        a.run_tool("design_intake.py", "update", a.task, "2", value=[
            dict(source="keep input", text="keep", status="confirmed", kind="guard", protects=["R001"])])
        a.candidate.update(intake_revision=3)
        a.receipts()
        a.run_tool("design_intake.py", "approve", a.task, "3", "--packet", a.packet,
                   "--reference", "combined request", "--allow", "implement", "--allow", "verify", ok=False)

    def test_partial_delivery(self):
        a = self.app
        self.authorize("implement", "verify", "save-design")
        self.seal("--save-design")
        self.assertEqual(a.verify()["verdict"], "ready")
        self.assertEqual([p.name for p in (a.project / "docs/requirements" / a.task).iterdir()], ["R001"])
        implementation = """from types import SimpleNamespace
def retry(query, search):
    try:
        return search(query)
    except TimeoutError:
        return SimpleNamespace(query=query)
"""
        a.code.write_text(implementation)
        (a.project / "test_search.py").write_text("""from pathlib import Path
from search import retry
import sys
def offline(text):
    raise TimeoutError
for text in ('a', 'words with spaces'):
    assert retry(text, offline).query == text
assert retry('b', lambda text: text.upper()) == 'B'
Path(sys.argv[1]).write_text('<testsuite><testcase name="keep"/></testsuite>')
""")
        path, junit, change, independent = [a.root / name for name in ("map", "report", "change", "probe")]
        path.write_text(json.dumps({"R001": {"preserves_query": ["keep"]}}))
        flags = ["--handoff", a.bundle, "--handoff-sha256", digest(a.bundle), "--developer", "developer"]
        run = ["verify_dev_coverage.py", *flags, "--map", path, "--snapshot", "search.py",
               "--snapshot", "test_search.py", "--keep-junit", junit]
        cmd = ["--", sys.executable, "-B", "test_search.py", "{junit}"]
        blocked = a.run_tool(*run, "--requirement", "R003", *cmd, incomplete=True)
        self.assertIsNone(blocked["test_exit_code"])
        receipt = a.run_tool(*run, *cmd)
        self.assertEqual(set(receipt["requirements"]), {"R001"})
        patch = "\n".join("+" + line for line in implementation.splitlines())
        packet = dict(mode="quick", requirements=a.items, diff=patch,
                      evidence=[dict(source="search.py", text="retry")], design_sha256=digest(a.packet), acceptance=receipt)
        change.write_text(json.dumps(packet))
        independent.write_text(json.dumps({"R001": {"implementation": ["search.py:6"],
                    "assertions": {"keep": {"file": "test_search.py", "expected": "query survives failure"}}}}))
        audit = ["verify_delivery.py", *flags, "--packet", change, "--mode", "quick", "--map", path, "--junit", junit]
        replay = a.run_tool(*audit)
        self.assertFalse(replay["scope_verified"] or replay["delivery_verified"])
        runner = ["--independent", "independent", "--independent-map", independent,
                  "--", sys.executable, "-B", "{tests}", "{junit}"]
        report = a.run_tool(*audit, *runner)
        self.assertTrue(report["scope_verified"])
        self.assertFalse(report["delivery_verified"])
        self.assertEqual(report["remaining"], {"R002": "pending", "R003": "confirmed"})
        history = a.root / "history"
        history.write_text(json.dumps(report))
        record = a.run_tool("design_intake.py", "record", a.task, "2", "--verification", history)
        self.assertEqual(record["recorded"], ["R001"])
        self.assertFalse(record["delivery_verified"])
        status = a.run_tool("design_intake.py", "status", a.task)
        self.assertEqual(status["independent"]["R001"]["state"], "independent_history")
        self.assertIn("previous scope verified", status["todo"]["R001"])
        (a.project / "other.py").write_text("value = 1")
        a.run_tool("design_intake.py", "record", a.task, "2", "--verification", history, ok=False)
        status = a.run_tool("design_intake.py", "status", a.task)
        self.assertIn("project context", status["independent"]["R001"]["reason"])
        (a.project / "other.py").unlink()
        packet["requirements"] = [dict(a.items[0], kind="guard")]
        change.write_text(json.dumps(packet))
        a.run_tool(*audit, *runner, blocked=True)
        packet["requirements"] = a.items
        subprocess.run(["git", "init", "--quiet", "-b", "other"], cwd=a.project, check=True)
        a.run_tool("design_intake.py", "record", a.task, "2", "--verification", history, ok=False)
        state = a.run_tool("design_intake.py", "status", a.task)["independent"]["R001"]
        self.assertEqual(state["state"], "stale")
        self.assertIn("branch", state["reason"])
        packet["acceptance"]["delivery_scope"] = ["R003"]
        change.write_text(json.dumps(packet))
        a.run_tool(*audit, *runner, blocked=True)
