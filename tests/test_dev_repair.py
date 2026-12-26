import copy
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest

if __package__:
    from .project_cli import digest, run_script, script_path
else:
    from project_cli import digest, run_script, script_path


class JUnitAssertionTests(unittest.TestCase):
    def test_failure_requires_one_consistent_executed_outcome(self):
        with script_path():
            from dev_junit import read_results
        positives = (
            '><failure/>',
            'status="failed"><failure type="org.opentest4j.AssertionFailedError"/>',
            'status="run" result="completed"><failure type="" message="Expected 3"/>',
            'result="FAIL"><failure type="CustomComparisonFailure"/>',
            '><failure type="AssertionError" message="expected no setup error"/>',
            '><failure type="AssertionError" message="ImportError: expected missing dependency"/>',
            '><failure message="Error: expect(value).toBe(4)"/>',
            '><failure type="NUnit.Framework.AssertionException"/>',
            '><failure type="Xunit.Sdk.EqualException"/>',
            '><failure message="AssertionError: expected TypeError: failed"/>',
            '><failure message="assert 1 == 2"/>',
            '><failure message="item limit exceeded&#10;assert 5 == 4"/>',
            '><failure message="超出上限&#10;assert 5 == 4"/>',
            '><failure message="超出上限">Traceback (most recent call last):\n'
            '  File "test.py", line 4, in retry\n    assert len(rows) == 4\nAssertionError: 超出上限</failure>',
            '><failure message="Failed: DID NOT RAISE ValueError"/>',
            '><failure>Traceback (most recent call last):\n    assert ok\nAssertionError: was false</failure>',
            '><failure>&gt;  assert ok\nE   assert False\n\ntest.py:45: AssertionError</failure>',
        )
        negatives = (
            'status="notrun"><failure/>', 'result="suppressed"><failure/>',
            'result="error"><failure/>', 'status="passed"><failure/>',
            'result="not_executed"><failure/>', '><failure/><skipped/>',
            '><failure/><error/>', '><failure/><failure/>',
            '><failure type="ModuleNotFoundError"/>', '><failure type="java.lang.ClassNotFoundException"/>',
            '><failure phase="setup"/>', '><failure type="startup"/>',
            '><failure message="ImportError: package unavailable"/>',
            '><failure type="TypeError" message="argument must be str"/>',
            '><failure message="TypeError: object of type NoneType has no len()"/>',
            '><failure type="java.lang.NullPointerException"/>',
            '><failure type="OtherUnhandledFault"/>',
            '><failure>Traceback (most recent call last):\n  ValueError: invalid input</failure>',
            '><failure message="Error: cannot connect"/>',
            '><failure message="StopIteration">assert len(items) == 4</failure>',
            '><failure message="StopAsyncIteration"/>',
            '><failure>Traceback (most recent call last):\n  File "test.py", line 4\n    assert len(rows) == 4\n'
            'TypeError: object of type NoneType has no len()</failure>',
            '><failure>Traceback (most recent call last):\n    assert next(rows) == 4\nStopIteration</failure>',
            '><failure>&gt; assert len(rows) == 4\nE   TypeError: not iterable\n\ntest.py:45: TypeError</failure>',
            '><failure message="DatabaseNotReady: service unavailable"/>',
            '><failure message="TypeError: invalid quantity&#10;Expected an integer"/>',
            '><failure message="ValueError: bad type&#10;assert quantity == 4"/>',
            '><failure message="client.Lost: no route&#10;AssertionError: unrelated"/>',
            '><failure>Traceback (most recent call last):\n    assert get()\nValueError: bad\nExpected 4</failure>',
            '><failure message="Expected a number">cart.py:3: TypeError</failure>',
            '><failure message="Expected a number">Traceback (most recent call last):\n'
            '  File "test.py", line 4, in retry\n    assert len(rows) == 4\nTypeError: Expected a number</failure>',
            '><failure message="Expected a value">Traceback (most recent call last):\n'
            '    assert value\nAssertionError: expected\nTraceback (most recent call last):\n'
            '    flush()\nOSError: Expected a value</failure>',
            '><failure message="StopIteration&#10;assert 5 == 4"/>',
        )
        for case in positives + negatives:
            with self.subTest(case=case):
                xml = f'<testsuite xmlns="urn:junit"><testcase name="limit" {case}</testcase></testsuite>'
                for strict in (False, True):
                    _, failed, assertions = read_results(xml, strict=strict)
                    self.assertTrue(failed)
                    self.assertEqual(assertions, ["limit"] if case in positives else [])


RUNNER = """from app import cap
from pathlib import Path
import sys

try:
    assert cap(7) == 4
except AssertionError:
    result = '<failure type="AssertionError"/>'
    other = '<testcase name="unrelated"><failure/></testcase>'
else:
    result = ''
    other = '<testcase name="extra"><skipped/></testcase>'
assert cap(3) == 3
assert cap(4) == 4
Path(sys.argv[1]).write_text(
    '<testsuite><testcase classname="Orders" name="limit">' + result + '</testcase>'
    '<testcase name="normal"/><testcase name="equal"/>' + other + '</testsuite>'
)
sys.exit(int(bool(result)))
"""


class RepairTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        folder = TemporaryDirectory()
        cls.addClassCleanup(folder.cleanup)
        root = Path(folder.name)
        project = root / "project"
        project.mkdir()
        (project / "check.py").write_text(RUNNER)
        mapping, design = root / "map.json", root / "design.json"
        mapping.write_text(json.dumps({"R1": {"boundary": ["Orders#limit"], "other": ["normal", "equal"]}}))
        design.write_text(json.dumps({"coverage": {"R1": {"tests": ["boundary", "other"]}}}))
        cls.reports = []
        cls.receipts = []
        for name, limit in (("before", 5), ("after", 4)):
            (project / "app.py").write_text(f"def cap(n): return min(n, {limit})\n")
            report = root / f"{name}.xml"
            result = run_script(
                "verify_dev_coverage.py", "--project", project, "--map", mapping, "--design", design,
                "--requirement", "R1", "--snapshot", "app.py", "--snapshot", "check.py",
                "--keep-junit", report, "--", sys.executable, "-B", "check.py", "{junit}",
            )
            if result.returncode != int(name == "before"):
                raise AssertionError((result.stdout, result.stderr))
            cls.reports.append(report)
            cls.receipts.append(json.loads(result.stdout))

    def setUp(self):
        self.before, self.after = copy.deepcopy(self.receipts)
        self.original, self.repaired = self.reports
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)

    def check(self, expected, *opts, reports=True, duplicate=False):
        left, right = self.root / "before.json", self.root / "after.json"
        left.write_text(json.dumps(self.before))
        contents = json.dumps(self.after)
        if duplicate:
            contents = contents.replace('"normal":', '"normal": "failed", "normal":', 1)
        right.write_text(contents)
        if reports:
            opts = (*opts, "--before-junit", self.original, "--after-junit", self.repaired)
        result = run_script("verify_dev_repair.py", left, right, "--test-file", "check.py",
                            "--witness", "R1", "Orders#limit", *opts)
        self.assertEqual(result.returncode, expected, result.stdout or result.stderr)
        return json.loads(result.stdout)

    def test_coverage_reports_replay_only_requested_witnesses(self):
        self.assertEqual(self.before["assertion_failures"], ["Orders#limit", "unrelated"])
        result = self.check(0)
        self.assertTrue(result["reports_checked"])
        self.assertNotIn("controls", result)
        self.assertFalse(self.check(0, reports=False)["reports_checked"])
        self.check(1, "--witness", "R1", "normal")
        self.check(1, "--before-junit", self.original, reports=False)
        self.check(1, "--after-junit", self.repaired, reports=False)
        self.check(1, duplicate=True, reports=False)

    def test_requested_controls_must_pass_in_both_runs(self):
        controls = ("--control", "R1", "normal", "--control", "R1", "equal")
        for reports in (True, False):
            result = self.check(0, *controls, reports=reports)
            self.assertEqual(result["controls"], [["R1", "normal"], ["R1", "equal"]])
            self.assertEqual(result["reports_checked"], reports)
        for pair in (("R1", "Orders#limit"), ("unknown", "normal"), ("R1", "absent")):
            with self.subTest(control=pair):
                self.check(1, "--control", *pair)
        self.repaired = self.root / "regressed.xml"
        self.repaired.write_text(self.reports[1].read_text().replace(
            '<testcase name="normal"/>', '<testcase name="normal"><failure/></testcase>'))
        self.after["junit_sha256"] = digest(self.repaired)
        self.check(1, *controls)
        self.after.update(status="incomplete", test_exit_code=1, passed=0, assertion_failures=["normal"],
                          diagnostic="the report contains failed tests or errors")
        row = self.after["requirements"]["R1"]
        row["status"] = row["tests"]["normal"] = row["cases"]["other"]["normal"] = "failed"
        diagnostic = self.check(1, *controls)["diagnostic"]
        self.assertIn("R1: normal", diagnostic)
        self.assertIn("observed failed", diagnostic)
        self.check(1)  # An unrequested regression still blocks a successful comparison.

    def test_nonexecuted_or_ambiguous_control_cannot_prove_preserved_behavior(self):
        self.original = self.root / "not-passed.xml"
        case = '<testcase name="normal"/>'
        for outcome, replacement in (("skipped", '<testcase name="normal"><skipped/></testcase>'),
                                     ("ambiguous", case + case)):
            with self.subTest(outcome=outcome):
                self.original.write_text(self.reports[0].read_text().replace(case, replacement))
                self.before["junit_sha256"] = digest(self.original)
                row = self.before["requirements"]["R1"]
                row["tests"]["normal"] = row["cases"]["other"]["normal"] = outcome
                self.check(0, "--control", "R1", "equal")
                self.check(1, "--control", "R1", "normal")

    def test_rejects_changed_or_inconsistent_receipts_without_reports(self):
        with script_path():
            from verify_dev_repair import verify
        for path, new in (
            (("scope",), ["R1", "R1"]), (("scope",), ["R1", "R2"]), (("test_exit_code",), 3),
            (("assertion_failures",), ["Orders#limit"]), (("passed",), 3), (("confirmed",), 0),
            (("requirements", "R1", "status"), "failed"),
            (("requirements", "R1", "tests"), {"Orders#limit": "passed"}),
            (("requirements", "R1", "cases"), {"boundary": {"Orders#limit": "passed"}}),
            (("requirements", "R1", "cases", "other"), {"normal": "failed", "equal": "passed"}),
            (("requirements", "R1", "cases", "other"), {"Orders#limit": "passed", "normal": "passed", "equal": "passed"}),
        ):
            with self.subTest(path=path, value=new):
                after = copy.deepcopy(self.after)
                row = after
                for key in path[:-1]:
                    row = row[key]
                row[path[-1]] = new
                with self.assertRaises(ValueError):
                    verify(self.before, after, ["check.py"], [("R1", "Orders#limit")])

    def test_other_mapped_failure_does_not_change_the_witness_or_deferred_scope(self):
        for receipt in (self.before, self.after):
            receipt["scope"].append("later")
            receipt["requirements"]["later"] = {"status": "deferred", "cases": {}, "tests": {}}
        report = self.original.read_text().replace(
            '<testcase name="normal"/>', '<testcase name="normal"><failure/></testcase>')
        self.original = self.root / "second-failure.xml"
        self.original.write_text(report)
        self.before["junit_sha256"] = digest(self.original)
        self.before["assertion_failures"].insert(1, "normal")
        row = self.before["requirements"]["R1"]
        row["tests"]["normal"] = row["cases"]["other"]["normal"] = "failed"
        self.check(0)
        self.check(0, "--witness", "R1", "normal")
        self.check(1, "--control", "R1", "normal")
        self.check(1, "--control", "later", "equal")
        self.before["assertion_failures"].remove("Orders#limit")
        self.check(1)
        self.check(1, reports=False)

    def test_changed_test_cannot_count_as_a_repair_if_omitted_from_test_file(self):
        with script_path():
            from verify_dev_repair import verify
        for test in ("tests/test_limit.py", "conftest.py", "src/test/java/orders/Fixture.java",
                     "web/limit.spec.ts", "order_test.go", "OrdersTests.cs"):
            with self.subTest(test=test):
                for app_changed in (True, False):
                    before, after = copy.deepcopy(self.receipts)
                    before["snapshot"][test] = "a" * 64
                    after["snapshot"][test] = "b" * 64
                    if not app_changed:
                        after["snapshot"]["app.py"] = before["snapshot"]["app.py"]
                    with self.assertRaisesRegex(ValueError, "test or fixture changed"):
                        verify(before, after, ["check.py"], [("R1", "Orders#limit")])

    def test_rejects_contradictory_baseline_and_unchanged_scope_with_missing_row(self):
        self.before["requirements"]["R1"]["status"] = "passed"
        self.check(1, reports=False)
        self.before["requirements"]["R1"]["status"] = "failed"
        self.before["scope"].append("R2")
        self.after["scope"].append("R2")
        self.check(1, reports=False)

    def test_rechecks_bytes_and_outcomes_even_if_report_digest_is_updated(self):
        original = self.original.read_text()
        repaired = self.repaired.read_text()
        self.original = self.root / "other.xml"
        self.original.write_text(original + "\n")
        self.check(1)
        for replacement in ('', '<skipped/>', '<error/>', '<failure/><skipped/>',
                            '<failure type="TypeError"/>', '<failure type="java.lang.NullPointerException"/>',
                            '<failure>Traceback (most recent call last):\n    assert seq[3]\nIndexError: short</failure>',
                            '<failure message="TypeError: object of type NoneType has no len()"/>',
                            '<failure message="TypeError: invalid quantity&#10;Expected an integer"/>',
                            '<failure/></testcase><testcase classname="Orders" name="limit">'):
            with self.subTest(replacement=replacement):
                self.original.write_text(original.replace('<failure type="AssertionError"/>', replacement))
                self.before["junit_sha256"] = digest(self.original)
                self.check(1)
        self.original = self.reports[0]
        self.before["junit_sha256"] = digest(self.original)
        self.repaired = self.root / "tampered.xml"
        for altered in (repaired.replace("<skipped/>", "<error/>"), repaired.replace("normal", "renamed"),
                        repaired.replace("<testsuite>", '<testsuite failures="1">'), "<testsuite>"):
            with self.subTest(altered=altered):
                self.repaired.write_text(altered)
                self.after["junit_sha256"] = digest(self.repaired)
                self.check(1)


if __name__ == "__main__":
    unittest.main()
