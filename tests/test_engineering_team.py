import json
import os
import sys
import unittest
from unittest.mock import patch

if __package__:
    from .project_cli import ProjectCliTests, SCRIPTS
else:
    from project_cli import ProjectCliTests, SCRIPTS

try:
    import tomllib
except ModuleNotFoundError:
    import tomli as tomllib

with patch.object(sys, "path", [str(SCRIPTS), *sys.path]):
    from dev_handoff import MODES, REVIEW_MODES
    from engineering_team import GROUPS, PROFILES, check_sessions, schedule


class TeamRouting(unittest.TestCase):
    def test_mode_contracts_and_role_isolation(self):
        self.assertEqual(tuple(GROUPS), MODES)
        self.assertEqual(REVIEW_MODES, ("standard", "rigorous"))
        self.assertEqual(GROUPS["quick"], [("development",), ("acceptance",)])
        self.assertEqual(GROUPS["standard"], [("coordination", "requirements", "architecture", "design"),
                                              ("development",), ("review",), ("acceptance",)])
        self.assertCountEqual(GROUPS["rigorous"], [(role,) for role in PROFILES])
        profiles = {p.stem for p in (SCRIPTS.parent / "agents").glob("*.toml")} - {"isolation"}
        self.assertCountEqual(PROFILES.values(), profiles)

    def test_every_role_resolves_and_the_developer_cannot_accept(self):
        for mode in GROUPS:
            roles = schedule(mode)
            sessions = {role: f"worker-{i}" for i, group in enumerate(roles) for role in group}
            for group in roles:
                for path in group.values():
                    data = tomllib.loads((SCRIPTS.parent / path).read_text())
                    self.assertTrue(data["developer_instructions"].strip())
            self.assertEqual(check_sessions(mode, sessions), len(roles))
            with self.assertRaisesRegex(ValueError, "separate"):
                check_sessions(mode, dict(sessions, acceptance=sessions["development"]))
            with self.assertRaises(ValueError):
                check_sessions(mode, {"development": "worker-0"})

    def test_rigorous_handoff_and_verifier_roles_bound_without_self_certification(self):
        sessions = {key: key + "-id" for group in schedule("rigorous") for key in group}
        report = dict(verification="independent", mode="rigorous", developer=sessions["development"],
                      verifier=sessions["acceptance"], test_author=sessions["testing"],
                      design_sessions={role: sessions[role] for role in ("design", "syntax", "logic")},
                      reviews=dict(requirements=sessions["review"], code=sessions["code_review"]))
        self.assertEqual(check_sessions("rigorous", sessions, report), len(sessions))
        for fields in (dict(verification="replay"), dict(test_author="somebody"), dict(design_sessions={}),
                       dict(developer=sessions["review"]), dict(reviews={}), dict(verifier="nobody")):
            with self.subTest(fields=fields), self.assertRaises(ValueError):
                check_sessions("rigorous", sessions, {**report, **fields})


class TokenRouting(ProjectCliTests):
    def route(self, mode, *args, **options):
        output = self.invoke("engineering_team.py", "--mode", mode, *args, **options)
        if output:
            return json.loads(output)

    def test_effort_never_changes_group_isolation_or_enables_parallelism(self):
        for mode, groups in GROUPS.items():
            legacy = dict(mode=mode, groups=schedule(mode))
            self.assertEqual(self.route(mode), legacy)
            for load, label, effort, batching in (("less", "Less Token", "high", "single_pass"),
                                                 ("more", "More Token", "xhigh", "same_session_batches")):
                result = self.route(mode, "--token-load", load)
                plan = result.pop("tokenPlan")
                tests = result.pop("testPlan")
                policy = "full" if mode == "rigorous" else ("direct" if load == "less" else "via-caller")
                self.assertEqual(tests["policy"], policy)
                self.assertEqual(tests["scripts"], {"defaultNewFiles": 0})
                self.assertFalse(tests["complete"])
                self.assertEqual(tests["selected"], [])
                self.assertEqual(tests["deferred"], [])
                self.assertEqual(result, legacy)
                steps = [[dict(role=role, group=i, action="start" if role == group[0] else "reuse")]
                         for i, group in enumerate(groups, 1) for role in group]
                self.assertEqual(plan, dict(label=label, reasoning_effort=effort, provisional=False,
                                            batching=batching, steps=steps))

    def change_context(self, *args, stage="dev"):
        project = self.project.parent / "mapped"
        project.mkdir(exist_ok=True)
        for path, source in (("core.py", "raise AssertionError('never execute project code')"),
                             ("service.py", "import core"), ("api.py", "import service"),
                             ("test_z.py", "import core"), ("test_b.py", "import service")):
            (project / path).write_text(source)
        tool = SCRIPTS.parents[1] / "project-map/scripts/project_map.py"
        return self.invoke_json(tool, "context", "--stage", stage, "--no-save", *args, project=project)

    def test_dev_dependencies_keep_changed_direct_and_explicit_tests_in_both_modes(self):
        args = ("--change", "core.py")
        low = self.change_context(*args)
        path = self.project.parent / "context.json"
        path.write_text(json.dumps(low))
        plan = self.route("quick", "--context", path)["testPlan"]
        self.assertEqual(plan["policy"], "direct")
        self.assertTrue(plan["complete"])
        self.assertEqual(plan["selected"], ["test_z.py"])
        self.assertEqual(plan["scripts"]["inspectFirst"], "test_z.py")
        self.assertEqual(plan["afterBatch"], [])
        self.assertEqual(plan["deferred"], ["test_b.py"])
        self.assertTrue(plan["reason"])
        project = self.project.parent / "mapped"
        (project / "test_a.py").write_text("import api")
        (project / "test_edited.py").write_text("pass")
        args += ("--change", "test_edited.py")
        high = self.change_context(*args)
        verify = self.change_context(*args, stage="verify")
        self.assertNotIn("devTestScope", verify)
        self.assertEqual(high["regression"], verify["regression"])
        self.assertEqual(high["regression"]["tests"], ["test_a.py", "test_b.py", "test_edited.py", "test_z.py"])
        data = json.dumps(high)
        plan = self.route("standard", "--context", "-", content=data)["testPlan"]
        self.assertEqual(plan["policy"], "via-caller")
        self.assertTrue(plan["complete"])
        self.assertEqual(plan["selected"], ["test_b.py", "test_edited.py", "test_z.py"])
        self.assertEqual(plan["afterBatch"], ["test_b.py"])
        self.assertEqual(plan["deferred"], ["test_a.py"])
        early = self.route("standard", "--context", "-", "--required-test", "test_b.py", content=data)["testPlan"]
        self.assertEqual(early["afterBatch"], [])
        self.assertEqual(early["selected"], plan["selected"])
        required = ("--required-test", "test_a.py", "--required-test", "checks/public.js")
        pinned = self.route("standard", "--context", "-", *required, content=data)["testPlan"]
        self.assertEqual(pinned["selected"], ["checks/public.js", *high["regression"]["tests"]])
        self.assertEqual(pinned["deferred"], [])
        self.route("quick", "--token-load", "less", "--required-test", "../outside.py", error="relative")

    def test_shared_suite_is_an_edit_hint_not_a_filter(self):
        brief = self.change_context("--query", "core.py", "--brief")
        quick = self.route("quick", "--context", "-", content=json.dumps(brief))["testPlan"]
        self.assertEqual(quick["scripts"], {"defaultNewFiles": 0})
        self.assertFalse(quick["complete"])
        changes = ("--change", "core.py", "--change", "service.py")
        page = self.change_context(*changes)
        self.assertNotIn("devTestReuse", page)  # separate suites
        project = self.project.parent / "mapped"
        (project / "test_shared.py").write_text("import core, service")
        shared = self.change_context(*changes)
        plan = self.route("standard", "--context", "-", content=json.dumps(shared))["testPlan"]
        self.assertEqual(plan["scripts"], {"defaultNewFiles": 0, "inspectFirst": "test_shared.py"})
        self.assertEqual(plan["selected"], ["test_b.py", "test_shared.py", "test_z.py"])
        (project / "test_other.py").write_text("import core, service")
        self.assertNotIn("devTestReuse", self.change_context(*changes))  # ambiguous
        self.assertNotIn("devTestReuse", self.change_context(*changes, stage="verify"))

    def test_only_complete_dev_context_may_defer_optional_tests(self):
        page = self.change_context("--change", "core.py")
        base = page["regression"]
        for mode, args, report in (
                ("standard", ("--full-tests",), page), ("rigorous", (), page),
                ("quick", (), dict(page, stage="verify")), ("quick", (), dict(page, scanWarnings=["unknown"])),
                ("quick", (), dict(page, tokenEstimate=dict(level="high", provisional=True))),
                ("quick", (), dict(page, regression=dict(base, gapCount=1))),
                ("quick", (), dict(page, devTestScope={"test_z.py": "direct"}))):
            with self.subTest(mode=mode, args=args, report=report):
                plan = self.route(mode, "--context", "-", *args, content=json.dumps(report))["testPlan"]
                self.assertEqual(plan["policy"], "full")
                self.assertEqual(plan["selected"], report["regression"]["tests"])
                if report["stage"] == "verify":
                    self.assertNotIn("scripts", plan)
                elif not plan["complete"]:
                    self.assertNotIn("inspectFirst", plan["scripts"])
                self.assertFalse(plan.get("afterBatch"))
                self.assertEqual(plan["deferred"], [])
                self.assertTrue(plan["reason"])
        # A directly tested file cannot hide another change with no direct test.
        (self.project.parent / "mapped/uncovered.py").write_text("pass")
        page = self.change_context("--change", "core.py", "--change", "uncovered.py")
        self.assertNotIn("devTestScope", page)
        plan = self.route("quick", "--context", "-", content=json.dumps(page))["testPlan"]
        self.assertEqual(plan["selected"], base["tests"])
        self.assertEqual(plan["deferred"], [])

    def test_legacy_repository_fallback_never_becomes_a_dev_test_list(self):
        page = self.change_context("--change", "core.py", "--change", "test_z.py")
        page["regression"].update(scope="all-python-tests", tests=["test_z.py", "test_other.py"], total=2)
        for mode, flags in (("quick", ()), ("standard", ("--full-tests",)), ("rigorous", ("--risk", "high"))):
            plan = self.route(mode, "--context", "-", *flags, "--required-test", "test_required.py",
                              content=json.dumps(page))["testPlan"]
            self.assertFalse(plan["complete"])
            self.assertEqual(plan["selected"], ["test_required.py", "test_z.py"])
            self.assertEqual(plan["scope"], "affected")
            self.assertIn("Re-export", plan["reason"])

    def test_truncation_requires_reexport_even_for_full_testing(self):
        page = self.change_context("--change", "core.py", "--change", "test_z.py", "--test-limit", "1")
        self.assertEqual(page["regression"]["tests"], ["test_b.py"])
        for mode, args in (("quick", ()), ("standard", ("--full-tests",)), ("rigorous", ())):
            plan = self.route(mode, "--context", "-", *args, content=json.dumps(page))["testPlan"]
            self.assertEqual(plan["policy"], "full")
            self.assertFalse(plan["complete"])
            self.assertEqual(plan["deferred"], [])
            self.assertIn("--test-limit", plan["reason"])
        missing = self.route("quick", "--context", "-", content='{"tokenEstimate":{"level":"low"}}')
        self.assertFalse(missing["testPlan"]["complete"])

    def test_context_file_stdin_and_explicit_review_pairs(self):
        path = self.project.parent / "context.json"
        path.write_text(json.dumps(dict(tokenEstimate=dict(level="low", provisional=False, suggestedLimit=4))))
        plan = self.route("standard", "--context", path)["tokenPlan"]
        self.assertEqual(plan["reasoning_effort"], "high")
        content = json.dumps(dict(tokenEstimate=dict(level="high", provisional=True, suggestedLimit=2)))
        args = ("--context", "-", "--parallel-confirmed", "design-reviews", "--parallel-confirmed", "change-reviews")
        plan = self.route("rigorous", *args, content=content)["tokenPlan"]
        self.assertEqual(plan["reasoning_effort"], "xhigh")
        self.assertTrue(plan["provisional"])
        self.assertEqual([[r["role"] for r in step] for step in plan["steps"] if len(step) > 1],
                         [["syntax", "logic"], ["review", "code_review"]])
        self.route("quick", *args, content=content, error="rigorous")
        self.route("quick", "--context", "-", content='{"level":"low"}', error="tokenEstimate")
        self.route("quick", "--context", "-", content='{"tokenEstimate":{"level":"low","provisional":true}}',
                   error="provisional")
        self.route("quick", "--context", "-", content='{"tokenEstimate":{"level":"low","level":"high"}}',
                   error="unique keys")

    def test_reuse_tracks_host_sessions_without_disclosing_identifiers(self):
        path = self.project.parent / "sessions.json"
        ids = {role: f"private-{i}" for i, group in enumerate(GROUPS["standard"]) for role in group}
        ids["architecture"] = "private-architecture"
        path.write_text(json.dumps(ids))
        args = ("--sessions", path, "--token-load", "more")
        result = self.route("standard", *args)
        self.assertEqual(result["distinct_sessions"], 5)
        self.assertNotIn("private", json.dumps(result))
        self.assertEqual([step[0]["action"] for step in result["tokenPlan"]["steps"]][:4],
                         ["resume", "reuse", "resume", "reuse"])
        path.write_text(json.dumps(dict(ids, acceptance=ids["development"])))
        self.route("standard", *args, error="separate")

    def test_each_task_starts_or_resumes_only_its_own_developer(self):
        owners = self.project.parent / "owners.json"
        owners.write_text(json.dumps({"api": "private-api", "ui": None}))
        for task, mode, action in (("api", "quick", "resume"), ("ui", "standard", "start"),
                                   ("api", "rigorous", "resume")):
            with self.subTest(task=task, mode=mode):
                args = ("--owners", owners, "--task", task)
                basic = self.route(mode, *args)
                self.assertEqual(basic["development"], dict(task=task, action=action))
                result = self.route(mode, *args, "--token-load", "more")
                self.assertNotIn("private", json.dumps(result))
                steps = [step for batch in result["tokenPlan"]["steps"] for step in batch]
                self.assertEqual([s["action"] for s in steps if s["role"] == "development"], [action])
                self.assertEqual(steps[-1]["action"], "start")  # acceptance remains independent

    def test_adding_independent_work_keeps_the_current_task_running(self):
        owners = self.project.parent / "owners.json"
        current = ("quick", "--owners", owners, "--task", "export", "--token-load", "less")
        added = ("standard", "--owners", owners, "--task", "filter", "--token-load", "more")
        batch = {"export": "private-current"}
        owners.write_text(json.dumps(batch))
        original = self.route(*current)
        self.assertEqual(original["development"]["action"], "resume")
        for session, action in ((None, "start"), ("private-new", "resume")):
            batch["filter"] = session
            owners.write_text(json.dumps(batch))
            self.assertEqual(self.route(*added)["development"], dict(task="filter", action=action))
            self.assertEqual(self.route(*current), original)
            self.assertEqual(json.loads(owners.read_text()), batch)

    def test_task_owners_are_unique_and_explicit(self):
        path = self.project.parent / "owners.json"
        args = ("--owners", path, "--task", "ui")
        self.route("quick", "--task", "ui", error="--owners")
        self.route("quick", "--owners", path, error="--task")
        for data, error in (('{"ui":"id","ui":null}', "duplicate key"), ('{"api":"id"}', "task"),
                            ('{"ui":null," ":null}', "task"), ('{"ui":null," api":null}', "task"),
                            ('{"ui":""}', "separate"), ('{"ui":"id "}', "separate"),
                            ('{"ui":1}', "separate"), ('{"ui":"same","api":"same"}', "separate")):
            with self.subTest(data=data):
                path.write_text(data)
                self.route("quick", *args, error=error)

    def test_no_implementer_in_the_batch_can_review_or_accept_another_task(self):
        owners = self.project.parent / "owners.json"
        path = self.project.parent / "sessions.json"
        receipt = self.project.parent / "report.json"
        ids = {role: "private-" + role for group in GROUPS["standard"] for role in group}
        owners.write_text(json.dumps({"api": "private-api", "ui": ids["development"]}))
        args = ("--owners", owners, "--task", "ui", "--sessions", path)
        for role in ("development", "review", "acceptance"):
            with self.subTest(role=role):
                path.write_text(json.dumps({**ids, role: "private-api"}))
                self.route("standard", *args, error="developer" if role == "development" else "separate")
        path.write_text(json.dumps(ids))
        report = dict(mode="standard", task="ui", verification="independent", developer=ids["development"],
                      verifier=ids["acceptance"], reviews=dict(requirements=ids["review"]))
        receipt.write_text(json.dumps(report))
        result = self.route("standard", *args, "--verification", receipt)
        self.assertEqual(result["development"]["action"], "resume")
        self.assertNotIn("private", json.dumps(result))
        for mismatch in (dict(task="api"), dict(developer="private-api")):
            receipt.write_text(json.dumps({**report, **mismatch}))
            self.route("standard", *args, "--verification", receipt, error="verification")

    def test_usage_is_explicit_and_forbidden_in_isolated_reviews(self):
        usage = self.project.parent / "usage.json"
        load = ("--token-load", "more")
        history = ("--usage", usage, "--project", self.project, "--workload", "tests", "--model", "m")
        usage.write_text("[]")
        self.assertNotIn("measuredRange", self.route("quick", *load, *history)["tokenPlan"])
        self.route("quick", *load, "--usage", usage, error="--workload")
        usage.write_text('{"private":1,"private":2}')
        self.route("quick", *load, *history, error="unique keys")
        with patch.dict(os.environ, {"SDF_ISOLATED_REVIEW": "1"}):
            self.assertNotIn("measuredRange", self.route("quick", *load)["tokenPlan"])
            self.route("quick", *load, *history, error="isolated")


if __name__ == "__main__":
    unittest.main()
