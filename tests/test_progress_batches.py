"""Drive grouped development checks from the CLI, including aborted and overlapping runs."""
from concurrent.futures import ThreadPoolExecutor
import json
import sys
import time
import unittest

import test_partial_handoff as scopes
import test_progress as fixtures
from project_cli import digest, run_script, script_path


class BatchTests(unittest.TestCase):
    def setUp(self):
        self.app = a = fixtures.ProgressTests()
        a.setUp()
        self.addCleanup(a.doCleanups)
        self.mapping = a.root / "map.json"
        self.mapping.write_text(json.dumps({"R001": ["check"], "R002": ["Suite#two"]}))
        self.plan = a.root / "plan.json"
        self.report = a.root / "junit.xml"
        self.write_report('<testcase name="check"/><testcase classname="Suite" name="two"/>')
        (a.project / "run.py").write_text("""from pathlib import Path
import sys, time
runs, report, output, action = sys.argv[1:]
with Path(runs).open("a") as stream:
    stream.write("run\\n")
if action == "wait":
    deadline = time.monotonic() + 10
    while not Path(runs + ".go").exists() and time.monotonic() < deadline:
        time.sleep(0.02)
elif action.startswith("change="):
    path = Path(action.split("=", 1)[1])
    path.write_bytes(path.read_bytes())
Path(output).write_bytes(Path(report).read_bytes())
sys.exit(int(action == "error"))
""")

    def write_report(self, cases):
        self.report.write_text(f"<testsuite>{cases}</testsuite>")

    def batch(self, *flags, env="linux", action="run", ok=True, selector=None, rev=1):
        a = self.app
        selection = ["--requirement", "R001", "--selector", selector] if selector else ["--mapping", self.mapping]
        p = run_script("dev_self_test.py", "--project", a.project, "--standalone", "--task", a.task,
                       "--revision", str(rev), "--session", "impl", "--environment", env, *selection,
                       "--snapshot", "a.py", "--snapshot", "run.py", *flags,
                       "--", sys.executable, "-B", "run.py", a.count, self.report, "{junit}", action, env=a.env)
        self.assertEqual(p.returncode == 0, ok, p.stderr or p.stdout)
        self.assertNotIn(b"Traceback", p.stderr)
        return json.loads(p.stdout) if p.stdout else {}

    def status(self):
        return self.app.call("status", self.app.task)["evidence"]

    def test_one_run_and_whole_batch_reuse(self):
        first = self.batch()
        self.assertEqual(self.app.count.read_text(), "run\n")
        self.assertFalse(first["reused"] or first["delivery_verified"] or first["scope_verified"])
        self.assertEqual(first["requirements"]["R002"]["tests"], {"Suite#two": "passed"})
        self.assertEqual({row["reference"] for row in first["requirements"].values()}, {digest(self.report)})
        self.assertEqual(self.status()["R001"]["checks"][0]["environment_sha256"], first["environment_sha256"])
        self.assertTrue(self.batch("--reuse")["reused"])
        self.assertFalse(self.batch()["reused"])
        self.assertFalse(self.batch("--force")["reused"])
        self.assertFalse(self.batch("--reuse", selector="check")["reused"])
        self.assertFalse(self.batch("--reuse")["reused"])
        self.assertEqual(len(self.app.count.read_text().splitlines()), 5)
        self.assertTrue(self.batch("--reuse")["reused"])

    def test_original_cli_preserves_failure_and_missing_until_each_is_fixed(self):
        def card():
            return self.app.call("kanban", self.app.task)["groups"][0]["cards"][0]

        self.write_report('<testcase name="check"><failure/></testcase>')
        self.batch(selector="check", ok=False)
        self.write_report('<testcase name="check"/>')
        self.batch(selector="missing", ok=False)
        self.batch(selector="check", env="other")
        evidence = self.status()["R001"]
        self.assertEqual(evidence["state"], "failed")
        self.assertEqual(card()["lane"], "blocked")
        self.assertEqual(card()["checks"], evidence["checks"])
        self.assertCountEqual([c["outcome"] for c in evidence["checks"]], ["passed", "failed", "missing"])
        self.assertEqual(len({c["environment_sha256"] for c in evidence["checks"]}), 2)
        self.batch(selector="check")
        self.assertEqual(self.status()["R001"]["state"], "incomplete")
        self.assertEqual(card()["reason"], "incomplete")
        self.write_report('<testcase name="missing"/>')
        self.batch(selector="missing")
        self.assertEqual(self.status()["R001"]["state"], "self_test_passed")
        self.assertEqual(card()["reason"], "tested")

    def test_plan_is_additive_scoped_and_private(self):
        self.plan.write_text(json.dumps({"R001": {"sensitive-label": ["check"]}, "R002": {"linux": ["Suite#two"]}}))
        self.batch("--plan", self.plan, selector="check")
        evidence = self.status()
        self.assertEqual([r["state"] for r in evidence.values()], ["incomplete", "incomplete"])
        self.assertEqual(evidence["R002"]["checks"][0]["outcome"], "planned")
        self.assertIsNone(evidence["R002"]["reference"])
        self.plan.write_text(json.dumps({"R001": {"linux": ["check"]}}))
        self.batch("--plan", self.plan)
        self.assertEqual(self.status()["R001"]["state"], "incomplete")
        self.batch(env="sensitive-label", selector="check")
        self.assertEqual(self.status()["R001"]["state"], "self_test_passed")
        database = next((self.app.root / "data").rglob("progress/state.sqlite3"))
        self.assertNotIn(b"sensitive-label", database.read_bytes())
        self.assertNotIn("sensitive-label", json.dumps(self.status()))

    def test_bad_inputs_never_launch(self):
        for invalid in ("{}", '{"R001":[]}', '{"R001":["a","a"]}', '{"R001":["a"],"R001":["b"]}',
                        '{"R001":["a"],"other":["b"]}', '{"R001":[1]}'):
            self.mapping.write_text(invalid)
            self.batch(ok=False)
        self.mapping.write_text('{"R001":["check"]}')
        self.batch("--selector", "extra", ok=False)
        self.batch("--requirement", "R002", ok=False)
        for invalid in ("{}", '{"R001":{"local":[]}}', '{"R001":[]}', '{"R003":{"local":["test"]}}'):
            self.plan.write_text(invalid)
            self.batch("--plan", self.plan, ok=False)
        self.app.call("update", self.app.task, "1", value=[
            dict(self.app.items[1], status="pending"), dict(self.app.items[0], depends_on=["R002"])])
        self.batch(rev=2, ok=False)
        self.assertFalse(self.app.count.exists())

    def test_sealed_scope_applies_to_every_mapped_or_planned_check(self):
        flow = scopes.PartialFlow()
        flow.setUp()
        self.addCleanup(flow.doCleanups)
        flow.authorize("implement", "verify")
        flow.seal()
        a = flow.app
        base = ["dev_self_test.py", "--task", a.task, "--revision", "2", "--session", "developer",
                "--handoff", a.bundle, "--handoff-sha256", digest(a.bundle), "--developer", "developer",
                "--environment", "local", "--mapping", self.mapping, "--snapshot", "search.py"]
        cmd = ["--", sys.executable, "-B", "-c", "import pathlib,sys; pathlib.Path(sys.argv[1]).touch()",
               self.app.count, "{junit}"]
        self.mapping.write_text('{"R001":["one"],"R003":["two"]}')
        a.run_tool(*base, *cmd, ok=False)
        self.mapping.write_text('{"R001":["one"]}')
        self.plan.write_text('{"R003":{"local":["two"]}}')
        a.run_tool(*base, "--plan", self.plan, *cmd, ok=False)
        self.assertFalse(self.app.count.exists())

    def test_partial_report_preserves_each_outcome_but_never_reuses_batch(self):
        self.mapping.write_text('{"R001":["check","extra"],"R002":["Suite#two"]}')
        for body, expected in [("", "missing"), ('<testcase name="extra"><skipped/></testcase>', "skipped"),
                               ('<testcase name="extra"><failure/></testcase>', "failed"),
                               ('<testcase name="extra"/><testcase name="extra"/>', "ambiguous")]:
            self.write_report('<testcase name="check"/><testcase classname="Suite" name="two"/>' + body)
            receipt = self.batch(ok=False)
            self.assertEqual(receipt["requirements"]["R001"]["tests"]["extra"], expected)
            self.assertEqual(receipt["requirements"]["R002"]["state"], "self_test_passed")
            self.assertNotEqual(self.status()["R001"]["state"], "self_test_passed")
            self.assertFalse(self.batch("--reuse", ok=False)["reused"])
        self.write_report('<testcase name="extra"/>')
        self.batch(selector="extra")
        self.assertEqual(self.status()["R001"]["state"], "self_test_passed")

    def test_suite_anomalies_never_certify_a_mapped_success(self):
        good = self.report.read_text()
        for report, action in [(good, "error"), (good.replace("<testsuite>", '<testsuite errors="1">'), "run"),
                               ("bad XML", "run"), (good.replace("</testsuite>",
                                '<testcase name="other"><skipped/></testcase></testsuite>'), "run")]:
            self.report.write_text(report)
            receipt = self.batch(action=action, ok=False)
            if 'name="other"' in report:
                self.assertEqual(receipt["unmapped"], {"other": "skipped"})
            for row in self.status().values():
                self.assertNotEqual(row["state"], "self_test_passed")

    def test_restored_inputs_and_concurrent_replacement_reject_whole_batch(self):
        self.plan.write_text('{"R002":{"linux":["Suite#two"]}}')
        for path in (self.mapping, self.plan, self.app.project / "a.py"):
            self.batch("--plan", self.plan)
            self.batch("--plan", self.plan, action="change=" + str(path), ok=False)
            self.assertTrue(all(row["state"] != "self_test_passed" for row in self.status().values()))
        count = self.app.count
        count.unlink()
        with ThreadPoolExecutor(max_workers=1) as pool:
            first = pool.submit(self.batch, action="wait", ok=False)
            try:
                deadline = time.monotonic() + 8
                while not count.exists() and not first.done() and time.monotonic() < deadline:
                    time.sleep(0.02)
                self.assertTrue(count.exists())
                self.assertTrue(all(r["state"] == "incomplete" for r in self.status().values()))
                self.batch(selector="check")
            finally:
                count.with_suffix(".go").touch()
            first.result()
        evidence = self.status()
        self.assertEqual(evidence["R001"]["state"], "self_test_passed")
        self.assertEqual(evidence["R002"]["state"], "incomplete")
        self.assertFalse(self.batch("--reuse")["reused"])

    def test_unrelated_revision_cannot_hide_a_failure_or_a_missing_environment(self):
        self.write_report('<testcase name="check"><failure/></testcase>')
        self.batch(selector="check", env="mac", ok=False)
        self.write_report('<testcase name="check"/>')
        self.plan.write_text(json.dumps({"R001": {"win": ["check"]}}))
        self.batch("--plan", self.plan, selector="check")
        self.app.call("update", self.app.task, "1", value=[dict(self.app.items[1], text="unrelated")])
        self.batch(rev=2, selector="check")
        self.assertEqual(self.status()["R001"]["state"], "failed")
        self.batch(rev=2, selector="check", env="mac")
        self.assertEqual(self.status()["R001"]["state"], "incomplete")
        self.batch(rev=2, selector="check", env="win")
        self.assertEqual(self.status()["R001"]["state"], "self_test_passed")
        self.app.call("update", self.app.task, "2", value=[dict(self.app.items[1], text="another")])
        self.batch(rev=3, selector="check")
        summary = self.status()["R001"]
        self.assertEqual(summary["state"], "stale")
        self.assertEqual(len(summary["checks"]), 3)

    def legacy_failure(self, selector, env="linux"):
        self.batch()
        with script_path():
            from project_state import update_state
            from review_io import fingerprint

            def legacy(version, state):
                data = state["data"]
                basis = next(iter(data.pop("runs").values()))
                command = [sys.executable, "-B", "run.py", str(self.app.count), str(self.report), "{junit}", "run"]
                invocation = fingerprint(["impl", env, self.app.env, "R001", command])
                data["self_tests"] = {"R001": dict(basis, selectors=[selector], invocation=invocation, state="failed")}
                return dict(state, version=version + 1, sha256=fingerprint(data))

            db = next((self.app.root / "data").rglob("progress/state.sqlite3"))
            update_state(db, "evidence", legacy)

    def test_legacy_failure_needs_a_real_rerun_of_the_original_invocation(self):
        self.legacy_failure("check")
        self.batch("--reuse", selector="check", env="another")
        self.assertEqual(self.status()["R001"]["state"], "failed")
        self.assertFalse(self.batch("--reuse", selector="check")["reused"])
        evidence = self.status()["R001"]
        self.assertEqual(evidence["state"], "self_test_passed")
        self.assertEqual(len(evidence["checks"]), 2)

    def test_legacy_rows_and_revision_boundary(self):
        self.legacy_failure("old")
        self.assertEqual(self.status()["R001"]["state"], "failed")
        self.batch()
        self.assertEqual(self.status()["R001"]["state"], "failed")
        self.app.call("update", self.app.task, "1", value=[dict(self.app.items[0], text="replacement")])
        self.assertEqual(self.status()["R001"]["state"], "stale")
        self.batch(rev=2)
        self.assertEqual(self.status()["R001"]["state"], "self_test_passed")
