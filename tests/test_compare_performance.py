"""Only compare like-for-like measurements, independently of the functional verdict."""
import hashlib
import json
import unittest

if __package__:
    from .project_cli import run_script, temp_root
else:
    from project_cli import run_script, temp_root


class TestPerformance(unittest.TestCase):
    def setUp(self):
        self.root = temp_root(self)
        self.old = dict(workload="200 cold searches", metric="p95", unit="ms", direction="lower",
                        environment="local offline", revision="v1", harness="s1",
                        samples=[20, 19, 21], observation="results=33; writes=0")
        self.new = dict(self.old, revision="v2", samples=[8, 10, 9])

    def compare(self, *args, error=None):
        before, after = self.root / "old", self.root / "new"
        before.write_text(json.dumps(self.old))
        after.write_text(json.dumps(self.new))
        result = run_script("compare_performance.py", before, after, *args, text=True)
        if error:
            self.assertEqual(result.returncode, 1)
            self.assertIn(error, result.stderr)
            self.assertFalse(result.stdout)
            return None
        self.assertEqual(result.returncode, 0, result.stderr)
        return json.loads(result.stdout)

    def test_improvement_and_target_are_distinct(self):
        result = self.compare("--target", "9")
        self.assertEqual((result["signal"], result["before"], result["after"]), ("improved", 20, 9))
        self.assertFalse(result["all_samples_meet_target"])
        self.assertIsNone(result["matched_tests"])
        self.new["samples"] = [10, 11, 19]
        self.assertEqual(self.compare()["signal"], "overlap")
        self.old["direction"] = self.new["direction"] = "higher"
        self.new["samples"] = [1, 0, 2]
        self.assertEqual(self.compare()["signal"], "regressed")
        self.new["samples"] = [23, 22, 40]
        self.assertTrue(self.compare("--target", "22")["all_samples_meet_target"])

    def test_changed_harness_or_side_effects_are_never_a_win(self):
        for field in ("workload", "environment", "harness", "unit", "metric", "observation", "revision"):
            with self.subTest(field=field):
                old = self.new[field]
                self.new[field] = "v1" if field == "revision" else "changed"
                error = {"observation": "side effects", "revision": "revisions"}.get(field, field)
                self.compare(error=error)
                self.new[field] = old

    def test_no_cherry_picking_or_nonnumeric_observations(self):
        for values in ([1, 2], [True, 1, 2], [float("nan"), 1, 2], [float("inf"), 1, 2], [-1, 2, 3]):
            self.new["samples"] = values
            self.compare(error="measurements")
        self.new["samples"] = [1, 2, 3, 4]
        self.compare(error="sample count")

    def test_both_original_test_reports_and_identical_successes_are_required(self):
        def write(label, run, xml):
            path = self.root / label
            path.write_text(f"<testsuite>{xml}</testsuite>")
            run["junit_sha256"] = hashlib.sha256(path.read_bytes()).hexdigest()
            return path

        success = '<testcase name="search"/>'
        a = write("a", self.old, success)
        b = write("b", self.new, success)
        pair = ("--before-junit", a, "--after-junit", b)
        self.assertEqual(self.compare(*pair)["matched_tests"], 1)
        self.compare(error="original JUnit")
        self.compare("--before-junit", a, error="both JUnit")
        b.write_text("replaced")
        self.compare(*pair, error="does not match")
        write("b", self.new, '<testcase name="other"/>')
        self.compare(*pair, error="selectors")
        for body in ("", "<skipped/>", "<failure/>", "<error/>"):
            xml = f'<testcase name="search">{body}</testcase>' if body else ""
            write("b", self.new, xml)
            self.compare(*pair, error="complete passing")


if __name__ == "__main__":
    unittest.main()
