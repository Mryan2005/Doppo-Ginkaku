"""Exercise a verifier-owned runner, including a counterexample outside the developer's tests."""
from argparse import Namespace
import hashlib
import json
import sys
import unittest
from unittest.mock import patch

import test_framework_verification as fixtures


RUNNER = "import runpy,sys; sys.argv.pop(0); runpy.run_path(sys.argv[0])"
PROBE = """import os
assert os.environ["SDF_ISOLATED_REVIEW"] == "1"
assert "CODEX_TEST_MARKER" not in os.environ and "OPENAI_API_KEY" not in os.environ
print("do not forward private logs")
""" + fixtures.RUN.replace('("large", 7, 4)', '("boundary", 5, 4)')


class IndependentVerification(unittest.TestCase):
    def setUp(self):
        self.app = app = fixtures.Verification()
        app.setUp()
        self.addCleanup(app.doCleanups)
        app.env["CODEX_TEST_MARKER"] = "private"
        self.probe = app.root / "probe.py"
        self.probe.write_text(PROBE)
        self.plan = app.root / "independent.json"
        self.mapping = {
            "R001": {"implementation": ["orders.py:1"], "assertions": {
                "small": {"file": "check.py", "expected": "two stays two"}}},
            "R002": {"implementation": ["orders.py:1"], "assertions": {
                "boundary": {"file": "@probe.py", "expected": "five capped at four"}}},
        }

    def verify(self, code=0, *options, verifier="verifier"):
        self.plan.write_text(json.dumps(self.mapping))
        return self.app.audit(code, "--independent", verifier, "--developer", "developer",
                              "--independent-map", self.plan, *options, "--", sys.executable, "-B",
                              "-c", RUNNER, "{tests}", "{junit}")

    def test_replay_is_not_an_independent_pass_and_a_new_assertion_catches_a_real_bug(self):
        app = self.app
        app.source.write_text("def count(n): return 4 if n == 7 else n\n")
        app.collect()
        replay = app.audit(0)
        self.assertEqual(replay["verification"], "replay")
        self.assertFalse(replay["rerun"] or replay["delivery_verified"])
        report = self.verify(1)
        self.assertEqual(report["receipt_verdict"], "pass")
        self.assertTrue(report["rerun"])
        self.assertFalse(report["delivery_verified"])
        self.assertEqual(report["counts"], {"passed": 1, "failed": 1})
        row = report["requirements"]["R002"]
        self.assertEqual(row["implementation"], ["orders.py:1"])
        self.assertEqual(row["source"], "cap at four")
        self.assertEqual(row["revision"], hashlib.sha256(app.checklist.read_bytes()).hexdigest())
        self.assertEqual(row["assertions"]["boundary"]["result"], "failed")
        self.assertNotIn("do not forward", json.dumps(report))

    def test_current_intake_revision_and_private_runs_per_file(self):
        app = self.app
        task = app.call("design_intake.py", "new")["task"]
        app.call("design_intake.py", "update", task, "0",
                 changes=[{k: v for k, v in item.items() if k != "id"} for item in app.items])
        app.flags = ["--task", task]
        app.collect("--task", task)
        report = self.verify()
        self.assertTrue(report["delivery_verified"])
        self.assertEqual(report["verification"], "independent")
        self.assertEqual(set(report["test_files"]), {"@probe.py", "check.py"})
        self.assertEqual(report["requirements"]["R001"]["revision"], 1)
        self.assertEqual(report["requirements"]["R002"]["assertions"]["boundary"]["result"], "passed")
        self.assertEqual(sorted(p.name for p in app.project.iterdir()), ["check.py", "orders.py"])

    def test_quick_scoped_delivery_needs_the_verifiers_actual_diff(self):
        app = self.app
        scope = app.root / "baseline"
        app.source.write_text("def count(n): return n")
        pin = app.call("dev_scope.py", "start", "--basis", "cap at four", "--allow", "orders.py", "--save", scope)
        app.source.write_text("def count(n): return min(n, 4)")
        guard = ["--edit-scope", scope, pin["sha256"]]
        app.collect(*guard)
        app.flags.extend(guard)
        for options in ([], ["--checked-diff", "0" * 64]):
            report = self.verify(2, *options)
            self.assertFalse(report["delivery_verified"] or report["rerun"])
            self.assertIn("--checked-diff", report["diagnostics"][0])
        actual = app.call("dev_scope.py", "check", scope, "--expected", pin["sha256"], "--diff")
        self.assertIn("-def count(n): return n", actual["diff"])
        verified = self.verify(0, "--checked-diff", hashlib.sha256(actual["diff"].encode()).hexdigest())
        self.assertTrue(verified["delivery_verified"])
        self.assertEqual(verified["diff_sha256"], actual["diff_sha256"])

    def test_a_different_entry_cannot_pass_as_the_same_requirement(self):
        app = self.app
        focus = dict(target="orders", entry="new", artifact="service", keep=["no writes"])
        app.items[0]["focus"] = focus
        task = app.call("design_intake.py", "new")["task"]
        app.call("design_intake.py", "update", task, "0",
                 changes=[{k: v for k, v in item.items() if k != "id"} for item in app.items])
        app.flags = ["--task", task]
        app.collect("--task", task)
        self.assertEqual(app.audit(0)["requirements"]["R001"]["focus"], focus)
        report = self.verify()
        self.assertEqual(report["requirements"]["R001"]["focus"], focus)
        self.assertNotIn("focus", report["requirements"]["R002"])
        app.data["requirements"][0]["focus"] = dict(focus, entry="reopen")
        self.assertIn("complete request", app.audit(2)["diagnostics"][0])
        del app.data["requirements"][0]["focus"]
        self.assertIn("complete request", app.audit(2)["diagnostics"][0])

    def test_missing_or_reused_roles_and_nonexistent_source_lines_block_before_running(self):
        self.app.collect()
        for session in ("developer", "developer ", ""):
            self.assertFalse(self.verify(2, verifier=session)["rerun"])
        self.assertFalse(self.app.audit(2, "--independent", "verifier", "--developer", "developer")["rerun"])
        for location in ("orders.py:0", "orders.py:2", "../probe.py:1", "unknown.py:1", "check.py:2"):
            with self.subTest(location=location), patch.dict(self.mapping["R001"], implementation=[location]):
                self.assertFalse(self.verify(2)["rerun"])
        self.mapping.pop("R001")
        self.assertFalse(self.verify(2)["rerun"])

    def test_every_design_test_and_review_session_is_excluded(self):
        with patch.object(sys, "path", [str(fixtures.SCRIPTS), *sys.path]):
            from verify_independent import check_sessions
        handoff = {"designer": "designer", "design_reviews": {"syntax": "syntax", "logic": "logic"},
                   "artifact_receipts": {"src": {"review_thread": "artifact"}}}
        review = {"hidden": {"author": "tester"}, "reviews": {
            "requirements": {"review_thread": "requirements"}, "code": {"review_thread": "code"}}}
        for role in ("developer", "designer", "syntax", "logic", "artifact", "tester", "requirements", "code"):
            with self.subTest(role=role), self.assertRaises(ValueError):
                check_sessions(Namespace(independent=role, developer="developer"), handoff, review)

    def test_syntax_reviewer_may_repeat_only_across_artifacts(self):
        with patch.object(sys, "path", [str(fixtures.SCRIPTS), *sys.path]):
            from dev_handoff import rigorous_participants
            from review_dev_change import review_participants
            from verify_independent import check_sessions
        receipts = {name: {"review_thread": thread} for name, thread in
                    [("a", "syntax"), ("b", "artifact"), ("c", "artifact")]}
        receipts["d"] = {"kind": "native"}
        handoff = dict(designer="designer", design_reviews=dict(syntax="syntax", logic="logic"),
                       authorization_reference="request", artifact_receipts=receipts)
        participants = review_participants("developer", handoff)
        self.assertTrue(rigorous_participants(handoff, participants))
        self.assertFalse(rigorous_participants(handoff, participants - {"developer"}))
        args = Namespace(independent="verifier", developer="developer")
        check_sessions(args, handoff, {})
        for role in [{"hidden": {"author": "artifact"}}, {"reviews": {"code": {"review_thread": "artifact"}}}]:
            with self.assertRaises(ValueError):
                check_sessions(args, handoff, role)
        with self.assertRaises(ValueError):
            review_participants("artifact", handoff)

    def test_skipped_ambiguous_missing_extra_skips_or_partial_report_never_pass(self):
        self.app.collect()
        case = '<testcase name="boundary"/>'
        for xml, expected in (
            ('<testsuite><testcase name="boundary"><skipped/></testcase></testsuite>', "skipped"),
            ('<testsuite><testcase name="other"/></testsuite>', "missing"),
            (f'<testsuite>{case}{case}</testsuite>', "ambiguous"),
            (f'<testsuite>{case}<testcase name="other" status="notrun"/></testsuite>', "passed"),
            (f'<testsuite skipped="1">{case}</testsuite>', "missing"),
            (f'<testsuite tests="2">{case}</testsuite>', "missing"),
        ):
            with self.subTest(xml=xml):
                self.probe.write_text("import sys,pathlib; pathlib.Path(sys.argv[1]).write_text(" + repr(xml) + ")")
                report = self.verify(2)
                self.assertFalse(report["delivery_verified"])
                self.assertEqual(report["requirements"]["R002"]["assertions"]["boundary"]["result"], expected)

    def test_freshness_checks_cover_implementation_extra_tests_and_the_original_checklist(self):
        app = self.app
        app.collect()
        for file in (app.source, self.probe, app.checklist):
            with self.subTest(file=file):
                original = file.read_bytes()
                self.probe.write_text(f"from pathlib import Path\nPath({str(file)!r}).write_text('changed')\n" + PROBE)
                try:
                    result = self.verify(2)
                    self.assertFalse(result["delivery_verified"])
                    self.assertTrue(result["diagnostics"])
                finally:
                    file.write_bytes(original)
        app.source.write_text("def count(n): return n")
        self.assertFalse(self.verify(2)["rerun"])

    def test_regression_plan_is_recomputed_and_unmapped_files_run_separately(self):
        app = self.app
        extra = app.project / "test_regression.py"
        extra.write_text(fixtures.RUN.replace('("large", 7, 4)', '("regression", 8, 5)'))
        app.collect()
        automatic = self.verify(1)
        self.assertEqual(automatic["regression_basis"], "snapshot")
        self.assertEqual(automatic["test_files"][extra.name]["status"], "failed")
        context = app.call(fixtures.MAP, "context", "--stage", "verify", "--change", "orders.py")
        plan = context["regression"]
        self.assertEqual(plan["tests"], [extra.name])
        location = app.root / "regression.json"
        location.write_text(json.dumps(context))
        flags = ("--regression-plan", location)
        report = self.verify(1, *flags)
        self.assertEqual(report["test_files"][extra.name]["status"], "failed")
        self.assertEqual(report["counts"], {"passed": 2})
        self.assertFalse(report["delivery_verified"])
        for update in ({"total": 2, "truncated": True}, {"total": 0, "tests": []}):
            with self.subTest(update=update):
                location.write_text(json.dumps(dict(context, regression=dict(plan, **update))))
                self.assertFalse(self.verify(2, *flags)["rerun"])
        location.write_text(json.dumps(context))
        extra.write_text(fixtures.RUN)
        self.assertIn("context changed", self.verify(2, *flags)["diagnostics"][0])
        context = app.call(fixtures.MAP, "context", "--stage", "verify", "--change", "orders.py")
        location.write_text(json.dumps(context))
        self.assertTrue(self.verify(0, *flags)["delivery_verified"])

    def test_uncertain_scope_runs_affected_tests_and_blocks_on_the_gap(self):
        app = self.app
        (app.project / "conftest.py").write_text("# shared fixtures\n")
        (app.project / "test_orders.py").write_text(fixtures.RUN)
        marker = app.root / "unrelated-ran"
        (app.project / "test_unrelated.py").write_text(f"from pathlib import Path\nPath({str(marker)!r}).touch()")
        app.collect("--snapshot", "conftest.py")
        result = self.verify(2)
        self.assertFalse(marker.exists())
        self.assertEqual(set(result["test_files"]), {"check.py", "@probe.py", "test_orders.py"})
        self.assertEqual(result["test_files"]["test_orders.py"]["status"], "passed")
        self.assertIn("conftest.py", result["gap_review"]["unverified"])
        self.assertFalse(result["delivery_verified"])

    def test_runtime_file_loader_cannot_silently_hide_a_regression(self):
        app = self.app
        (app.project / "test_runtime.py").write_text(
            "import importlib.util as util\nspec = util.spec_from_file_location('cap', 'orders.py')\n"
            "module = util.module_from_spec(spec)\nspec.loader.exec_module(module)\nassert module.count(7) == 7\n")
        app.collect()
        result = self.verify(2)
        self.assertIn("test_runtime.py", result["gap_review"]["unverified"])
        self.assertNotIn("test_runtime.py", result["test_files"])
        self.assertFalse(result["delivery_verified"])

    def test_a_valid_map_pin_cannot_hide_failures_by_omitting_or_narrowing_the_plan(self):
        app = self.app
        extra = app.project / "test_orders.py"
        extra.write_text(fixtures.RUN.replace('("large", 7, 4)', '("regression", 8, 5)'))
        context = app.call(fixtures.MAP, "context", "--stage", "verify", "--change", "check.py")
        self.assertEqual(context["regression"]["tests"], [])
        page = app.root / "context.json"
        page.write_text(json.dumps(context))
        app.collect("--context", page)
        automatic = self.verify(1)
        self.assertFalse(automatic["delivery_verified"])
        self.assertEqual(automatic["regression"]["tests"], [extra.name])
        self.assertEqual(automatic["test_files"][extra.name]["status"], "failed")
        narrowed = self.verify(2, "--regression-plan", page)
        self.assertIn(extra.name, narrowed["diagnostics"][0])
        self.assertFalse(narrowed["delivery_verified"])

    def test_explicit_plan_cannot_drop_a_reviewed_dependency_outside_implementation_locations(self):
        app = self.app
        (app.project / "billing.py").write_text("def price(n): return min(n, 4)")
        extra = app.project / "test_billing.py"
        extra.write_text(fixtures.RUN.replace("from orders import count", "from billing import price as count"))
        app.collect("--snapshot", "billing.py")
        context = app.call(fixtures.MAP, "context", "--stage", "verify", "--change", "orders.py")
        self.assertNotIn(extra.name, context["regression"]["tests"])
        page = app.root / "context.json"
        page.write_text(json.dumps(context))
        self.assertIn(extra.name, self.verify(2, "--regression-plan", page)["diagnostics"][0])
        unconfirmed = self.verify(2)
        self.assertFalse(unconfirmed["rerun"])
        self.assertIn(extra.name, unconfirmed["diagnostics"][0])
        self.mapping["R001"]["assertions"]["small"]["file"] = extra.name
        result = self.verify(0, "--regression-plan", page)
        self.assertTrue(result["delivery_verified"])
        self.assertIn(extra.name, result["regression"]["tests"])

    def test_automatic_plan_exceeds_the_display_limit_and_prefers_known_git_changes(self):
        with patch.object(sys, "path", [str(fixtures.SCRIPTS), str(fixtures.MAP.parent), *sys.path]):
            from verify_independent import project_scope
            import pm_regression
        app = self.app
        (app.project / "billing.py").write_text("def price(): return 2")
        (app.project / "test_billing.py").write_text("from billing import price")
        expected = {f"test_orders_{n}.py" for n in range(51)}
        for name in expected:
            (app.project / name).write_text("from orders import count")
        app.collect("--snapshot", "billing.py")
        args = Namespace(project=app.project, regression_plan=None)
        report = {}
        with patch.object(pm_regression, "git_changes", return_value=["orders.py"]):
            planned = project_scope(args, report, app.data["acceptance"], "base")
        self.assertEqual(planned, expected)
        self.assertEqual(report["regression_basis"], "git")
        self.assertFalse(report["regression"]["truncated"])
        with self.assertRaisesRegex(ValueError, "test_billing.py"):
            project_scope(args, {}, app.data["acceptance"], None, implementation={"orders.py"})
        args.regression_plan = app.root / "plan.json"
        page = app.call(fixtures.MAP, "context", "--stage", "verify", "--change", "orders.py", "--test-limit", "51")
        args.regression_plan.write_text(json.dumps(page))
        acceptance = dict(app.data["acceptance"], edit_scope={"changed": ["orders.py"]})
        self.assertEqual(project_scope(args, {}, acceptance, None), expected)
        wider = app.call(fixtures.MAP, "context", "--stage", "verify", "--change", "orders.py",
                         "--change", "billing.py", "--test-limit", "52")
        args.regression_plan.write_text(json.dumps(wider))
        with self.assertRaisesRegex(ValueError, "unchanged files: billing.py"):
            project_scope(args, {}, acceptance, None)
        with patch.object(pm_regression, "git_changes", return_value=["orders.py"]):
            with self.assertRaisesRegex(ValueError, "unchanged files: billing.py"):
                project_scope(args, {}, app.data["acceptance"], "base")

    def test_strict_junit_distinguishes_errors_from_failures_at_each_suite_level(self):
        with patch.object(sys, "path", [str(fixtures.SCRIPTS), *sys.path]):
            from dev_junit import read_results
            from eval_framework import execute
        failure = '<testcase name="boundary"><failure/></testcase>'
        error = '<testcase name="setup" status="failed"><error/></testcase>'
        suite = f'<testsuite failures="1" errors="0">{failure}</testsuite>'
        valid = f'<testsuites failures="1" errors="1">{suite}<testsuite>{error}</testsuite></testsuites>'
        self.assertEqual(read_results(valid, strict=True)[2], ["boundary"])
        for malformed in (suite.replace('errors="0"', 'errors="1"'),
                          suite.replace('failures="1"', 'failures="0"'),
                          valid.replace('errors="1"', 'errors="0"')):
            with self.subTest(malformed=malformed):
                self.assertTrue(read_results(malformed)[1])
                with self.assertRaisesRegex(ValueError, "count differs"):
                    read_results(malformed, strict=True)
        self.app.collect()
        invalid = f'<testsuite failures="1" errors="1">{failure}</testsuite>'
        self.probe.write_text("import sys,pathlib; pathlib.Path(sys.argv[1]).write_text(" + repr(invalid) + "); sys.exit(1)")
        self.assertIn("errors count differs", self.verify(2)["diagnostics"][0])
        checks = self.app.root / "orders" / "checks"
        checks.mkdir(parents=True)
        (checks / "probe.py").write_bytes(self.probe.read_bytes())
        args = Namespace(suite=self.app.root, command=[sys.executable, "-B", "{checks}/probe.py", "{junit}"])
        case = dict(id="orders", mapping={"R002": ["boundary"]}, requirements={"R002": "cap"}, regression=[])
        with self.assertRaisesRegex(ValueError, "errors count differs"):
            execute(args, case, "orders/1/framework", snapshot=self.app.project)

    def test_review_catches_an_omitted_jvm_regression_and_an_incompatible_runner(self):
        app = self.app
        (app.project / "Cap.java").write_text("package shop; public class Cap {}")
        (app.project / "CapTest.java").write_text("package shop; class CapTest { Cap entry = new Cap(); }")
        app.collect("--snapshot", "Cap.java")
        page = app.call(fixtures.MAP, "context", "--stage", "verify", "--change", "orders.py")
        path = app.root / "narrow.json"
        path.write_text(json.dumps(page))
        narrow = self.verify(2, "--regression-plan", path)
        self.assertFalse(narrow["rerun"])
        self.assertIn("CapTest.java", narrow["diagnostics"][0])
        self.assertFalse(self.verify(2)["rerun"])
        page = app.call(fixtures.MAP, "context", "--stage", "verify", "--change", "orders.py", "--change", "Cap.java")
        path.write_text(json.dumps(page))
        report = self.verify(2, "--regression-plan", path)
        self.assertFalse(report["delivery_verified"])
        self.assertEqual(report["regression"]["tests"], ["CapTest.java"])
        self.assertEqual(report["test_files"]["CapTest.java"]["status"], "unverified")

    def test_review_with_git_base_requires_all_changed_files_in_scope(self):
        paths = [str(fixtures.SCRIPTS), str(fixtures.MAP.parent)]
        with patch.object(sys, "path", [*paths, *sys.path]):
            from verify_independent import project_scope
            import pm_regression
        app = self.app
        app.collect()
        args = Namespace(project=app.project, regression_plan=app.root / "regression.json")
        context = app.call(fixtures.MAP, "context", "--stage", "verify", "--change", "orders.py")
        args.regression_plan.write_text(json.dumps(context))
        with patch.object(pm_regression, "git_changes", return_value=["orders.py", "untracked.py"]):
            with self.assertRaisesRegex(ValueError, "plan omits changed files"):
                project_scope(args, {}, app.data["acceptance"], "base")
            args.regression_plan = None
            with self.assertRaisesRegex(ValueError, "snapshot omits changed files"):
                project_scope(args, {}, app.data["acceptance"], "base")
