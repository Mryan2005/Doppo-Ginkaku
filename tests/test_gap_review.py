"""Gap decisions belong to the current independent run, not the public result."""
import json
import os
import sys
import unittest
from unittest.mock import patch

import test_framework_verification as fixtures
import test_independent_verification as checks


class GapReviewTests(unittest.TestCase):
    def setUp(self):
        self.case = checks.IndependentVerification()
        self.case.setUp()
        self.addCleanup(self.case.doCleanups)
        self.app = self.case.app

    def test_gap_revision(self):
        app, verify = self.app, self.case.verify
        names = [f"policy-{i}.cfg" for i in range(9)]
        for name in names:
            (app.project / name).write_text("policy=4\n")
        app.collect(*(arg for file in names for arg in ("--snapshot", file)))
        blocked = verify(2)
        self.assertFalse(blocked["delivery_verified"])
        self.assertEqual(blocked["regression"]["gaps"], names)
        decisions = {name: dict(status="unrelated", reason="unused fixture", evidence=f"{name}:1")
                     for name in names[:-1]}
        args = ("--gap-review", app.root / "review.json")

        def send(code=2):
            args[1].write_text(json.dumps(dict(revision=blocked["project_context"]["revision"],
                                               basis_sha256=blocked["gap_review"]["basis_sha256"], gaps=decisions)))
            return verify(code, *args)

        self.assertEqual(set(send()["gap_review"]["unverified"]), {names[-1]})
        decisions[names[-1]] = dict(status="covered", requirement="R002", selector="missing", reason="cap verified")
        self.assertFalse(send()["delivery_verified"])
        decisions[names[-1]]["selector"] = "boundary"
        passed = send(0)
        self.assertTrue(passed["delivery_verified"])
        self.assertEqual(set(passed["gap_review"]["covered"]), {names[-1]})
        self.assertEqual(set(passed["gap_review"]["unrelated"]), set(names[:-1]))
        self.assertFalse(passed["gap_review"]["unverified"])
        receipt = args[1].read_text()
        # A change outside the project must also invalidate all old gap decisions.
        original = self.case.probe.read_bytes()
        self.case.probe.write_bytes(original + b"\n# other experiment")
        stale = verify(2, *args)
        self.assertEqual(stale["project_context"], passed["project_context"])
        self.assertNotEqual(stale["gap_review"]["basis_sha256"], passed["gap_review"]["basis_sha256"])
        self.assertEqual(set(stale["gap_review"]["unverified"]), set(names))
        self.case.probe.write_bytes(original)
        self.assertTrue(verify(0, *args)["delivery_verified"])
        args[1].write_text(receipt.replace(names[0]+":1", names[0]+":99"))
        self.assertFalse(verify(2, *args)["delivery_verified"])
        args[1].write_text(receipt)
        (app.project / names[0]).write_text("changed=4\n")
        app.junit = app.root / "current.xml"
        app.flags = ["--requirements", str(app.checklist)]
        app.collect(*(arg for file in names for arg in ("--snapshot", file)))
        stale = verify(2, *args)
        self.assertIn("revision", stale["diagnostics"][0])
        self.assertNotEqual(stale["project_context"]["revision"], blocked["project_context"]["revision"])
        counter = app.root / "counter"
        extra = app.project / "test_regression.py"
        record = f"from pathlib import Path\nwith Path({str(counter)!r}).open('a') as handle: handle.write('x')\n"
        extra.write_text(record + fixtures.RUN.replace('("large", 7, 4)', '("regression", 8, 5)'))
        blocked = verify(1)
        self.assertEqual(counter.read_text(), "x")
        result = send(1)
        self.assertEqual(counter.read_text(), "xx")
        self.assertFalse(result["delivery_verified"])
        self.assertEqual(result["test_files"][extra.name]["status"], "failed")

    def test_write_and_restore_during_probe_is_not_a_stable_rerun(self):
        self.app.collect()
        # Force the writable path. This code must execute before the fixture's sys.exit().
        (self.app.project / "untracked.bin").write_bytes(b"")
        marker = self.app.root / "probe-ran"
        probe = f"""
from pathlib import Path
p = Path('orders.py')
original = p.read_bytes()
p.write_text('def count(n): return 0')
p.write_bytes(original)
Path({str(marker)!r}).touch()
"""
        self.case.probe.write_text(probe + checks.PROBE)
        report = self.case.verify(2)
        self.assertTrue(marker.exists())
        self.assertFalse(report["delivery_verified"])
        self.assertIn("orders.py", str(report["diagnostics"]))
        self.assertEqual(report["stability"]["status"], "unverified")

    def test_relative_evidence_paths_do_not_follow_symlinks(self):
        self.app.collect()
        folder = self.app.root / "subdir"
        folder.mkdir()
        plan = self.case.plan
        self.case.plan = folder / ".." / plan.name
        self.assertTrue(self.case.verify()["delivery_verified"])
        (folder / "link").symlink_to(self.app.root)
        self.case.plan = folder / "link" / plan.name
        self.assertFalse(self.case.verify(2)["delivery_verified"])

    def test_temporarily_restoring_a_deleted_dependency_blocks_delivery(self):
        app = self.app
        (app.project / "untracked.bin").write_bytes(b"")
        app.collect("--snapshot", "retired.cfg")
        report = self.case.verify(2)
        decision = dict(status="unrelated", evidence="orders.py:1", reason="orders no longer imports old limits")
        proof = app.root / "gap.json"
        proof.write_text(json.dumps(dict(revision=report["project_context"]["revision"],
                                         basis_sha256=report["gap_review"]["basis_sha256"],
                                         gaps={"retired.cfg": decision})))
        self.assertTrue(self.case.verify(0, "--gap-review", proof)["delivery_verified"])
        self.case.probe.write_text("""from pathlib import Path
old = Path("retired.cfg")
old.write_text("cap=4")
old.unlink()
""" + checks.PROBE)
        result = self.case.verify(2)
        self.assertFalse(result["delivery_verified"])
        self.assertEqual(result["stability"]["status"], "unverified")
        self.assertIn("retired.cfg", str(result["diagnostics"]))

    def test_silent_restoration_of_verifier_and_inputs_still_blocks(self):
        self.app.collect()
        for path in (self.case.probe, self.app.checklist, self.app.mapping):
            with self.subTest(path=path):
                self.case.probe.write_text(f"""
from pathlib import Path
p = Path({str(path)!r})
original = p.read_bytes()
stamp = p.stat()
p.write_text("# rewritten")
p.write_bytes(original)
import os
os.utime(p, ns=(stamp.st_atime_ns, stamp.st_mtime_ns))
""" + checks.PROBE)
                report = self.case.verify(2)
                self.assertFalse(report["delivery_verified"])
                self.assertIn(path.name, str(report["diagnostics"]))

    def test_changed_revision_with_identical_items_blocks(self):
        app = self.app
        task = app.call("design_intake.py", "new")["task"]
        changes = [{k: v for k, v in item.items() if k != "id"} for item in app.items]
        app.call("design_intake.py", "update", task, "0", changes=changes)
        app.flags = ["--task", task]
        app.collect("--task", task)
        with patch.object(sys, "path", [str(fixtures.SCRIPTS), *sys.path]), patch.dict(os.environ, app.env):
            from design_intake import task_directory
            directory = task_directory(app.project, task)
        self.case.probe.write_text(f"""
from pathlib import Path
import json
folder = Path({str(directory)!r})
old = json.loads((folder / '000000000001.json').read_bytes())
updated = json.loads(json.dumps(old))
updated['items'][0]['text'] = 'changed cap'
for rev, checkpoint in ((2, updated), (3, old)):
    checkpoint["revision"] = rev
    (folder / f"{{rev:012}}.json").write_text(json.dumps(checkpoint))
""" + checks.PROBE)
        report = self.case.verify(2)
        self.assertFalse(report["delivery_verified"])
        self.assertIn("changed", str(report["diagnostics"]))

    def test_writable_environment_without_stable_metadata_is_blocked(self):
        with patch.object(sys, "path", [str(fixtures.SCRIPTS), *sys.path]):
            from verify_stability import stable_inputs
        self.app.collect()
        state = self.app.source.stat()
        # A platform that does not report a meaningful file identity.
        fake = os.stat_result((state.st_mode, 0, *state[2:]))
        original_stat = type(self.app.source).stat

        def stat(path, *args, **kwargs):
            return fake if path == self.app.source else original_stat(path, *args, **kwargs)

        report = {}
        files = {self.app.source: self.app.data["acceptance"]["snapshot"]["orders.py"]}
        with patch.object(type(self.app.source), "stat", stat):
            with self.assertRaisesRegex(ValueError, "stability"), stable_inputs(self.app.project, files, report):
                self.fail("unstable metadata cannot be verified")
        self.assertEqual(report["stability"]["status"], "unverified")

    @unittest.skipUnless(os.name == "posix" and os.geteuid() != 0, "requires ordinary POSIX file modes")
    def test_fully_described_project_uses_a_checked_read_only_copy(self):
        self.app.collect()
        self.case.probe.write_text(f"""
from pathlib import Path
import os
assert Path.cwd() != Path({str(self.app.project)!r})
assert not os.access('orders.py', os.W_OK)
""" + checks.PROBE)
        report = self.case.verify(0)
        self.assertTrue(report["delivery_verified"])
        self.assertEqual(report["stability"]["mode"], "read-only-copy")

    def test_saved_design_requires_exact_handoff_name_and_fingerprint(self):
        with patch.object(sys, "path", [str(fixtures.SCRIPTS), *sys.path]):
            from verify_gaps import review_gaps
            from argparse import Namespace
        name = "docs/design/reviewed.md"
        for label, checksum, verified in ((name, "a", True), (name, "b", False), ("other.md", "a", False)):
            with self.subTest(label=label, checksum=checksum):
                handoff = dict(design_file=label, design_sha256=checksum * 64)
                report = dict(diagnostics=[], project_context=dict(revision="current"),
                              regression=dict(gaps=[name]), snapshot={name: "a" * 64})
                review_gaps(Namespace(gap_review=None), report, handoff, {})
                self.assertEqual(report["diagnostics"] == [], verified)
        folder = "docs/requirements/task/R001/"
        wish = folder + "wish.md"
        handoff = dict(design_file=folder + "design.md", design_sha256="b" * 64, wish_files={wish: "a" * 64})
        for path, sha, verified in ((wish, "a", True), (wish, "b", False), (wish.replace("R001", "R002"), "a", False)):
            report = dict(diagnostics=[], project_context=dict(revision="current"),
                          regression=dict(gaps=[path]), snapshot={path: sha * 64})
            review_gaps(Namespace(gap_review=None), report, handoff, {})
            self.assertEqual(report["diagnostics"] == [], verified)
