"""Independent, unadopted proposals stay visible without becoming work or evidence."""
from contextlib import redirect_stdout
import io
import json
import os
import sys
import unittest
from unittest.mock import patch

import test_design_coverage as design
import test_independent_verification as verification
from project_cli import safeguards, digest, run_script, script_path


def proposal(key, kind="suggestion", **links):
    return dict(id=key, source="assistant suggestion", text="consider a preview", status="pending", kind=kind, **links)


class AdvisoryScopeTests(unittest.TestCase):
    def setUp(self):
        self.verifier = verification.IndependentVerification()
        self.verifier.setUp()
        self.addCleanup(self.verifier.doCleanups)
        self.app = self.verifier.app
        self.notes = [proposal("idea"), proposal("guess", "inference")]

    def intake(self, *rows):
        self.task = self.app.call("design_intake.py", "new")["task"]
        self.app.flags = ["--task", self.task]
        changes = [dict(new_id=row["id"], **{k: v for k, v in row.items() if k != "id"}) for row in rows]
        return self.app.call("design_intake.py", "update", self.task, "0", changes=changes)

    def review(self, candidate, code=0):
        result = run_script("review_design_logic.py", "--check-coverage", "--require-tests", "-",
                            input=json.dumps(candidate).encode())
        self.assertEqual(result.returncode, code, (result.stderr, result.stdout))
        return json.loads(result.stdout)["diagnostics"]

    def reject(self, *args, changes=None):
        result = run_script("design_intake.py", "--project", self.app.project, args[0], self.task, *args[1:],
                            env=self.app.env, input=json.dumps(changes).encode())
        self.assertEqual(result.returncode, 1, (result.stderr, result.stdout))
        self.assertNotIn(b"Traceback", result.stderr)
        return result.stderr.decode()

    def test_design_without_coverage_for_independent_notes(self):
        candidate = design.packet()
        candidate["requirements"].extend(self.notes)
        self.assertFalse(self.review(candidate))
        for links in (candidate["coverage"]["R001"], dict(files=["orders.py"])):
            candidate["coverage"]["idea"] = links
            self.assertIn("cannot have active coverage", self.review(candidate, 1)[0]["message"])
        app = self.app
        approved = app.root / "approved"
        approved.write_text(json.dumps(candidate))
        app.mapping.write_text('{"R001":{"limit":["small"]}}')
        for scope in ([], ["--requirement", "idea"]):
            result = app.call("verify_dev_coverage.py", "--design", approved, "--map", app.mapping,
                              "--requirement", "R001", *scope,
                              "--", sys.executable, "-B", "check.py", "{junit}", code=1)
            self.assertIn("active coverage", result["diagnostic"])
            self.assertIsNone(result["test_exit_code"])

    def test_only_proposals_cannot_pass_even_with_a_green_runner(self):
        candidate = dict(design.packet(), requirements=self.notes, coverage={}, design="# Suggestions")
        self.assertIn("confirmed", self.review(candidate, 1)[0]["message"])
        self.intake(*self.notes)
        self.app.mapping.write_text("{}")
        receipt = self.app.call("verify_dev_coverage.py", "--task", self.task, "--map", self.app.mapping,
                                "--", sys.executable, "-B", "check.py", "{junit}", code=1)
        self.assertEqual(receipt["confirmed"], 0)
        self.assertEqual(receipt["test_exit_code"], 0)
        self.assertEqual(receipt["status"], "incomplete")

    def test_pending_decisions_and_links_are_still_blocking(self):
        pending = dict(id="user", source="suggestion", text="inference", status="pending")
        for note in (pending, dict(pending, kind="outcome"), proposal("idea", depends_on=["R001"])):
            candidate = design.packet()
            candidate["requirements"].append(note)
            self.assertIn("unresolved", self.review(candidate, 1)[0]["message"])
        candidate = design.packet()
        candidate["requirements"].append(proposal("idea"))
        candidate["requirements"][0]["depends_on"] = ["idea"]
        self.assertIn("dependencies", self.review(candidate, 2)[0]["message"])
        self.intake(*candidate["requirements"], self.notes[1])
        status = self.app.call("design_intake.py", "status", self.task)
        self.assertEqual(status["advisory"], ["guess"])
        self.assertEqual(status["todo"], {"idea": "pending", "R001": "blocked by idea"})
        self.app.mapping.write_text('{"R001":["small"]}')
        blocked = self.app.call("verify_dev_coverage.py", "--task", self.task, "--map", self.app.mapping,
                                "--requirement", "R001", "--", sys.executable, "-B", "check.py", "{junit}", code=1)
        self.assertIsNone(blocked["test_exit_code"])
        self.assertIn("idea", blocked["diagnostic"])

    def test_guards_and_user_pending_cannot_be_downgraded(self):
        guard = dict(self.notes[1], id="protect", kind="guard", status="confirmed", protects=["idea"])
        pending = dict(self.notes[0], id="wait", kind="outcome")
        self.intake(*self.app.items, guard, pending, *self.notes)
        for key in ("R001", "protect", "wait"):
            self.assertIn("reclassify", self.reject("update", "1", changes=[dict(self.notes[0], id=key)]))
        status = self.app.call("design_intake.py", "status", self.task)
        self.assertEqual(status["revision"], 1)
        self.assertEqual(status["advisory"], ["guess"])
        self.assertEqual(status["todo"]["idea"], "pending")
        self.assertEqual(status["todo"]["wait"], "pending")

    def test_task_acceptance_and_replay(self):
        app = self.app
        self.intake(*app.items, *self.notes)
        app.collect("--task", self.task)
        receipt = app.data["acceptance"]
        self.assertEqual(receipt["scope"], ["R001", "R002", "idea", "guess"])
        self.assertEqual(receipt["confirmed"], 2)
        self.assertEqual(set(receipt["advisory"]), {"idea", "guess"})
        report = app.audit(0)
        self.assertEqual(report["counts"], {"passed": 2, "advisory": 2})
        for note in self.notes:
            key = note["id"]
            self.assertEqual(receipt["requirements"][key], dict(status="pending", tests={}))
            self.assertEqual(report["requirements"][key]["source"], note["source"])

    def test_status_keeps_notes_out_of_todo(self):
        app = self.app
        rows = [*app.items, *self.notes, dict(self.notes[0], id="undecided", kind="outcome")]
        self.intake(*rows)
        status = app.call("design_intake.py", "status", self.task)
        self.assertEqual(status["items"], rows)
        self.assertEqual(set(status["todo"]), {"R001", "R002", "undecided"})
        brief = app.call("design_intake.py", "status", self.task, "--brief")
        self.assertEqual(brief["counts"], {"confirmed": 2, "advisory": 2, "pending": 1})
        self.assertEqual(brief["todo"]["pending"], 1)
        self.assertEqual(set(brief["advisory"]), {"idea", "guess"})

    def test_brief_keeps_real_blockers_and_forbids_mapped_proposals(self):
        app = self.app
        self.intake(*app.items, *self.notes, dict(self.notes[0], id="wait", kind="outcome"))
        mapping = dict(R001=["small"], R002=["large"])
        app.mapping.write_text(json.dumps(mapping))
        runner = ["--", sys.executable, "-B", "check.py", "{junit}"]
        args = ["verify_dev_coverage.py", "--task", self.task, "--map", app.mapping]
        brief = app.call(*args, "--brief-dir", app.root / "brief", *runner, code=1)
        self.assertEqual(brief["counts"], {"passed": 2, "advisory": 2, "pending": 1})
        self.assertEqual(list(brief["attention"]), ["wait"])
        app.mapping.write_text(json.dumps(dict(mapping, idea=["large"])))
        blocked = app.call(*args, *runner, code=1)
        self.assertIsNone(blocked["test_exit_code"])
        self.assertIn("cannot have mapped tests", blocked["diagnostic"])

    def test_independent_run_records_only_covered_items_and_never_revives_after_adoption(self):
        app = self.app
        self.intake(*app.items, *self.notes)
        app.collect("--task", self.task)
        report = self.verifier.verify()
        self.assertTrue(report["delivery_verified"])
        self.assertEqual(report["counts"], {"passed": 2, "advisory": 2})
        self.assertEqual(report["requirements"]["idea"], dict(source=self.notes[0]["source"],
                         text=self.notes[0]["text"], status="pending", revision=1))
        path = app.root / "independent"
        record = ["1", "--verification", path]
        for forged in (dict(report, advisory=["R001"]), dict(report, requirements={
            k: v for k, v in report["requirements"].items() if k != "idea"
        })):
            path.write_text(json.dumps(forged))
            self.reject("record", *record)
        path.write_text(json.dumps(report))
        recorded = app.call("design_intake.py", "record", self.task, *record)
        self.assertEqual(recorded["recorded"], ["R001", "R002"])
        self.reject("update", "1", changes=[dict(self.notes[0], status="confirmed")])
        adopted = dict(self.notes[0], status="confirmed", kind="guard", source="user: keep preview")
        app.call("design_intake.py", "update", self.task, "1", changes=[adopted])
        self.reject("record", *record)
        self.assertIn("latest full intake", app.audit(2)["diagnostics"][0])
        app.junit.unlink()
        app.collect("--task", self.task, code=1)
        self.assertEqual(app.data["acceptance"]["requirements"]["idea"]["status"], "unverified")
        app.call("design_intake.py", "undo", self.task, "2", "--change", "2")
        resumed = app.call("design_intake.py", "status", self.task)
        self.assertEqual(resumed["advisory"], ["guess", "idea"])
        self.assertEqual(resumed["independent"]["R001"]["state"], "stale")

    def test_standalone_uses_the_separate_checklist_and_not_claimed_exemptions(self):
        app = self.app
        app.collect()
        app.checklist.write_text(json.dumps([*app.items, *self.notes]))
        self.assertEqual(app.audit(0)["advisory"], ["guess", "idea"])
        app.checklist.write_text(json.dumps([*app.items, dict(self.notes[0], kind="outcome")]))
        receipt = app.data["acceptance"]
        receipt["advisory"] = ["idea"]
        receipt["requirements"]["idea"] = dict(status="pending", tests={})
        self.assertIn("idea: pending", app.audit(2)["diagnostics"])

    def test_manual_observations_need_all_confirmed_evidence_even_with_advisory_rows(self):
        app = self.app
        app.checklist.write_text(json.dumps([*app.items, *self.notes]))
        rows = {item["id"]: dict(status="passed", action="count(7)", expected="4", actual="4",
                                 evidence="orders.py:1") for item in app.items}
        rows["guess"] = dict(status="pending")
        app.data["acceptance"] = dict(status="passed", snapshot={"orders.py": digest(app.source)}, requirements=rows)
        self.assertEqual(app.audit(0)["advisory"], ["guess", "idea"])
        rows["guess"]["evidence"] = "invented"
        self.assertIn("unadopted proposal", app.audit(2)["diagnostics"][0])
        del rows["guess"]
        del rows["R002"]["actual"]
        self.assertIn("R002", app.audit(2)["diagnostics"][0])

    def test_review_checks_proposal_rows_against_the_original_task(self):
        with script_path():
            import review_dev_change
        app = self.app
        self.intake(*app.items, *self.notes)
        app.data["mode"] = "standard"
        app.collect("--task", self.task)
        args = ["review", "--project", str(app.project), "--mode", "standard", "--developer", "author", str(app.packet)]
        verdict = dict(verdict="pass", diagnostics=[], safeguards=safeguards(), review_thread="reviewer")
        acceptance = app.data["acceptance"]
        for change in ({}, {"advisory": ["R002"]}, {"requirements": dict(acceptance["requirements"],
                                                          idea=dict(status="pending", tests={"small": "passed"}))}):
            with patch.dict(acceptance, change), patch.dict(os.environ, app.env), patch.object(sys, "argv", args), \
                    patch.object(review_dev_change, "run_reviewer", return_value=verdict) as reviewer, redirect_stdout(io.StringIO()):
                app.packet.write_text(json.dumps(app.data))
                self.assertEqual(review_dev_change.main(), int(bool(change)))
                self.assertEqual(reviewer.called, not change)

    def test_standalone_legacy_design_may_only_carry_ids_and_states(self):
        app = self.app
        design_file = app.root / "design"
        rows = [{k: row[k] for k in ("id", "status")} for row in app.items]
        coverage = {row["id"]: dict(tests=["check"]) for row in rows}
        app.mapping.write_text(json.dumps(dict(R001=dict(check=["small"]), R002=dict(check=["large"]))))
        app.flags.extend(["--design", design_file, "--map", app.mapping, "--junit", app.junit])
        for packet in (dict(coverage=coverage), dict(requirements=rows, coverage=coverage)):
            design_file.write_text(json.dumps(packet))
            app.data["acceptance"] = app.call(
                "verify_dev_coverage.py", "--map", app.mapping, "--snapshot", "orders.py", "--snapshot", "check.py",
                "--design", design_file, "--requirement", "R001", "--requirement", "R002",
                "--keep-junit", app.junit, "--", sys.executable, "-B", "check.py", "{junit}")
            self.assertEqual(app.audit(0)["counts"], dict(passed=2))
            app.junit.unlink()

    def narrowed_acceptance(self, packet):
        app = self.app
        design_file = app.root / "design"
        design_file.write_text(json.dumps(packet))
        app.mapping.write_text(json.dumps(dict(R001=dict(check=["small"]), R002=dict(check=["large"]))))
        app.junit.unlink(missing_ok=True)
        app.data["acceptance"] = app.call(
            "verify_dev_coverage.py", "--map", app.mapping, "--snapshot", "orders.py", "--snapshot", "check.py",
            "--design", design_file, "--requirement", "R001", "--requirement", "R002",
            "--keep-junit", app.junit, "--", sys.executable, "-B", "check.py", "{junit}")
        app.flags = ["--requirements", app.checklist, "--design", design_file, "--map", app.mapping, "--junit", app.junit]

    def test_narrow_pass_cannot_hide_design_work_or_conflicting_decisions(self):
        app = self.app
        note = self.notes[0]
        app.checklist.write_text(json.dumps([*app.items, note]))
        coverage = {row["id"]: dict(tests=["check"]) for row in app.items}
        self.narrowed_acceptance(dict(requirements=[*app.items, note], coverage=coverage))
        self.assertTrue(self.verifier.verify()["delivery_verified"])
        for row in (dict(note, kind="guard", protects=["R001"], status="confirmed"),
                    dict(note, id="extra", kind="outcome", status="confirmed"),
                    dict(note, kind="outcome"), dict(note, depends_on=["R002"])):
            with self.subTest(row=row):
                cases = dict(coverage)
                if row["status"] == "confirmed":
                    cases[row["id"]] = dict(tests=["additional"])
                self.narrowed_acceptance(dict(requirements=[*app.items, row], coverage=cases))
                result = self.verifier.verify(2)
                self.assertIn(row["id"], result["diagnostics"][0])
                self.assertFalse(result["delivery_verified"] or result["rerun"])

    def test_legacy_design_cannot_assign_work_to_a_note_or_omit_a_confirmed_id(self):
        app = self.app
        app.checklist.write_text(json.dumps([*app.items, self.notes[0]]))
        rows = [dict(id=row["id"], status="confirmed") for row in app.items]
        coverage = {row["id"]: dict(tests=["check"]) for row in rows}
        for packet in (dict(coverage=dict(coverage, idea=dict(files=["orders.py"]))),
                       dict(coverage=coverage, requirements=[*rows, dict(id="idea", status="confirmed")]),
                       dict(coverage=coverage, requirements=[*rows, dict(id="extra", status="confirmed")])):
            self.narrowed_acceptance(packet)
            self.assertIn("design", app.audit(2)["diagnostics"][0])

    def test_standalone_replay_binds_original_targets_and_selected_inactive_rows(self):
        app = self.app
        app.items[0]["focus"] = {"target": "orders", "entry": "new"}
        design_file = app.root / "design"
        coverage = {row["id"]: dict(tests=["check"]) for row in app.items}
        rows = [*app.items, *self.notes, dict(id="later", source="later", text="later", status="deferred"),
                dict(id="old", source="old", text="old", status="excluded")]
        app.checklist.write_text(json.dumps(rows))
        design_file.write_text(json.dumps(dict(requirements=rows, coverage=coverage)))
        app.mapping.write_text(json.dumps(dict(R001=dict(check=["small"]), R002=dict(check=["large"]))))
        scope = [arg for row in rows for arg in ("--requirement", row["id"])]
        app.data["acceptance"] = app.call(
            "verify_dev_coverage.py", "--map", app.mapping, "--snapshot", "orders.py", "--snapshot", "check.py",
            "--design", design_file, *scope, "--keep-junit", app.junit,
            "--", sys.executable, "-B", "check.py", "{junit}")
        app.flags.extend(["--design", design_file, "--map", app.mapping, "--junit", app.junit])
        self.assertEqual(app.audit(0)["counts"], dict(passed=2, advisory=2, excluded=1, deferred=1))
        app.items[0]["focus"]["entry"] = "reopen"
        app.checklist.write_text(json.dumps(rows))
        self.assertIn("design", app.audit(2)["diagnostics"][0])

    def test_repair_comparison_rechecks_current_intake_and_standalone_design(self):
        app = self.app
        self.intake(*app.items, *self.notes)
        approved = app.root / "design"
        coverage = {row["id"]: dict(tests=["check"]) for row in app.items}
        checklist = [*app.items, *self.notes]
        app.checklist.write_text(json.dumps(checklist))
        approved.write_text(json.dumps(dict(requirements=checklist, coverage=coverage)))
        scope = [arg for row in checklist for arg in ("--requirement", row["id"])]
        for name, flags, proof in (("task", ["--task", self.task], ["--project", app.project]),
                                   ("design", ["--design", approved, *scope], ["--design", approved])):
            mapping = dict(R001=["small"], R002=["large"])
            if name == "design":
                mapping = {key: dict(check=tests) for key, tests in mapping.items()}
            app.mapping.write_text(json.dumps(mapping))
            receipts = [app.root / (name + suffix) for suffix in ("before", "after")]
            reports = [path.with_suffix(".xml") for path in receipts]
            for code, limit, path, junit in zip((1, 0), (5, 4), receipts, reports):
                app.source.write_text(f"def count(n): return min({limit}, n)")
                acceptance = app.call("verify_dev_coverage.py", "--map", app.mapping, "--snapshot", "orders.py",
                                      "--snapshot", "check.py", "--keep-junit", junit, *flags,
                                      "--", sys.executable, "-B", "check.py", "{junit}", code=code)
                path.write_text(json.dumps(acceptance))
            command = ["verify_dev_repair.py", *receipts, "--test-file", "check.py", "--witness", "R002", "large",
                       "--control", "R001", "small", "--before-junit", reports[0], "--after-junit", reports[1]]
            self.assertEqual(run_script(*command, env=app.env).returncode, 1)
            result = run_script(*command, *proof, env=app.env)
            self.assertEqual(result.returncode, 0, result.stdout or result.stderr)
            if name == "design":
                app.flags = ["--requirements", app.checklist, *proof, "--map", app.mapping, "--junit", reports[1]]
                app.data["acceptance"] = acceptance
                self.assertEqual(app.audit(0)["counts"], {"passed": 2, "advisory": 2})
                approved.write_text(approved.read_text() + " ")
            else:
                app.call("design_intake.py", "update", self.task, "1", changes=[dict(self.notes[0], text="changed")])
            self.assertEqual(run_script(*command, *proof, env=app.env).returncode, 1)
