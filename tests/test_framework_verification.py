"""Verify complete requests from original evidence; a narrow green test is insufficient."""
import json
import os
import sys
import unittest
from unittest.mock import patch

if __package__:
    from .project_cli import safeguards, SCRIPTS, SKILLS, run_script, temp_root
else:
    from project_cli import safeguards, SCRIPTS, SKILLS, run_script, temp_root

MAP = SKILLS / "project-map/scripts/project_map.py"

RUN = """from pathlib import Path
from orders import count
import sys
from xml.etree import ElementTree as XML
report = XML.Element("testsuite")
for name, n, expected in (("small", 2, 2), ("large", 7, 4)):
    case = XML.SubElement(report, "testcase", name=name)
    if count(n) != expected:
        XML.SubElement(case, "failure")
XML.ElementTree(report).write(sys.argv[1])
sys.exit(int(report.find(".//failure") is not None))
"""


class Verification(unittest.TestCase):
    def setUp(self):
        self.root = temp_root(self)
        self.project = self.root / "app"
        self.project.mkdir()
        self.source = self.project / "orders.py"
        self.source.write_text("def count(n): return min(4, n)")
        (self.project / "check.py").write_text(RUN)
        self.env = {**os.environ, "CODEX_HOME": str(self.root / "home")}
        self.items = [dict(id=k, source=msg, text=msg, status="confirmed")
                      for k, msg in (("R001", "keep small orders"), ("R002", "cap at four"))]
        self.packet = self.root / "packet"
        self.checklist = self.root / "checklist"
        self.checklist.write_text(json.dumps(self.items))
        self.mapping = self.root / "map"
        self.junit = self.root / "report.xml"
        self.flags = ["--requirements", str(self.checklist)]
        self.data = {"mode": "quick", "requirements": self.items, "diff": "+def count(n): return min(4, n)",
                     "evidence": [{"source": "check.py", "text": "count(2) == 2, count(7) == 4"}]}

    def call(self, tool, *args, code=0, changes=None):
        run = run_script(tool, "--project", self.project, *args, env=self.env, input=json.dumps(changes).encode())
        self.assertEqual(run.returncode, code, (run.stderr, run.stdout))
        return json.loads(run.stdout)

    def collect(self, *flags, partial=False, code=0):
        mapping = {"R001": ["small"]}
        if not partial:
            mapping["R002"] = ["large"]
        self.mapping.write_text(json.dumps(mapping))
        scope = [] if "--task" in flags and not partial else [arg for k in mapping for arg in ("--requirement", k)]
        self.data["acceptance"] = self.call("verify_dev_coverage.py", "--map", self.mapping,
                                           "--snapshot", "orders.py", "--snapshot", "check.py", "--keep-junit",
                                           self.junit, *flags, *scope, "--", sys.executable, "-B", "check.py",
                                           "{junit}", code=code)
        self.flags.extend(["--map", self.mapping, "--junit", self.junit])

    def audit(self, code, *args):
        self.packet.write_text(json.dumps(self.data))
        return self.call("verify_delivery.py", "--packet", self.packet, "--mode", self.data["mode"],
                         *self.flags, *args, code=code)

    def test_fresh_report_roundtrip_and_tampering(self):
        self.collect()
        self.assertEqual(self.audit(0)["counts"], {"passed": 2})
        self.data["acceptance"]["requirements"]["R002"]["tests"] = {"small": "passed"}
        self.assertIn("reproduce", self.audit(2)["diagnostics"][0])
        self.data["acceptance"]["requirements"]["R002"]["tests"] = {"large": "passed"}
        self.junit.write_text("<testsuite/>")
        self.assertIn("JUnit", self.audit(2)["diagnostics"][0])

    def test_incomplete_request_cannot_be_verified_by_one_successful_test(self):
        self.collect(partial=True)
        self.assertEqual(self.data["acceptance"]["status"], "passed")
        self.data["requirements"] = self.items[:1]
        result = self.audit(2)
        self.assertEqual(result["requirements"]["R002"]["status"], "unverified")
        self.assertEqual(result["confirmed"], 2)
        self.assertEqual(result["verdict"], "blocked")

    def test_changed_user_wording_and_pending_items(self):
        self.collect()
        self.checklist.write_text(json.dumps(self.items + [dict(self.items[0], id="R003", status="pending")]))
        self.assertEqual(self.audit(2)["counts"]["pending"], 1)
        self.checklist.write_text(json.dumps(self.items + [dict(self.items[0], id="R003", status="excluded")]))
        self.assertEqual(self.audit(0)["counts"]["excluded"], 1)
        self.data["requirements"][1]["source"] = "cap at five"
        self.assertIn("complete request", self.audit(2)["diagnostics"][0])

    def test_actual_failure_cannot_be_claimed_as_verified(self):
        self.source.write_text("def count(n): return n")
        self.collect(code=1)
        self.assertEqual(self.audit(1)["counts"], {"passed": 1, "failed": 1})
        self.data["acceptance"].update(status="passed", test_exit_code=0)
        self.data["acceptance"]["requirements"]["R002"] = {"status": "passed", "tests": {"large": "passed"}}
        self.assertEqual(self.audit(2)["verdict"], "blocked")

    def test_manual_proof_needs_observations_and_fresh_source(self):
        import hashlib
        rows = {item["id"]: {"status": "passed", "evidence": "orders.py:1"} for item in self.items}
        self.data["acceptance"] = dict(status="passed", requirements=rows,
                                       snapshot={"orders.py": hashlib.sha256(self.source.read_bytes()).hexdigest()})
        self.assertIn("expected", self.audit(2)["diagnostics"][0])
        for key, n, expected in (("R001", 2, 2), ("R002", 7, 4)):
            rows[key].update(action=f"count({n})", expected=str(expected), actual=str(expected))
        self.assertEqual(self.audit(0)["verdict"], "pass")
        self.source.write_text("def count(n): return n")
        self.assertIn("stale", self.audit(2)["diagnostics"][0])

    def test_intake_revision_and_post_edit_map_are_bound_to_acceptance(self):
        task = self.call("design_intake.py", "new")["task"]
        changes = [{k: v for k, v in item.items() if k != "id"} for item in self.items]
        self.call("design_intake.py", "update", task, "0", changes=changes)
        context = self.call(MAP, "context", "--stage", "verify")
        page = self.root / "context"
        page.write_text(json.dumps(context))
        self.flags = ["--task", task]
        self.collect("--task", task, "--context", page)
        self.assertEqual(self.audit(0)["verdict"], "pass")
        new_entry = self.project / "new.ts"
        new_entry.write_text("import {order} from 'other'")
        self.assertIn("context changed", self.audit(2)["diagnostics"][0])
        new_entry.unlink()
        self.call("design_intake.py", "update", task, "1", changes=[changes[0]])
        self.assertIn("latest full intake", self.audit(2)["diagnostics"][0])

    def test_standard_receipt_must_match_session_and_exact_packet(self):
        import io
        from contextlib import redirect_stdout
        with patch.object(sys, "path", [str(SCRIPTS), *sys.path]):
            import review_dev_change
        self.data["mode"] = "standard"
        self.collect()
        self.assertIn("independent", self.audit(2)["diagnostics"][0])
        receipt = self.root / "review"
        output = io.StringIO()
        review = {"verdict": "pass", "diagnostics": [], "safeguards": safeguards(), "review_thread": "acceptor"}
        args = ["--developer", "author"]
        argv = ["review", "--mode", "standard", "--project", str(self.project), *args, str(self.packet)]
        with patch.object(sys, "argv", argv), patch.object(review_dev_change, "run_reviewer", return_value=review), redirect_stdout(output):
            self.assertEqual(review_dev_change.main(), 0)
        receipt.write_text(output.getvalue())
        args.extend(["--review", receipt])
        self.assertEqual(self.audit(0, *args)["reviews"], {"requirements": "acceptor"})
        self.assertEqual(self.audit(2, "--review", receipt, "--developer", "acceptor")["verdict"], "blocked")
        downgraded = json.loads(output.getvalue())
        del downgraded["reviews"]["requirements"]["safeguards"]
        receipt.write_text(json.dumps(downgraded))
        self.assertIn("privacy or security", self.audit(2, *args)["diagnostics"][0])
        receipt.write_text(output.getvalue())
        self.data["diff"] += " # changed"
        self.assertIn("exact packet", self.audit(2, *args)["diagnostics"][0])
