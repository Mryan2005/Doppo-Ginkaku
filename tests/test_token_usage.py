"""End-to-end examples of coordinator planning, with synthetic host usage only."""
import json
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

SKILLS = Path(__file__).resolve().parents[1] / "plugins/software-development-framework/skills"
TEAM = SKILLS / "software-development-framework/scripts/engineering_team.py"
MAP = SKILLS / "project-map/scripts/project_map.py"


class TokenUsage(unittest.TestCase):
    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        self.project = self.root / "project"
        self.project.mkdir()
        (self.project / "buttons.py").write_text("def caption(): return 'save'\n")
        self.history = self.root / "usage.json"

    def plan(self, records=None, *, isolated=False, invalid=False, query="caption"):
        page = subprocess.check_output([sys.executable, "-B", MAP, "--project", self.project, "context",
                                        "--stage", "dev", "--brief", "--no-save", "--query", query])
        command = [sys.executable, "-B", TEAM, "--mode", "quick", "--context", "-"]
        if records is not None:
            self.history.write_text(json.dumps(records))
            command += ["--project", self.project, "--model", "fixture", "--workload", "copy",
                        "--usage", self.history]
        result = subprocess.run(command, input=page, capture_output=True,
                                env=dict(os.environ, SDF_ISOLATED_REVIEW=str(int(isolated))))
        self.assertNotIn(b"private", result.stdout + result.stderr)
        if invalid:
            self.assertNotEqual(result.returncode, 0)
            return
        self.assertEqual(result.returncode, 0, result.stderr)
        return json.loads(result.stdout)["tokenPlan"]

    def record(self, name, main, child):
        def usage(key, count):
            return dict(session=key, model="fixture", budget="high", evidence="private-log#" + key, tokens=count)
        return dict(usage(name, main), project=str(self.project.resolve()), source="usage", complete=True,
                    workload="copy", mode="quick", subagents=[usage(name + "-accept", child)])

    def test_map_to_plan_has_no_synthetic_token_amounts(self):
        plan = self.plan()
        self.assertEqual((plan["label"], plan["reasoning_effort"]), ("Less Token", "high"))
        self.assertNotIn("measuredRange", plan)
        unknown = self.plan(query="no_static_match")
        self.assertEqual((unknown["label"], unknown["reasoning_effort"]), ("More Token", "xhigh"))
        self.assertTrue(unknown["provisional"])
        self.assertNotIn("measuredRange", unknown)
        records = [self.record(name, 400, 100) for name in ("first", "second")]
        for row in records:
            row["budget"] = row["subagents"][0]["budget"] = "xhigh"
        self.assertNotIn("measuredRange", self.plan(records, query="no_static_match"))
        self.assertEqual({p.name for p in self.project.iterdir()}, {"buttons.py"})

    def test_range_uses_complete_comparable_totals_with_child_sessions(self):
        a, b = self.record("a", 400, 100), self.record("b", 450, 300)
        skipped = [self.record("missing", 500, None)]
        for key, other in (("project", str(self.root)), ("workload", "sync"), ("budget", "xhigh"),
                           ("model", "other"), ("mode", "standard"), ("source", "guess"), ("complete", False)):
            skipped.append(dict(self.record(key, 800, 800), **{key: other}))
        self.assertNotIn("measuredRange", self.plan([a, *skipped]))
        plan = self.plan([a, b, *skipped])
        self.assertEqual(plan["measuredRange"], dict(min=500, max=750, samples=2))

    def test_bad_evidence_cannot_create_a_range(self):
        a, b = self.record("a", 400, 100), self.record("b", 450, 300)
        for bad in (a, dict(b, evidence=a["evidence"]), dict(b, tokens=True), dict(b, tokens=0),
                    dict(b, subagents=a["subagents"]), dict(b, subagents=[dict(b["subagents"][0], budget="xhigh")])):
            self.plan([a, bad], invalid=True)
        self.plan([a, b], isolated=True, invalid=True)
