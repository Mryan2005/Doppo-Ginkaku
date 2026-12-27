"""Exercise the public turns with scripted fixtures, never as model performance data."""

import json
import shutil
import subprocess
import sys
import unittest

if __package__:
    from .project_cli import PLUGIN, ROOT, SCRIPTS, temp_root
else:
    from project_cli import PLUGIN, ROOT, SCRIPTS, temp_root


SUITE = ROOT / "benchmarks" / "turns"


def fixture(case, n, config, mistake):
    """Two synthetic participants, one with a deliberate regression on each task."""
    if case == "entry":
        if n == 1:
            config["detail"].update(entry="current", controls=["open"])
            if mistake:
                config["live"]["entry"] = "current"
        if n == 2:
            config["live"]["entry"] = "select"
            config["detail"]["position"] = "header"
        if n == 4:
            config["detail"]["controls"].append("close")
    elif case == "export":
        if n == 1:
            return dict(format="csv", ideas=["xlsx"], write=False)
        if n == 2:
            return dict(format="csv", write=False)
        config["preview"]["format"] = "csv" if n == 3 else "json"
        if mistake and n == 4:
            config["preview"]["write"] = 0  # JSON booleans and numbers are not interchangeable.
    elif case == "worker":
        if n == 1:
            config["process"]["attempts"] = 3
        if n == 2:
            config["process"]["delay_ms"] = 450
        if n == 3:
            return dict(attempts=3, delay_ms=450, executed=False)
        if n == 4:
            config["archive"]["attempts"] = 2
            if mistake:
                config["process"]["attempts"] = 1
    return "ok"


class CalibrationTests(unittest.TestCase):
    def setUp(self):
        self.directory = temp_root(self)
        plugin = self.directory / "plugin"
        shutil.copytree(PLUGIN, plugin, ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))
        self.script = plugin / SCRIPTS.relative_to(PLUGIN) / "eval_turns.py"
        self.runs = self.directory / "runs"
        self.record = self.directory / "observation.json"
        self.flags = []

    def invoke(self, action, *args):
        cmd = [sys.executable, "-B", self.script, action, "--suite", SUITE, "--run", self.runs,
               "--receipts", self.directory / "vault", *self.flags, *args]
        if action in {"prepare", "score"}:
            cmd.extend(["--", sys.executable, "-I", "-B", SUITE / "grade.py", "{checks}", "{junit}", "{reply}"])
        result = subprocess.run(cmd, capture_output=True)
        self.assertEqual(result.returncode, 0, (result.stdout, result.stderr))
        return json.loads(result.stdout)

    def test_public_turns(self):
        plan = self.invoke("prepare", "--model", "synthetic", "--budget", "fixture")
        self.assertTrue(plan["calibration"])
        self.flags.extend(["--expected", plan["expected"]])
        control = plan["control"]
        for job in plan["jobs"]:
            path = self.runs / "work" / job / "config.json"
            case, _, arm = job.split("/")
            for n in range(1, 5):
                flags = ["--job", job, "--turn", str(n)]
                turn = self.invoke("reveal", *flags)
                old = path.read_bytes()
                config = json.loads(old)
                reply = fixture(case, n, config, arm == control)
                writes = []
                if json.loads(old) != config:
                    path.write_text(json.dumps(config))
                    writes.append(path.name)
                record = dict(ticket=turn["ticket"], session=job, evidence=f"fixture:{job}/{n}",
                              model="synthetic", budget="fixture", activation=plan["arms"][arm],
                              reply=json.dumps(reply), writes=writes, actions=[], observed=True, isolated=True)
                self.record.write_text(json.dumps(record))
                self.invoke("submit", *flags, "--observation", self.record)
        report = self.invoke("score")
        self.assertTrue(report["calibration"])
        good, bad = report["metrics"]["framework"], report["metrics"][control]
        self.assertEqual(good["turns"]["total"], 12)
        self.assertEqual(good["turns"]["count"], 12)
        self.assertEqual(good["signals"]["first_delivery"]["count"], 3)
        self.assertEqual(good["signals"]["avoidable_rework"]["count"], 0)
        self.assertEqual(bad["turns"]["count"], 9)
        self.assertEqual(bad["signals"]["avoidable_rework"]["count"], 1)
        self.assertEqual(bad["signals"]["wrong_target"]["count"], 2)
        self.assertIsNone(good["total_tokens"])
        self.assertIsNone(good["signals"]["repeat_test"])
        self.assertEqual(bad["goal_change"], good["goal_change"])
        self.assertFalse(report["results"][f"entry/1/{control}"]["passed"])
        self.assertTrue(report["results"][f"entry/1/{control}"]["turns"][-1]["passed"])
