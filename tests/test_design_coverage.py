"""Exercise the design and development coverage checks through their public CLIs."""

import json
import os
import sys
import unittest
from uuid import uuid4

if __package__:
    from . import test_dev_coverage
    from .project_cli import run_script, temp_root
else:
    import test_dev_coverage
    from project_cli import run_script, temp_root


def requirement(identifier="R001", status="confirmed"):
    return dict(id=identifier, source="最多四件", text="最多预留四件", status=status)


def case_block(name):
    return (f"```pseudocode\ntest {name}:\n    when:\n        result = reserve()\n"
            "    then:\n        assert result.total == 4\n```\n")


def packet():
    return {
        "design": ("## reserve R001 R002\n```pseudocode\n最多预留四件。\n```\n"
                   "## Acceptance\n" + case_block("limit")),
        "requirements": [requirement()],
        "coverage": {"R001": {"section": "reserve", "tests": ["limit"]}},
        "evidence": [],
    }


class DesignCoverageTests(unittest.TestCase):
    def check(self, candidate, *, detailed=True, code=1):
        flags = ["--require-tests"] if detailed else []
        raw = candidate if isinstance(candidate, str) else json.dumps(candidate)
        review = run_script("review_design_logic.py", "--check-coverage", *flags, "-", input=raw.encode())
        result = json.loads(review.stdout)
        self.assertEqual(review.returncode, code, result)
        self.assertIsNone(result["review_thread"])
        return result["diagnostics"]

    def test_reports_every_unlinked_test_at_its_markdown_line(self):
        candidate = packet()
        candidate["design"] += case_block("boundary") + case_block("overflow")
        diagnostics = self.check(candidate)
        for case in ("boundary", "overflow"):
            line = candidate["design"].splitlines().index(f"test {case}:") + 1
            self.assertTrue(any(d["line"] == line and case in d["message"] for d in diagnostics), diagnostics)
        candidate["requirements"].append(requirement("R002"))
        candidate["coverage"]["R002"] = {"section": "reserve", "tests": ["limit", "boundary", "overflow"]}
        self.check(candidate, code=0)

    def test_duplicate_references_and_duplicate_definitions_are_distinct_errors(self):
        candidate = packet()
        candidate["coverage"]["R001"]["tests"].append("limit")
        message = self.check(candidate)[0]["message"]
        for detail in ("duplicate", "limit", "R001"):
            self.assertIn(detail, message)
        candidate = packet()
        candidate["design"] += case_block("limit")
        error = self.check(candidate)[0]
        self.assertIn("duplicate test limit", error["message"])
        self.assertEqual(error["line"], 14)

    def test_duplicate_json_keys_cannot_overwrite_cases(self):
        raw = json.dumps(packet()).replace('"tests":', '"tests": ["lost"], "tests":')
        self.assertIn("duplicate key", self.check(raw, code=2)[0]["message"])

    def test_given_must_allow_the_action_to_run(self):
        for setup, code in (
            ("return", 1), ("raise TimeoutError()", 1), ("assert False", 1),
            ("if offline:\n            return\n        else:\n            raise TimeoutError()", 1),
            ("while True:\n            return", 1),
            ("while True:\n            poll()", 1),
            ("while True:\n            for job in jobs:\n                break", 1),
            ("while True:\n            return\n            break", 1),
            ("while True:\n            if False:\n                break", 1),
            ("while True:\n            try:\n                break\n            finally:\n                return", 1),
            ("while True:\n            while True:\n                break\n            break", 0),
            ("while True:\n            跳到 ready。\n        label ready:\n            start()", 0),
            ("label repeat:\n            poll()\n        goto repeat", 1),
            ("for job in [request]:\n            return", 1),
            ("for job in []:\n            return", 0),
            ("with lock:\n            return", 1),
            ("try:\n            start()\n        finally:\n            return", 1),
            ("try:\n            raise TimeoutError()\n        except TimeoutError:\n            return", 1),
            ("while True:\n            if ready:\n                break\n            poll()", 0),
            ("while offline:\n            return", 0),
            ("try:\n            raise TimeoutError()\n        except TimeoutError:\n            retry()", 0),
            ("try:\n            start()\n        finally:\n            close()", 0),
            ("if offline:\n            return", 0), ("gateway.send.side_effect = TimeoutError()", 0),
        ):
            with self.subTest(setup=setup):
                source = (f"test retry:\n    given:\n        {setup}\n    when:\n"
                          "        result = submit(gateway)\n    then:\n        assert result.retryable\n")
                check = run_script("check_design_syntax.py", "--format", "pseudocode", "--require-tests", "-",
                                   input=source.encode())
                self.assertEqual(check.returncode, code, check.stderr)
                if code:
                    self.assertIn(b"-:2: given exits before when can run", check.stderr)

    def test_unreachable_handlers_and_literal_loops_cannot_rescue_setup(self):
        for setup, valid in (
            ("try:\n    return\nexcept Exception:\n    pass", False),
            ("try:\n    raise ValueError()\nexcept TimeoutError:\n    pass", False),
            ("try:\n    抛出 ValueError。\nexcept TimeoutError:\n    pass", False),
            ("try:\n    assert False\nexcept TimeoutError:\n    pass", False),
            ("try:\n    raise TimeoutError()\nexcept OSError:\n    return\nexcept TimeoutError:\n    pass", False),
            ("try:\n    raise TimeoutError()\nexcept (ValueError, OSError):\n    start()", True),
            ("try:\n    raise CustomError()\nexcept ParentError:\n    recover()", True),
            ("try:\n    return query()\nexcept ValueError:\n    recover()", True),
            ("try:\n    run()\n    return\nexcept ValueError:\n    recover()", True),
            ("try:\n    raise ValueError()\nexcept ValueError:\n    recover()", True),
            ("for key in '一':\n    return", False), ("for key in '':\n    return", True),
            ("for b in b'abc':\n    return", False), ("for b in b'':\n    return", True),
            ("for i in range(2):\n    return", False), ("for i in range(2, 1):\n    return", True),
            ("for i in range(2, 0, -1):\n    return", False),
            ("for i in range(-1, 0):\n    return", False),
            ("for i in range(0, -1, +1):\n    return", True),
            ("for i in range(2, 1, 0):\n    start()", False),
            ("try:\n    for i in range(2, 1, 0):\n        start()\nexcept ValueError:\n    retry()", True),
            ("for i in range(1.5):\n    start()", False),
            ("for i in source():\n    return", True),
        ):
            with self.subTest(setup=setup):
                lines = "\n".join("        " + row for row in setup.splitlines())
                candidate = packet()
                candidate["design"] = candidate["design"].replace("    when:", "    given:\n" + lines + "\n    when:")
                result = self.check(candidate, code=0 if valid else 1)
                if not valid:
                    self.assertIn("given exits before when", result[0]["message"])

    def test_control_flow_applies_to_actions_and_assertions_too(self):
        for action, observation, error in (
            ("try:\n            pass\n        except Exception:\n            pass", "assert ok", "needs an action"),
            ("for job in []:\n            submit(job)", "assert ok", "needs an action"),
            ("for i in range(0):\n            submit(i)", "assert ok", "needs an action"),
            ("assert True", "assert ok", "needs an action"),
            ("assert submit()", "assert ok", None),
            ("submit()", "while True:\n            continue\n        assert ok", "reachable"),
            ("submit()", "try:\n            pass\n        except Exception:\n            assert ok", "reachable"),
            ("submit()", "goto start\n        label check:\n            assert ok\n            return\n"
             "        label start:\n            跳到 check。", None),
            ("submit()", "goto start\n        label check:\n            return\n            assert ok\n"
             "        label start:\n            goto check", "reachable"),
            ("submit()", "try:\n            return\n        except Exception:\n            pass\n        else:\n            assert ok",
             "reachable"),
            ("submit()", "if ready:\n            goto check\n        return\n        label check:\n            assert ok", None),
        ):
            with self.subTest(action=action, observation=observation):
                candidate = packet()
                candidate["design"] = candidate["design"].replace("result = reserve()", action).replace(
                    "assert result.total == 4", observation)
                diagnostics = self.check(candidate, code=1 if error else 0)
                if error:
                    self.assertIn(error, diagnostics[0]["message"])

    def test_inactive_requirements_cannot_cover_cases_and_pending_blocks_review(self):
        for status in ("excluded", "deferred", "pending"):
            with self.subTest(status=status):
                candidate = packet()
                candidate["requirements"].append(requirement("R002", status))
                candidate["design"] += case_block("inactive")
                candidate["coverage"]["R002"] = {"section": "reserve", "tests": ["inactive"]}
                errors = self.check(candidate)
                self.assertTrue(any("R002" in d["message"] for d in errors))
                self.assertTrue(any("inactive" in d["message"] for d in errors))
                del candidate["coverage"]["R002"]
                candidate["design"] = packet()["design"]
                self.check(candidate, code=1 if status == "pending" else 0)

    def test_concept_verification_belongs_to_the_referenced_section(self):
        candidate = packet()
        links = candidate["coverage"]["R001"]
        links["verification"] = "核对数量"
        candidate["design"] += "\n## Other\n核对数量\n"
        for cases in ([], ["limit"]):
            links["tests"] = cases
            self.assertIn("R001", self.check(candidate, detailed=False)[0]["message"])
        candidate["design"] = "## reserve R001\n核对数量\n"
        links["tests"] = []
        self.check(candidate, detailed=False, code=0)


class DevelopmentScopeTests(unittest.TestCase):
    run_acceptance = test_dev_coverage.DevCoverageTests.run_acceptance
    cases = '<testcase name="success"/><testcase name="regression"/>'

    def blocked(self, mapping, *ids, identifier="R002", **options):
        code, receipt = self.run_acceptance(self.cases, mapping, *ids, **options)
        self.assertEqual(code, 1, receipt)
        self.assertIsNone(receipt["test_exit_code"], receipt)
        self.assertIn(identifier, receipt["diagnostic"])

    def test_rejects_selectors_on_inactive_items_before_launching_tests(self):
        for status in ("excluded", "deferred", "pending"):
            with self.subTest(status=status):
                design = packet()
                design["requirements"].append(requirement("R002", status))
                entries = [{k: v for k, v in item.items() if k != "id"} for item in design["requirements"]]
                flat = {"R001": ["success"], "R002": ["success"]}
                nested = {key: {"limit": tests} for key, tests in flat.items()}
                self.blocked(flat, intake_entries=entries)
                self.blocked(nested, intake_entries=entries, design=design)
                design["coverage"]["R002"] = design["coverage"]["R001"]
                self.blocked(nested, "R001", "R002", design=design)

    def test_design_requirements_constrain_explicit_ids_without_an_intake(self):
        design = packet()
        design["coverage"]["R002"] = design["coverage"]["R001"]
        self.blocked({"R002": {"limit": ["success"]}}, "R002", design=design)
        design["requirements"].extend([requirement("R002"), requirement("R002", "excluded")])
        self.blocked({"R002": {"limit": ["success"]}}, "R002", design=design)

    def test_bound_design_matches_the_task_and_revision_even_if_text_reverts(self):
        project = temp_root(self)
        env = dict(os.environ, CODEX_HOME=str(project))
        entry = requirement()
        entries = [{k: v for k, v in entry.items() if k != "id"}, dict(source="保留", text="保留输入", status="confirmed")]
        task = test_dev_coverage.new_intake(project, env, entries)
        design = dict(packet(), task=task, intake_revision=1)
        design["requirements"].append(dict(id="R002", **entries[1]))
        design["coverage"]["R002"] = design["coverage"]["R001"]
        mapping, approved = project / "map.json", project / "design.json"
        mapping.write_text('{"R001":{"limit":["success"]}}')
        runner = f"import pathlib,sys;pathlib.Path(sys.argv[1]).write_text('<testsuite>{self.cases}</testsuite>')"

        def verify(*args, error=None):
            approved.write_text(json.dumps(design))
            result = run_script("verify_dev_coverage.py", "--project", project, "--map", mapping,
                                "--design", approved, "--requirement", "R001", *args,
                                "--", sys.executable, "-c", runner, "{junit}", env=env)
            receipt = json.loads(result.stdout)
            self.assertEqual(result.returncode, 1 if error else 0, receipt)
            if error:
                self.assertIsNone(receipt["test_exit_code"])
                self.assertIn(error, receipt["diagnostic"])

        verify("--task", task)
        for revision, text in enumerate(("最多预留两件", entry["text"]), 1):
            run_script("design_intake.py", "--project", project, "update", task, str(revision),
                       env=env, input=json.dumps([dict(entry, text=text)]).encode(), check=True)
        verify("--task", task, error="intake revision does not match")
        verify(error="--task")
        design.update(task=str(uuid4()), intake_revision=3)
        verify("--task", task, error="task does not match")
        design["task"] = task
        verify("--task", task)
        design["requirements"].pop()
        verify("--task", task, error="missing checkpoint requirements: R002")

    def test_supports_partial_scope_regressions_and_shared_selectors(self):
        design = packet()
        design["requirements"].extend([requirement("R002"), requirement("R003", "deferred")])
        design["coverage"]["R002"] = design["coverage"]["R001"]
        mapping = {"R001": {"limit": ["success"], "additional": ["regression"]}}
        code, receipt = self.run_acceptance(self.cases, mapping, "R001", design=design)
        self.assertEqual(code, 0, receipt)
        self.assertEqual(receipt["scope"], ["R001"])
        code, receipt = self.run_acceptance(self.cases, mapping, "R001", "R002", design=design)
        self.assertEqual(code, 1, receipt)
        self.assertEqual(receipt["requirements"]["R002"]["status"], "unverified")
        mapping.update(R002={"limit": ["success"]}, R003={})
        code, receipt = self.run_acceptance(self.cases, mapping, *mapping, design=design)
        self.assertEqual(code, 0, receipt)
        self.assertEqual(receipt["requirements"]["R003"]["status"], "deferred")


class DevelopmentBriefTests(unittest.TestCase):
    def setUp(self):
        self.root = temp_root(self)
        self.project = self.root / "project"
        self.project.mkdir()
        self.output = self.root / "artifacts"
        self.mapping = self.root / "map.json"
        self.mapping.write_text('{"R001":["limit"],"R002":["keep"]}')
        self.runner = ("import pathlib,sys;print('runner stdout');print('runner stderr',file=sys.stderr);"
                       "pathlib.Path('started').touch();pathlib.Path(sys.argv[1]).write_text(sys.argv[2])")
        self.good = '<testsuite><testcase name="limit"/><testcase name="keep"/></testsuite>'

    def invoke(self, *options, report=None):
        return run_script("verify_dev_coverage.py", "--project", self.project, "--map", self.mapping,
                          "--requirement", "R001", "--requirement", "R002", *options,
                          "--", sys.executable, "-c", self.runner, "{junit}", report or self.good)

    def test_brief_keeps_full_receipt_report_and_logs_without_replaying_successes(self):
        plain = self.invoke()
        self.assertEqual(plain.returncode, 0, plain.stderr)
        run = self.invoke("--brief-dir", self.output)
        self.assertEqual(run.returncode, 0, run.stderr)
        self.assertEqual(run.stderr, b"")
        self.assertEqual((self.output / "receipt.json").read_bytes(), plain.stdout)
        self.assertEqual((self.output / "junit.xml").read_text(), self.good)
        self.assertEqual((self.output / "tests.log").read_bytes(), plain.stderr)
        brief = json.loads(run.stdout)
        self.assertNotIn("requirements", brief)
        self.assertEqual(brief["status"], "passed")
        self.assertEqual(brief["counts"], {"passed": 2})
        self.assertEqual(brief["attention"], {})
        self.assertLess(len(run.stdout), len(plain.stdout))
        if os.name == "posix":
            self.assertEqual(self.output.stat().st_mode & 0o077, 0)

    def test_brief_preserves_missing_cases_unknown_failures_and_skip_details(self):
        design = self.root / "approved.json"
        design.write_text('{"coverage":{"R001":{"tests":["missing","a"]},"R002":{"tests":["b"]}}}')
        self.mapping.write_text('{"R001":{"a":["limit","unknown"]},"R002":{"b":["keep"]}}')
        xml = ('<testsuite><testcase name="limit"/><testcase name="keep"><skipped/></testcase>'
               '<testcase name="unexpected"><failure/></testcase></testsuite>')
        run = self.invoke("--brief-dir", self.output, "--design", design, report=xml)
        self.assertEqual(run.returncode, 1, run.stderr)
        brief = json.loads(run.stdout)
        self.assertEqual(brief["status"], "incomplete")
        self.assertIn("failed", brief["diagnostic"])
        self.assertEqual(brief["attention"]["R001"]["missing_cases"], ["missing"])
        self.assertEqual(brief["attention"]["R001"]["tests"], {"unknown": "missing"})
        self.assertEqual(brief["attention"]["R002"]["tests"], {"keep": "skipped"})
        self.assertEqual(brief["unmapped"], {"unexpected": "failed"})
        self.assertEqual(json.loads((self.output / "receipt.json").read_bytes())["assertion_failures"], ["unexpected"])

    def test_brief_rejects_unsafe_targets_before_running_and_reports_setup_errors(self):
        existing = self.root / "existing"
        existing.mkdir()
        link = self.root / "alias"
        link.symlink_to(self.project, target_is_directory=True)
        for target in (self.project / "output", existing, link / "output"):
            self.assertNotEqual(self.invoke("--brief-dir", target).returncode, 0)
        self.assertNotEqual(self.invoke("--brief-dir", self.output, "--keep-junit", self.root / "x.xml").returncode, 0)
        self.assertEqual(list(existing.iterdir()), [])
        self.mapping.write_text('{"R003":["test"]}')
        run = self.invoke("--brief-dir", self.output)
        self.assertEqual(run.returncode, 1, run.stderr)
        self.assertIn("R003", json.loads(run.stdout)["diagnostic"])
        self.assertFalse((self.output / "junit.xml").exists())
        self.assertEqual(list(self.project.iterdir()), [])


if __name__ == "__main__":
    unittest.main()
