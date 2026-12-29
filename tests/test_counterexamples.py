"""A real stale-save defect, its control, and attempted shortcuts through the delivery pipeline."""
import json
import sys
import unittest

if __package__:
    from .project_cli import ProjectCliTests, digest, run_script, temp_root
else:
    from project_cli import ProjectCliTests, digest, run_script, temp_root


DESIGN = """## save R001
~~~pseudocode
def finish(draft, current_version, revision):
    只清除与响应版本一致的草稿。

test current:
    when:
        result = finish("new", 5, 5)
    then:
        assert result == ""

test stale:
    when:
        result = finish("new", 5, 1)
    then:
        assert result == "new"
~~~
"""
BUG = 'def finish(draft, current_version, revision):\n    return ""\n'
FIX = 'def finish(draft, current_version, revision):\n    return "" if revision == current_version else draft\n'
PROBE = '''from xml.etree.ElementTree import Element, SubElement, ElementTree
import sys
from draft import finish

print("warning: fixture-private")
suite = Element("testsuite")
for name, revision, expected in [("current_reply", 5, ""), ("old_reply", 1, "new")]:
    case = SubElement(suite, "testcase", name=name)
    if finish("new", 5, revision) != expected:
        SubElement(case, "failure", type="AssertionError", message="AssertionError: unexpected draft")
ElementTree(suite).write(sys.argv[1])
sys.exit(bool(suite.findall(".//failure")))
'''


def save(path, obj):
    path.write_text(json.dumps(obj))
    return path


class GuardImpact(ProjectCliTests):
    def test_changed_outcome_keeps_global_and_local_guards_without_retesting_every_consumer(self):
        def add(key, **extra):
            return dict(new_id=key, source=key, text=key, status="confirmed", **extra)

        script = "design_intake.py"
        task = self.invoke_json(script, "new")["task"]
        items = self.invoke_json(script, "update", task, "0", value=[
            add("save"), add("publish"), add("global", kind="guard"),
            add("draft", kind="guard", protects=["save"]), add("public", kind="guard", protects=["publish"])
        ])["items"]
        coverage = {item["id"]: dict(section=item["id"], tests=["case_" + item["id"]]) for item in items}
        coverage["draft"].update(tests=["stale", "current"], counterexamples={"stale": "current"})
        coverage["save"]["files"] = ["editor.py"]
        packet = save(self.home.parent / "base.json", dict(task=task, intake_revision=1, requirements=items,
                                                            coverage=coverage))
        result = self.invoke_json(script, "impact", task, "--since", "1", "--packet", packet,
                                  "--changed-file", "editor.py")
        self.assertEqual(result["recheck_guards"], ["draft", "global"])
        self.assertEqual(result["counterexamples"], {"draft": {"stale": "current"}})
        self.assertEqual(result["affected"], ["save"])
        self.assertEqual(result["tests"], ["case_global", "case_save", "current", "stale"])
        self.assertNotIn("public", result["sections"])


class Counterexamples(unittest.TestCase):
    def setUp(self):
        self.root = temp_root(self)
        self.project = self.root / "app"
        self.project.mkdir()
        self.impl = self.project / "draft.py"
        self.impl.write_text(FIX)
        (self.project / "test_save.py").write_text(PROBE)
        self.items = [dict(id="R001", source="保留新草稿", text="只清理已保存的版本", status="confirmed")]
        self.links = dict(section="save", tests=["current", "stale"], counterexamples={"stale": "current"})
        self.document = dict(design=DESIGN, requirements=self.items, coverage={"R001": self.links}, evidence=[])
        self.design = save(self.root / "design.json", self.document)
        self.cases = {"current": ["current_reply"], "stale": ["old_reply"]}
        self.mapping = self.root / "map.json"

    def run_cli(self, *args, code=0):
        result = run_script(*args)
        self.assertEqual(result.returncode, code, (result.stderr, result.stdout))
        self.assertNotIn(b"fixture-private", result.stdout)
        return json.loads(result.stdout)

    def review(self, code=1):
        save(self.design, self.document)
        return self.run_cli("review_design_logic.py", "--check-coverage", "--require-tests",
                            "--require-behavior", self.design, code=code)

    def collect(self, name, code=0):
        save(self.mapping, {"R001": self.cases})
        return self.run_cli("verify_dev_coverage.py", "--project", self.project, "--map", self.mapping,
                            "--design", self.design, "--requirement", "R001", "--snapshot", "draft.py",
                            "--snapshot", "test_save.py", "--brief-dir", self.root / name,
                            "--", sys.executable, "-B", "test_save.py", "{junit}", code=code)

    def test_design_requires_observable_contrasts_not_duplicated_case_names(self):
        self.assertEqual(self.review(0)["verdict"], "coverage-only")
        for invalid in (None, [], {}, {"stale": "stale"}, {"stale": "other"}, {"stale": 2},
                        {"stale": "current", "current": "stale"}):
            self.links["counterexamples"] = invalid
            self.assertIn("R001", self.review()["diagnostics"][0]["message"])
        self.links["counterexamples"] = {"stale": "current"}
        self.document["design"] = DESIGN.replace('5, 1)', '5, 5)').replace('== "new"', '== ""')
        self.assertIn("same scenario", self.review()["diagnostics"][0]["message"])
        self.document["design"] = self.document["design"].replace('== ""\n~~~', '== ""  \n~~~')
        self.assertIn("same scenario", self.review()["diagnostics"][0]["message"])
        self.assertIn("same scenario", self.collect("clones", 1)["diagnostic"])

    def test_shared_or_missing_selector_cannot_mask_an_untested_risk(self):
        for n, selectors in enumerate(([], ["current_reply"], ["current_reply", "old_reply"])):
            self.cases["stale"] = selectors
            self.assertIn("selectors", self.collect(f"shared{n}", 1)["diagnostic"])
        self.cases["stale"] = ["typo"]
        row = self.collect("missing", 1)["attention"]["R001"]
        self.assertEqual(row["tests"], {"typo": "missing"})

    def repair(self, *, code=0):
        return self.run_cli("verify_dev_repair.py", self.root / "before/receipt.json", self.root / "after/receipt.json",
                            "--before-junit", self.root / "before/junit.xml", "--after-junit", self.root / "after/junit.xml",
                            "--design", self.design, "--map", self.mapping, "--test-file", "test_save.py",
                            "--counterexample", "R001", "stale",
                            code=code)

    def test_real_repair_derives_both_observations_and_keeps_full_evidence(self):
        self.impl.write_text(BUG)
        summary = self.collect("before", 1)
        self.assertEqual(summary["attention"]["R001"]["tests"], {"old_reply": "failed"})
        self.assertEqual(summary["log_alerts"]["lines"], [1])
        self.assertIn("fixture-private", (self.root / "before/tests.log").read_text())
        self.impl.write_text(FIX)
        self.assertEqual(self.collect("after")["status"], "passed")
        report = self.repair()
        self.assertTrue(report["reports_checked"])
        self.assertEqual(report["witnesses"], [["R001", "old_reply"]])
        self.assertEqual(report["controls"], [["R001", "current_reply"]])
        self.design.write_text(self.design.read_text() + " ")
        self.assertIn("design differs", self.repair(code=1)["diagnostic"])

    def test_red_to_green_is_not_proof_if_the_control_failed_too(self):
        self.impl.write_text(BUG.replace('""', '"wrong"'))
        self.collect("before", 1)
        self.impl.write_text(FIX)
        self.collect("after")
        self.assertIn("control", self.repair(code=1)["diagnostic"])

    def test_repair_reconstructs_cases_from_the_pinned_mapping_even_if_both_receipts_lie(self):
        self.impl.write_text(BUG.replace('""', 'draft'))
        self.collect("before", 1)
        self.impl.write_text(FIX)
        self.collect("after")
        self.assertIn("failing baseline", self.repair(code=1)["diagnostic"])
        for phase in ("before", "after"):
            path = self.root / phase / "receipt.json"
            receipt = json.loads(path.read_bytes())
            cases = receipt["requirements"]["R001"]["cases"]
            cases["current"], cases["stale"] = cases["stale"], cases["current"]
            save(path, receipt)
        self.assertIn("cases", self.repair(code=1)["diagnostic"])
        self.mapping.write_text(self.mapping.read_text() + " ")
        self.assertIn("original mapping", self.repair(code=1)["diagnostic"])

    def verify(self, assertions, receipt, code):
        independent = {"R001": dict(implementation=["draft.py:2"], assertions=assertions)}
        packet = dict(mode="quick", requirements=self.items, acceptance=receipt, design_sha256=digest(self.design),
                      diff="+ " + FIX, evidence=[dict(source="test_save.py", text="保留后续编辑，清理当前版")])
        return self.run_cli("verify_delivery.py", "--mode", "quick", "--project", self.project,
                            "--packet", save(self.root / "packet", packet), "--design", self.design,
                            "--map", self.mapping, "--junit", self.root / "after/junit.xml",
                            "--requirements", save(self.root / "request", self.items), "--independent", "verifier",
                            "--developer", "developer", "--independent-map", save(self.root / "independent", independent),
                            "--", sys.executable, "-B", "{tests}", "{junit}", code=code)

    def test_independent_verifier_checks_both_and_rejects_removed_or_relabelled_cases(self):
        self.collect("after")
        receipt = json.loads((self.root / "after/receipt.json").read_bytes())
        assertions = {"current_reply": dict(file="test_save.py", expected="当前版本已清理")}
        self.assertIn("stale", self.verify(assertions, receipt, 2)["diagnostics"][0])
        assertions["old_reply"] = dict(file="test_save.py", expected="新编辑仍在", case="current")
        self.assertIn("relabelled", self.verify(assertions, receipt, 2)["diagnostics"][0])
        del assertions["old_reply"]["case"]
        verified = self.verify(assertions, receipt, 0)
        self.assertTrue(verified["delivery_verified"])
        self.assertEqual(verified["requirements"]["R001"]["assertions"]["old_reply"]["case"], "stale")
        del receipt["counterexamples"]
        self.assertIn("counterexamples", self.verify(assertions, receipt, 2)["diagnostics"][0])

    def test_shared_checks_cannot_be_relabelled_as_fresh_independent_scenarios(self):
        for selectors in self.cases.values():
            selectors.extend(["shared_A", "shared_B"])
        self.runner_with_shared_checks()
        self.collect("after")
        receipt = json.loads((self.root / "after/receipt.json").read_bytes())
        assertions = {"shared_A": dict(file="test_save.py", case="current", expected="清除"),
                      "shared_B": dict(file="test_save.py", case="stale", expected="保留")}
        self.assertIn("relabelled", self.verify(assertions, receipt, 2)["diagnostics"][0])

    def test_paired_and_ordinary_cases_can_be_labelled_in_the_same_requirement(self):
        self.document["design"] = DESIGN.replace('~~~\n', '''
test future:
    when:
        result = finish("new", 5, 6)
    then:
        assert result == "new"
~~~
''')
        self.links["tests"].append("future")
        self.cases["future"] = ["future_reply"]
        self.assertEqual(self.review(0)["verdict"], "coverage-only")
        extra = PROBE.replace('("old_reply", 1, "new")', '("old_reply", 1, "new"), ("future_reply", 6, "new")')
        (self.project / "test_save.py").write_text(extra)
        self.collect("after")
        receipt = json.loads((self.root / "after/receipt.json").read_bytes())
        assertions = {checks[0]: dict(file="test_save.py", case=name, expected="清理" if name == "current" else "保留")
                      for name, checks in self.cases.items()}
        self.assertTrue(self.verify(assertions, receipt, 0)["delivery_verified"])
        assertions["future_reply"]["case"] = "stale"
        self.assertIn("relabelled", self.verify(assertions, receipt, 2)["diagnostics"][0])

    def runner_with_shared_checks(self):
        repeated = 'for name in ("shared_A", "shared_B"):\n    SubElement(suite, "testcase", name=name)\n'
        (self.project / "test_save.py").write_text(PROBE.replace("ElementTree(suite)", repeated + "ElementTree(suite)"))
