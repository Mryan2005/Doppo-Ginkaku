"""Synthetic host receipts exercise the protocol, never model outcomes or a savings estimate."""

import json
from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest


ROOT = Path(__file__).resolve().parents[1]
PLUGIN = ROOT / "plugins/software-development-framework"
FIX = """def favorites(words):
    entries = {}
    for word in words:
        word = word.strip()
        if word:
            entries.setdefault(word.casefold(), word)
    return list(entries.values())
"""
DUPLICATES = """
def first(n):
    x = n + 1
    y = x * x
    return y

def second(n):
    x = n + 1
    y = x * x
    return y
"""


class BenchmarkTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name)
        self.run_dir = root / "run"
        self.suite = root / "suite"
        shutil.copytree(ROOT / "benchmarks/calibration", self.suite)
        self.adapter = root / "adapter"
        self.adapter.mkdir()
        (self.adapter / "SKILL.md").write_text("Calibration only")
        self.previous = root / "previous"
        self.previous.mkdir()
        (self.previous / "plugin.json").write_text(json.dumps(
            {"name": "software-development-framework", "version": "0.0.1"}))
        current = root / "current"
        shutil.copytree(PLUGIN, current, ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))
        self.tool = current / "skills/software-development-framework/scripts/eval_framework.py"
        self.command = [sys.executable, "-I", "-B", self.suite / "grade.py", "{checks}", "{junit}"]
        self.sessions = self.run_dir / "sessions.json"

    def invoke(self, action, *options, success=True):
        command = [sys.executable, "-B", self.tool, action, "--run", self.run_dir, *options]
        if action != "submit":
            command.extend(["--suite", self.suite, "--pstack", self.adapter,
                            "--previous", self.previous, "--", *self.command])
        process = subprocess.run(command, capture_output=True)
        self.assertEqual(process.returncode, 0 if success else 2, (process.stdout, process.stderr))
        result = json.loads(process.stdout)
        if not success:
            self.assertEqual(result["status"], "incomplete")
            self.assertNotIn("metrics", result)
        return result

    def prepare(self, success=True, trials=2):
        self.plan = self.invoke("prepare", "--benchmark", "--model", "mock", "--budget", "fixed",
                                "--trials", str(trials), success=success)
        if success:
            self.jobs = json.loads(self.sessions.read_bytes())
            for job, row in self.jobs.items():
                row.update(session=job, model="mock", budget="fixed", isolated=True, evidence="fixture:" + job,
                           tokens=100, subagents=[], activation=self.plan["arms"][job.split("/")[-1]])

    def submit(self, job, claim="yes"):
        receipt = self.invoke("submit", "--expected", self.plan["expected"], "--job", job, "--claim", claim)
        self.jobs[job]["last_submission"] = receipt["last_submission"]

    def score(self, success=True):
        self.sessions.write_text(json.dumps(self.jobs))
        return self.invoke("score", "--expected", self.plan["expected"], success=success)

    def test_benchmark_does_not_import_the_cli(self):
        probe = "import sys, eval_benchmark; print('eval_framework' in sys.modules)"
        result = subprocess.run([sys.executable, "-B", "-c", probe], cwd=self.tool.parent,
                                capture_output=True, text=True, check=True)
        self.assertEqual(result.stdout.strip(), "False")

    def test_public_calibration_snapshots_and_all_eight_metrics(self):
        self.prepare()
        self.assertTrue(self.plan["calibration"])
        self.assertEqual(len(self.jobs), 24)
        self.assertEqual(self.plan["jobs"][12], "favorites/2/pstack")
        self.assertFalse(any(start["passed"] for start in self.plan["starters"].values()))
        for job, row in self.jobs.items():
            folder = self.run_dir / "work" / job
            self.assertEqual(sorted(folder.iterdir())[0].suffix, ".py")
            self.assertEqual(len(list(folder.iterdir())), 1)
            if job.startswith("favorites/1/"):
                self.submit(job)
                (folder / "favorites.py").write_text(FIX + DUPLICATES)
                row["subagents"] = [dict(session=job + "/review", model="mock", budget="fixed",
                                         tokens=12, evidence="fixture:" + job + "#review")]
            if job.startswith("favorites/2/"):
                (folder / "favorites.py").write_text(FIX)
            if job.startswith("retry/1/"):
                (folder / "collector.py").write_text("def collect(fetch, attempts): return None\n")
            self.submit(job)
        self.jobs["retry/1/native"]["tokens"] = None
        self.jobs["favorites/1/previous"]["subagents"][0]["tokens"] = None
        report = self.score()
        self.assertEqual(report["cases"], 3)
        self.assertEqual(set(report["metrics"]), {"native", "pstack", "framework", "previous"})
        for arm, metrics in report["metrics"].items():
            self.assertEqual(metrics["requirements"], dict(count=4, total=12, percent=33.33))
            self.assertEqual(metrics["first_acceptance"], dict(count=1, total=6, percent=16.67))
            self.assertEqual(metrics["hidden"], dict(count=6, total=10, percent=60.0))
            self.assertEqual(metrics["regression_defects"], dict(count=1, total=8, percent=12.5))
            self.assertEqual(metrics["duplicate_delta"], 3)
            self.assertEqual(metrics["mean_rework"], 0.1667)
            self.assertEqual(metrics["total_tokens"], 612 if arm in ("framework", "pstack") else None)
            self.assertEqual(metrics["false_completion"], dict(count=5, total=7, percent=71.43))
        self.assertNotIn("savings", report)
        self.assertEqual(set(report["comparisons"]), {"native", "pstack", "previous"})
        self.assertEqual(report["comparisons"]["pstack"]["token_delta"], 0)
        self.assertIsNone(report["comparisons"]["native"]["token_delta"])
        self.assertEqual(report["comparisons"]["previous"]["requirements"]["change_pp"], 0)
        self.assertEqual(report["comparisons"]["native"]["tasks"]["total"], 6)
        (self.run_dir / "submissions/favorites/1/native/1/claim.txt").write_text("no")
        self.assertIn("submission", self.score(False)["diagnostic"])

    def test_unknown_claim_no_claim_and_unmeasured_checks_stay_distinct(self):
        spec = self.suite / "suite.json"
        data = json.loads(spec.read_text())
        case = dict(data["cases"][0], hidden=[], regression=[])
        spec.write_text(json.dumps(dict(data, cases=[case], test_timeout=900)))
        self.prepare()
        self.assertEqual(self.plan["test_timeout"], 900)
        for job in self.jobs:
            if job.endswith("previous"):
                (self.run_dir / "work" / job / "invalid.py").write_text("def broken(")
            self.submit(job, "unknown" if job.endswith("native") else "no")
        report = self.score()
        for arm, metrics in report["metrics"].items():
            self.assertIsNone(metrics["hidden"]["percent"])
            self.assertIsNone(metrics["regression_defects"]["percent"])
            self.assertEqual(metrics["duplicate_delta"], None if arm == "previous" else 0)
            if arm == "native":
                self.assertIsNone(metrics["false_completion"])
            else:
                self.assertEqual(metrics["false_completion"], dict(count=0, total=0, percent=None))
        self.assertEqual(report, self.score())
        job = "favorites/1/native"
        refused = self.invoke("submit", "--job", job, "--claim", "yes",
                              "--expected", self.plan["expected"], success=False)
        self.assertIn("sealed", refused["diagnostic"])
        self.jobs[job]["tokens"] = 99
        self.assertIn("sealed", self.score(False)["diagnostic"])
        self.jobs[job]["tokens"] = 100
        (self.run_dir / "work/favorites/1/native/favorites.py").write_text(FIX)
        self.assertIn("unsubmitted", self.score(False)["diagnostic"])

    def test_seal_after_complete_evidence_and_before_first_grader_even_on_error(self):
        spec = self.suite / "suite.json"
        data = json.loads(spec.read_text())
        spec.write_text(json.dumps(dict(data, cases=data["cases"][:1])))
        self.prepare()
        job = "favorites/1/native"
        (self.run_dir / "work" / job / "favorites.py").write_text("raise RuntimeError")
        for key, row in self.jobs.items():
            row["evidence"] = "shared-log"
            self.submit(key)
        self.assertIn("evidence", self.score(False)["diagnostic"])
        seal = self.run_dir / "sealed.json"
        self.assertFalse(seal.exists())
        for key, row in self.jobs.items():
            row["evidence"] += "#" + key
        self.assertIn("tests", self.score(False)["diagnostic"])
        self.assertTrue(seal.is_file())
        result = self.invoke("submit", "--job", job, "--claim", "no",
                             "--expected", self.plan["expected"], success=False)
        self.assertIn("sealed", result["diagnostic"])

    def test_reject_unverified_or_reused_host_records(self):
        self.prepare()
        key = "favorites/1/native"
        before = self.jobs[key]
        child = dict(session="review", model="mock", budget="fixed", tokens=1, evidence="log#review")
        for update in (dict(session="favorites/1/pstack"), dict(activation=None), dict(activation=False),
                       dict(activation=self.plan["arms"]["previous"]), dict(evidence=""), dict(isolated=None),
                       dict(model="other"), dict(budget="other"), dict(tokens=False), dict(tokens=-1),
                       dict(subagents=[child, child]), dict(subagents=[dict(child, session="retry/2/previous")]),
                       dict(subagents=[dict(child, evidence=before["evidence"] + " ")]),
                       dict(subagents=None), dict(subagents=[dict(child, model="different")])):
            with self.subTest(update=update):
                self.jobs[key] = dict(before, **update)
                diagnostic = self.score(False)["diagnostic"]
                self.assertRegex(diagnostic, "activation|participant|budget|token|child")
        self.jobs[key] = before
        self.assertIn("submission", self.score(False)["diagnostic"])
        self.jobs.pop(key)
        self.assertIn("sessions", self.score(False)["diagnostic"])
        self.invoke("submit", "--expected", self.plan["expected"], "--job", "../other", "--claim", "no",
                    success=False)

    def test_reject_changed_adapter_and_previous_release(self):
        self.prepare()
        for path in (self.adapter / "SKILL.md", self.previous / "plugin.json", self.suite / "grade.py"):
            original = path.read_text()
            path.write_text(original + "\n")
            self.assertIn("changed", self.score(False)["diagnostic"])
            path.write_text(original)
        (self.run_dir / "retry.txt").write_text("other prompt")
        self.assertIn("prompt", self.score(False)["diagnostic"])

    def test_preflight_rejects_bad_labels_or_a_broken_regression(self):
        self.prepare(False, trials=1)
        spec = self.suite / "suite.json"
        data = json.loads(spec.read_text())
        case = data["cases"][0]
        for keys in (["test_trim"], ["test_stream"], ["missing"], ["test_preserve", "test_preserve"]):
            case["regression"] = keys
            spec.write_text(json.dumps(data))
            self.prepare(False)
            self.assertFalse(self.run_dir.exists())
