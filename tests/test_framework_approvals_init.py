"""Exercise the packaged initializer in disposable consumer projects, without GitHub."""
import json
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

import yaml

ROOT = Path(__file__).resolve().parents[1]
PLUGIN = ROOT / "plugins/software-development-framework"
SCRIPTS = PLUGIN / "skills/software-development-framework/scripts"
sys.path.insert(0, str(SCRIPTS))
from approvals import POLICY, WORKFLOW
from approvals.policy import policy


class ApprovalSetup(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name) / "consumer"
        self.root.mkdir()

    def init(self, *args, project=None, suite="", error=False):
        result = subprocess.run([sys.executable, "-B", SCRIPTS / "init_approvals.py",
                                 "--project", project or self.root, *args],
                                input=suite, text=True, capture_output=True, cwd=self.root.parent)
        if error:
            self.assertNotEqual(result.returncode, 0)
            return result.stderr
        self.assertEqual(result.returncode, 0, result.stderr)
        return json.loads(result.stdout)

    def test_distributor_only_ships_templates(self):
        for root in (ROOT, PLUGIN):
            self.assertFalse((root / POLICY).exists())
            self.assertFalse((root / WORKFLOW).exists())
            self.assertIn("插件自身", self.init("--mode", "team", "--no-save", project=root, error=True))

    def test_mode_required_preview_and_later_custom_test_setup(self):
        self.init(error=True)
        self.assertFalse((self.root / ".github").exists())
        plan = self.init("--mode", "personal", "--no-save")
        self.assertEqual(plan["preview"], [POLICY])
        self.assertFalse((self.root / ".github").exists())
        result = self.init("--mode", "personal")
        self.assertTrue(result["needs_test_suite"])
        self.assertFalse((self.root / WORKFLOW).exists())
        config = self.root / POLICY
        self.assertEqual(policy(config.read_bytes())["mode"], "personal")
        config.write_text("version: 1\nmode: personal\ntimeout_minutes: 12\n")
        suite = 'make test\n./ci/count-tests >> "$GITHUB_OUTPUT"\n'
        result = self.init("--mode", "personal", "--suite-stdin", suite=suite)
        self.assertEqual(result["created"], [WORKFLOW])
        self.assertEqual(result["preserved"], [POLICY])
        self.assertEqual(policy(config.read_bytes())["timeout_minutes"], 12)
        workflow = self.root / WORKFLOW
        self.assertEqual(yaml.safe_load(workflow.read_text())["jobs"]["tests"]["steps"][-1]["run"], suite)
        workflow.write_text("name: My custom workflow\n")
        self.assertEqual(self.init("--mode", "personal")["created"], [])
        self.init("--mode", "team", error=True)
        self.assertEqual(workflow.read_text(), "name: My custom workflow\n")
        self.assertEqual(policy(config.read_bytes())["mode"], "personal")

    def test_invalid_inputs_and_linked_destinations_do_not_install(self):
        self.init("--mode", "team", "--unittest", error=True)
        self.init("--mode", "team", "--suite-stdin", suite="exit 0", error=True)
        self.assertFalse((self.root / ".github").exists())
        (self.root / ".github").mkdir()
        (self.root / ".github/workflows").symlink_to(self.root.parent)
        self.init("--mode", "team", error=True)
        self.assertFalse((self.root / POLICY).exists())
        self.assertFalse((self.root.parent / "framework-tests.yml").exists())

    def test_generated_workflow_runs_real_tests_and_rejects_empty_or_partial_results(self):
        (self.root / "tests").mkdir()
        args = ("--mode", "team", "--unittest")
        self.assertEqual(self.init(*args, "--no-save")["preview"], [POLICY, WORKFLOW])
        self.assertFalse((self.root / ".github").exists())
        self.assertEqual(self.init(*args)["created"], [POLICY, WORKFLOW])
        self.assertEqual(policy((self.root / POLICY).read_bytes())["mode"], "team")
        doc = yaml.load((self.root / WORKFLOW).read_text(), Loader=yaml.BaseLoader)
        self.assertEqual(set(doc["on"]["workflow_dispatch"]["inputs"]), {"pr", "head"})
        self.assertEqual(doc["permissions"], {"contents": "read"})
        steps = doc["jobs"]["tests"]["steps"]
        self.assertEqual(steps[1]["with"]["persist-credentials"], "false")
        run = steps[-1]["run"]
        report = doc["jobs"]["report"]["steps"][0]["run"]
        output = self.root / "test-output"
        for action, counts, ok in (("", "0/0", False), ("pass", "1/1", True),
                                   ("self.fail()", "0/1", False), ("self.skipTest('skip')", "0/1", False)):
            if action:
                (self.root / "tests/test_example.py").write_text(
                    f"import unittest\nclass Test(unittest.TestCase):\n    def test_one(self): {action}\n")
            output.write_text("")
            suite = subprocess.run(["bash", "-eo", "pipefail", "-c", run], cwd=self.root, capture_output=True,
                                   env=dict(os.environ, GITHUB_OUTPUT=str(output)))
            self.assertEqual(suite.returncode == 0, ok, suite.stderr)
            self.assertEqual(output.read_text().strip(), "counts=" + counts)
        for status, counts, ok in (("success", "2/2", True), ("failure", "2/2", False),
                                   ("success", "0/0", False), ("success", "1/2", False), ("success", "", False)):
            checked = subprocess.run(["bash", "-e", "-c", report], cwd=self.root, capture_output=True,
                                     env=dict(os.environ, RESULT=status, COUNTS=counts))
            self.assertEqual(checked.returncode == 0, ok, checked.stderr)
