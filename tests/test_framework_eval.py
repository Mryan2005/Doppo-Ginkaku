"""Real behavior checks from external test files, under the same protocol as /eval."""
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest


ROOT = Path(__file__).resolve().parents[1]
TOOL = ROOT / "plugins/software-development-framework/skills/software-development-framework/scripts/eval_framework.py"
DRIVER = """from pathlib import Path
import runpy, sys, xml.etree.ElementTree as XML
sys.path.insert(0, '.')
mod = runpy.run_path(str(Path(sys.argv[1]) / 'checks.py'))
suite = XML.Element('testsuite')
bad = False
for name in ('basic', 'boundary'):
    case = XML.SubElement(suite, 'testcase', name=name)
    try:
        mod[name]()
    except AssertionError:
        XML.SubElement(case, 'failure')
        bad = True
    except NotImplementedError:
        XML.SubElement(case, 'skipped')
XML.ElementTree(suite).write(sys.argv[2])
sys.exit(int(bad))
"""


class EvaluationTests(unittest.TestCase):
    def setUp(self):
        root = TemporaryDirectory()
        self.addCleanup(root.cleanup)
        self.suite = Path(root.name) / "suite"
        self.run_dir = Path(root.name) / "run"
        self.case = self.suite / "quota"
        (self.case / "starter").mkdir(parents=True)
        (self.case / "checks").mkdir()
        self.code = self.case / "starter" / "quota.py"
        self.code.write_text("def count(x): return x")
        self.checks = self.case / "checks" / "checks.py"
        self.checks.write_text("from quota import count\ndef basic(): assert count(2) == 2\n"
                               "def boundary(): assert count(8) == 4\n")
        data = {"id": "quota", "prompt": "cap", "requirements": {"r1": "keep", "r2": "limit"},
                "mapping": {"r1": ["basic"], "r2": ["boundary"]}}
        (self.suite / "suite.json").write_text(json.dumps({"cases": [data]}))
        self.command = [sys.executable, "-B", "-c", DRIVER, "{checks}", "{junit}"]

    def invoke(self, action, *flags, success=True):
        result = subprocess.run([sys.executable, "-B", str(TOOL), action, "--suite", str(self.suite),
                                 "--run", str(self.run_dir), *flags, "--", *self.command], capture_output=True)
        self.assertEqual(result.returncode, 0 if success else 2, (result.stdout, result.stderr))
        return json.loads(result.stdout)

    def prepare(self, trials=1):
        plan = self.invoke("prepare", "--model", "demo", "--budget", "one", "--trials", str(trials))
        self.expected = plan["expected"]
        self.sessions = self.run_dir / "sessions.json"
        self.jobs = json.loads(self.sessions.read_text())
        for job, row in self.jobs.items():
            self.assertEqual((self.run_dir / "work" / job / "quota.py").read_bytes(), self.code.read_bytes())
            self.assertFalse((self.run_dir / "work" / job / "checks").exists())
            row.update(session=job, model="demo", budget="one", framework=job.endswith("framework"))
        self.sessions.write_text(json.dumps(self.jobs))

    def score(self, success=True):
        result = self.invoke("score", "--expected", self.expected, success=success)
        if not success:
            self.assertEqual(result["status"], "incomplete")
            self.assertNotIn("requirements", result)
        return result

    def test_paired_measurement_distinguishes_task_and_requirement_denominators(self):
        self.prepare()
        current = self.run_dir / "work/quota/1/framework/quota.py"
        current.write_text("def count(x): return min(4, x)")
        report = self.score()
        self.assertEqual(report["requirements"]["baseline"], {"passed": 1, "percent": 50.0})
        self.assertEqual(report["requirements"]["change_pp"], 50)
        self.assertEqual(report["tasks"]["change_pp"], 100)
        self.assertEqual(report["tasks"]["gained"], 1)
        current.write_text("def count(x): return 0")
        report = self.score()
        self.assertEqual(report["requirements"]["change_pp"], -50)
        self.assertEqual(report["requirements"]["lost"], 1)
        self.assertEqual(report["tasks"]["both_failed"], 1)
        self.assertEqual(self.code.read_text(), "def count(x): return x")

    def test_prior_conditions_and_complete_pairs_required(self):
        self.prepare(2)
        self.assertEqual(list(self.jobs)[2], "quota/2/framework")
        report = self.score()
        self.assertEqual(report["tasks"]["total"], 2)
        self.assertEqual(report["cases"], 1)
        self.assertEqual(report["requirements"]["change_pp"], 0)
        self.assertEqual(report["requirements"]["total"], 4)
        key = "quota/1/framework"
        for change in (dict(session="quota/1/baseline"), dict(model="other"), dict(budget="extra"),
                       dict(framework=False), dict(session="")):
            self.sessions.write_text(json.dumps({**self.jobs, key: {**self.jobs[key], **change}}))
            self.score(False)
        self.sessions.write_text(json.dumps(dict(list(self.jobs.items())[:-1])))
        self.score(False)

    def test_changed_grader_or_prompt_and_skipped_or_mismatched_tests_block_results(self):
        self.prepare()
        self.checks.write_text("raise RuntimeError")
        self.assertIn("changed", self.score(False)["diagnostic"])
        self.run_dir = self.run_dir.parent / "next"
        self.checks.write_text("def basic(): pass\ndef boundary(): raise NotImplementedError\n")
        self.prepare()
        self.assertIn("skipped", self.score(False)["diagnostic"])
        prompt = self.run_dir / "quota.txt"
        prompt.write_text("different instructions")
        self.assertIn("prompt changed", self.score(False)["diagnostic"])

    def test_runner_error_is_not_a_scored_failure(self):
        self.command[3] = DRIVER.replace("'failure'", "'error'")
        self.prepare()
        self.assertIn("runner errors", self.score(False)["diagnostic"])

    def test_empty_or_incomplete_benchmark_does_not_create_workspaces(self):
        spec = self.suite / "suite.json"
        config = json.loads(spec.read_text())
        del config["cases"][0]["mapping"]["r1"]
        spec.write_text(json.dumps(config))
        self.invoke("prepare", "--model", "demo", "--budget", "one", success=False)
        self.assertFalse(self.run_dir.exists())
