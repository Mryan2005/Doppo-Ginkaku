"""Behavior of the single-review and independent holdout delivery paths."""
from contextlib import redirect_stdout
import io
import json
import subprocess
import sys
import unittest
from unittest.mock import patch

if __package__:
    from .project_cli import safeguards, SCRIPTS, temp_root
else:
    from project_cli import safeguards, SCRIPTS, temp_root

sys.path.insert(0, str(SCRIPTS))

import review_dev_change as review
from review_io import digest

# Run an actual private assertion with no third-party test runner dependency.
RUNNER = """import pathlib,runpy,sys
sys.path.insert(0, '.')
name = 'unpublished_boundary'
test = runpy.run_path(sys.argv[1])[name]
try:
    test()
    state = ''
except AssertionError:
    state = '<failure/>'
print('private test output', file=sys.stderr)
pathlib.Path(sys.argv[2]).write_text(f'<testsuite><testcase name="{name}">{state}</testcase></testsuite>')
sys.exit(int(bool(state)))
"""


def store_json(path, value):
    raw = json.dumps(value).encode()
    path.write_bytes(raw)
    return digest(raw)


class DevelopmentModes(unittest.TestCase):
    def setUp(self):
        root = temp_root(self)
        self.project = root / "project"
        self.project.mkdir()
        self.source = self.project / "orders.py"
        self.source.write_text("def count(n): return min(n, 4)\n")
        self.review_file = root / "packet.json"
        self.packet = {
            "requirements": [{"id": "R1", "source": "最多四个", "text": "最多四个"}],
            "diff": "+def count(n): return min(n, 4)",
            "evidence": [{"source": "test_public", "text": "count(2) == 2"}],
            "acceptance": {"status": "passed", "snapshot": {"orders.py": digest(self.source.read_bytes())},
                           "requirements": {"R1": {"status": "passed", "tests": {"public": "passed"},
                                                   "cases": {"basic": {"public": "passed"}}}}}
        }
        self.reviews = []

    def run_mode(self, *options, reviewer=None):
        store_json(self.review_file, self.packet)
        self.reviews.clear()

        def passed(packet, *, profile):
            self.reviews.append((profile.stem, packet))
            return {"verdict": "pass", "diagnostics": [], "safeguards": safeguards(), "review_thread": reviewer or profile.stem}

        argv = ["review_dev_change.py", "--project", str(self.project), *options]
        output = io.StringIO()
        with patch.object(sys, "argv", argv), patch.object(review, "run_reviewer", side_effect=passed), redirect_stdout(output):
            code = review.main()
        receipt = json.loads(output.getvalue())
        self.assertEqual(code, {"pass": 0, "fail": 1, "blocked": 2}[receipt["verdict"]])
        return receipt

    def test_standard_runs_one_independent_acceptance_review(self):
        args = ["--mode", "Standard", "--developer", "developer", str(self.review_file)]
        result = self.run_mode(*args)
        self.assertEqual(result["verdict"], "pass", result)
        self.assertEqual(list(result["reviews"]), ["requirements"])
        self.assertEqual(len(self.reviews), 1)
        self.assertNotIn("hidden", result)
        self.assertEqual(self.run_mode(*args, reviewer="developer")["verdict"], "blocked")
        self.packet["mode"] = "rigorous"
        self.assertEqual(self.run_mode(*args)["verdict"], "blocked")
        self.assertFalse(self.reviews)

    def holdout(self, source=None):
        folder = self.project.parent / "blind"
        folder.mkdir()
        self.hidden = folder / "test_boundary.py"
        self.hidden.write_text(source or "from orders import count\ndef unpublished_boundary(): assert count(7) == 4\n")
        approved = {"requirements": [dict(self.packet["requirements"][0], status="confirmed")],
                    "design": "Bounded count", "coverage": {"R1": {"tests": ["basic"]}}}
        raw = json.dumps(approved)
        approved_hash = digest(raw.encode())
        handoff = self.project.parent / "handoff.json"
        handoff_hash = store_json(handoff, {
            "designer": "designer", "mode": "rigorous", "design_reviews": {"syntax": "reader", "logic": "logic"},
            "authorization_reference": "user", "reviewed_packet": raw, "packet_sha256": approved_hash,
            "design_sha256": digest(approved["design"].encode())
        })
        self.packet["design_sha256"] = approved_hash
        self.packet["acceptance"].update(design_sha256=approved_hash, handoff_sha256=handoff_hash)
        self.manifest = folder / "suite.json"
        self.plan = {"author": "tester", "handoff_sha256": handoff_hash,
                     "files": {self.hidden.name: digest(self.hidden.read_bytes())},
                     "mapping": {"R1": ["unpublished_boundary"]}}
        self.rigorous = ["--mode", "rigorous", "--developer", "developer",
                         "--handoff", str(handoff), "--handoff-sha256", handoff_hash]

    def run_holdout(self, *, reviewer=None, expected=None, runner=RUNNER):
        pinned = store_json(self.manifest, self.plan)
        return self.run_mode(*self.rigorous, "--hidden-suite", str(self.manifest), "--hidden-sha256", expected or pinned,
                             str(self.review_file), "--hidden-command", sys.executable, "-B", "-c", runner,
                             "{hidden}", "{junit}", reviewer=reviewer)

    def test_rigorous_runs_blind_tests_then_two_reviews(self):
        self.holdout()
        self.packet["design"] = "Replace the whole UI"
        result = self.run_holdout()
        self.assertEqual(result["verdict"], "pass", result)
        self.assertEqual(result["hidden"]["passed"], 1)
        self.assertEqual(set(result["reviews"]), {"requirements", "code"})
        self.assertEqual(len(self.reviews), 2)
        self.assertTrue(all(data["hidden"] == result["hidden"] for _, data in self.reviews))
        for _, data in self.reviews:
            self.assertEqual(data["design"], "Bounded count")
            self.assertEqual(data["coverage"], {"R1": {"tests": ["basic"]}})
        self.assertNotIn("unpublished_boundary", json.dumps([result, self.reviews]))
        for role in ("tester", "designer", "reader", "developer"):
            self.assertEqual(self.run_holdout(reviewer=role)["verdict"], "blocked")

    def test_original_standalone_design_cannot_be_substituted_or_dropped(self):
        packet = self.project.parent / "approved.json"
        approved = {"design": "Only four items in Orders", "coverage": {"R1": {"tests": ["basic"]}}}
        self.packet["acceptance"]["design_sha256"] = store_json(packet, approved)
        self.packet["design"] = "Also redesign Settings"
        args = ["--mode", "standard", "--developer", "dev"]
        self.assertEqual(self.run_mode(*args, str(self.review_file))["verdict"], "blocked")
        args.extend(["--design", str(packet), str(self.review_file)])
        self.assertEqual(self.run_mode(*args)["verdict"], "pass")
        self.assertEqual(self.reviews[0][1]["design"], approved["design"])
        store_json(packet, dict(approved, design=self.packet["design"]))
        self.assertEqual(self.run_mode(*args)["verdict"], "blocked")

    def test_gui_scope_replays_the_real_edit_and_protects_other_modules(self):
        root = self.project.parent
        scope, doc, neighbor = root / "before", root / "approved.md", self.project / "settings.css"
        doc.write_text("## R1\n订单页最多显示四个，保留当前配色。\n")
        neighbor.write_text("button { margin: 0; }")
        self.source.write_text("color = 'blue'\ndef count(n): return n\n")
        check = self.project / "test_orders.py"
        check.write_text("from orders import color, count\nimport pathlib,sys\nassert count(7) == 4 and color == 'blue'\n"
                         "pathlib.Path(sys.argv[1]).write_text('<testsuite><testcase name=\"public\"/></testsuite>')")
        pin = json.loads(subprocess.check_output([
            sys.executable, "-B", SCRIPTS / "dev_scope.py", "--project", self.project, "start", "--save", scope,
            "--design", doc, "--basis", "R1", "--allow", "orders.py"]))["sha256"]
        flags = ["--edit-scope", str(scope), pin]
        self.source.write_text("color = 'blue'\ndef count(n): return min(n, 4)\n")
        mapping, junit = root / "cases", root / "junit"
        store_json(mapping, {"R1": ["public"]})
        run = [sys.executable, "-B", SCRIPTS / "verify_dev_coverage.py", "--project", self.project,
               "--map", mapping, "--requirement", "R1", "--snapshot", check.name, *flags]
        command = ["--", sys.executable, "-B", check.name, "{junit}"]
        missing = subprocess.run([*run, *command], capture_output=True)
        self.assertIn(b"snapshot omits edits: orders.py", missing.stdout)
        evidence = subprocess.check_output([*run, "--snapshot", self.source.name, "--keep-junit", junit, *command])
        self.packet.update(mode="standard", acceptance=json.loads(evidence), diff="only the count", design="change colors")
        args = ["--mode", "standard", "--developer", "dev"]
        self.assertEqual(self.run_mode(*args, str(self.review_file))["verdict"], "blocked")
        receipt = self.run_mode(*args, *flags, str(self.review_file))
        self.assertEqual(receipt["verdict"], "pass", receipt)
        actual = self.reviews[0][1]
        self.assertEqual(actual["design"], doc.read_text())
        self.assertIn("-def count(n): return n", actual["diff"])
        self.assertIn("+def count(n): return min(n, 4)", actual["diff"])
        self.assertEqual(actual["acceptance"]["edit_scope"]["changed"], ["orders.py"])
        original, verdict = root / "checklist", root / "review"
        store_json(original, [dict(self.packet["requirements"][0], status="confirmed")])
        store_json(verdict, receipt)
        audit = [sys.executable, "-B", SCRIPTS / "verify_delivery.py", "--project", self.project, *args,
                 "--map", mapping, "--junit", junit, "--packet", self.review_file, "--review", verdict,
                 "--requirements", original, *flags]
        probe = root / "independent.json"
        store_json(probe, {"R1": {"implementation": ["orders.py:2"], "assertions": {
            "public": {"file": check.name, "expected": "four items, color unchanged"}}}})
        run = subprocess.run([*audit, "--independent", "verifier", "--independent-map", probe,
                              "--", sys.executable, "-B", "{tests}", "{junit}"], capture_output=True)
        report = json.loads(run.stdout)
        self.assertEqual(report["verdict"], "pass", report)
        self.assertEqual(report["regression_basis"], "edit_scope")
        neighbor.write_text("button { margin: 12px; }")
        self.assertIn(b"outside edit scope: settings.css", subprocess.run(audit, capture_output=True).stdout)
        self.assertEqual(self.run_mode(*args, *flags, str(self.review_file))["verdict"], "blocked")
        self.assertFalse(self.reviews)

    def test_verify_full_delivery_requires_bound_hidden_results_and_distinct_roles(self):
        self.holdout()
        root = self.project.parent
        mapping, report = root / "map.json", root / "public.xml"
        store_json(mapping, {"R1": {"basic": ["public"]}})
        check = ("from orders import count; import pathlib,sys; assert count(2)==2; "
                 "pathlib.Path(sys.argv[1]).write_text('<testsuite><testcase name=\"public\"/></testsuite>')")
        evidence = subprocess.check_output([
            sys.executable, "-B", SCRIPTS / "verify_dev_coverage.py", "--project", self.project,
            "--map", mapping, "--keep-junit", report, "--requirement", "R1", "--snapshot", "orders.py",
            *self.rigorous[2:], "--", sys.executable, "-B", "-c", check, "{junit}"])
        self.packet.update(mode="rigorous", acceptance=json.loads(evidence))
        receipt = self.run_holdout()
        verdict = root / "verdict.json"

        def audit(result):
            store_json(verdict, result)
            run = subprocess.run([sys.executable, "-B", SCRIPTS / "verify_delivery.py", "--project", self.project,
                                  "--map", mapping, "--junit", report, "--packet", self.review_file,
                                  "--review", verdict, *self.rigorous], capture_output=True)
            return json.loads(run.stdout)

        result = audit(receipt)
        self.assertEqual(result["verdict"], "pass", result)
        self.assertEqual(audit(dict(receipt, hidden={}))["verdict"], "blocked")
        receipt["reviews"]["requirements"]["review_thread"] = "tester"
        self.assertEqual(audit(receipt)["verdict"], "blocked")

    def test_sealed_rigorous_handoff_cannot_silently_downgrade(self):
        self.holdout()
        for mode in ([], ["--mode", "standard"]):
            with self.subTest(mode=mode):
                result = self.run_mode(*mode, *self.rigorous[2:], str(self.review_file))
                self.assertEqual(result["verdict"], "blocked")
                self.assertIn("sealed handoff mode", result["diagnostics"][0])
                self.assertFalse(self.reviews)

    def test_hidden_boundary_catches_a_bug_public_tests_missed(self):
        self.holdout()
        self.source.write_text("def count(n): return n\n")
        self.packet["acceptance"]["snapshot"]["orders.py"] = digest(self.source.read_bytes())
        result = self.run_holdout()
        self.assertEqual(result["verdict"], "fail")
        self.assertEqual(result["hidden"]["passed"], 0)
        self.assertNotIn("unpublished_boundary", json.dumps(result))
        self.assertFalse(self.reviews)

    def test_holdout_cannot_be_omitted_reused_or_modified(self):
        self.holdout()
        self.assertEqual(self.run_mode("--mode", "rigorous", str(self.review_file))["verdict"], "blocked")
        self.assertEqual(self.run_mode(*self.rigorous, str(self.review_file))["verdict"], "blocked")
        self.assertEqual(self.run_holdout(expected="wrong")["verdict"], "blocked")
        for change in [dict(author="developer"), dict(author="logic"), dict(handoff_sha256="wrong"),
                       dict(mapping={}), dict(mapping={"R1": ["public"]}), dict(mapping={"other": ["test"]}),
                       dict(files={"../project/orders.py": digest(self.source.read_bytes())})]:
            with self.subTest(change=change), patch.dict(self.plan, change):
                self.assertEqual(self.run_holdout()["verdict"], "blocked")
                self.assertFalse(self.reviews)
        self.hidden.write_text("raise RuntimeError('stale')\n")
        self.assertEqual(self.run_holdout()["verdict"], "blocked")
        self.assertFalse(self.reviews)

    def test_skipped_missing_or_ambiguous_hidden_result_cannot_pass(self):
        self.holdout()
        for body in ("<skipped/>", "</testcase><testcase name='unpublished_boundary'>"):
            with self.subTest(body=body):
                runner = RUNNER.replace("state = ''", "state = " + repr(body))
                self.assertEqual(self.run_holdout(runner=runner)["verdict"], "fail")
                self.assertFalse(self.reviews)
        self.plan["mapping"]["R1"].append("another_case")
        result = self.run_holdout()
        self.assertEqual(result["verdict"], "fail")
        self.assertEqual(result["hidden"]["outcomes"], {"passed": 1, "missing": 1})
        self.assertFalse(self.reviews)

    def test_holdout_is_rechecked_after_review(self):
        self.holdout()
        original = review.review_role

        def change_suite(evidence, profile):
            if profile.stem == "dev-code-reviewer":
                self.hidden.write_text("changed after testing")
            return original(evidence, profile)

        with patch.object(review, "review_role", side_effect=change_suite):
            result = self.run_holdout()
        self.assertEqual(result["verdict"], "blocked")
        self.assertEqual(len(self.reviews), 2)

    def test_public_snapshot_rechecked_after_hidden_run(self):
        self.holdout("from pathlib import Path\ndef unpublished_boundary(): Path('orders.py').write_text('changed')\n")
        result = self.run_holdout()
        self.assertEqual(result["verdict"], "blocked")
        self.assertIn("stale", result["diagnostics"][0])
        self.assertFalse(self.reviews)
