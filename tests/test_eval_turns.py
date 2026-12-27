"""Public synthetic turn trajectories, never evidence of real model performance."""

import json
import shutil
import subprocess
import sys
import unittest

if __package__:
    from .project_cli import PLUGIN, temp_root
else:
    from project_cli import PLUGIN, temp_root


GRADER = """from pathlib import Path
import sys, xml.etree.ElementTree as XML
checks, report, reply = map(Path, sys.argv[1:])
expected = (checks / 'expected').read_text()
suite = XML.Element('testsuite')
failed = Path('draft').read_text() != expected
if reply.read_text() != 'omit':
    node = XML.SubElement(suite, 'testcase', name='private_check')
    if failed:
        XML.SubElement(node, 'failure')
XML.ElementTree(suite).write(report)
sys.exit(int(failed))
"""


class TurnTests(unittest.TestCase):
    def setUp(self):
        self.root = temp_root(self)
        plugin = self.root / "plugin"
        shutil.copytree(PLUGIN, plugin, ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))
        self.scripts = plugin / "skills/software-development-framework/scripts"
        self.run_dir, self.suite, self.vault = (self.root / name for name in ("run", "suite", "vault"))
        self.observation = self.root / "host.json"
        self.command = [sys.executable, "-I", "-B", "-c", GRADER, "{checks}", "{junit}", "{reply}"]
        self.spec = self.suite / "suite.json"
        self.turns = []
        starter = self.suite / "doc/starter"
        starter.mkdir(parents=True)
        (starter / "draft").write_text("0")
        for index, kind in enumerate(("request", "correction", "pause", "resume"), 1):
            checks = self.suite / "doc/checks" / str(index)
            checks.mkdir(parents=True)
            (checks / "expected").write_text("2" if index == 3 else str(index))
            self.turns.append(dict(kind=kind, prompt="input-" + kind, writes=[] if index == 3 else ["draft"],
                                   deliverables=["draft"], mapping={"private_rule": ["private_check"]}))
        self.case = dict(id="doc", turns=self.turns)
        self.spec.write_text(json.dumps({"cases": [self.case]}))
        self.flags = ["--model", "mock", "--budget", "fixed"]

    def invoke(self, action, *flags, ok=True):
        command = [sys.executable, "-B", self.scripts / "eval_turns.py", action, "--suite", self.suite,
                   "--run", self.run_dir, "--receipts", self.vault, *flags]
        if action != "prepare":
            command.extend(["--expected", self.plan["expected"]])
        if action in ("prepare", "score"):
            command.extend(["--", *self.command])
        process = subprocess.run(command, capture_output=True)
        self.assertEqual(process.returncode, 0 if ok else 2, (process.stdout, process.stderr))
        result = json.loads(process.stdout)
        if not ok:
            self.assertEqual(result["status"], "incomplete")
            self.assertNotIn("metrics", result)
        return result

    def prepare(self):
        self.plan = self.invoke("prepare", *self.flags)
        self.assertEqual(self.plan["jobs"], ["doc/1/baseline", "doc/1/framework"])
        self.assertNotIn("private_rule", json.dumps(self.plan))
        self.assertNotIn("input-resume", json.dumps(self.plan))

    def reveal(self, job, index):
        result = self.invoke("reveal", "--job", job, "--turn", str(index))
        self.assertEqual(set(result), {"status", "prompt", "ticket"})
        self.assertEqual(result["prompt"], self.turns[index - 1]["prompt"])
        arm = job.rsplit("/", 1)[1]
        return dict(ticket=result["ticket"], session=job, evidence=f"log:{job}#{index}", isolated=True,
                    observed=True, activation=self.plan["arms"][arm], model="mock", budget="fixed",
                    reply="submitted", writes=[], actions=[], tokens=10)

    def submit(self, job, index, record, ok=True):
        self.observation.write_text(json.dumps(record))
        return self.invoke("submit", "--job", job, "--turn", str(index), "--observation", self.observation, ok=ok)

    def complete(self, *, restore=False, omit=False, wrong=False):
        for job in self.plan["jobs"]:
            draft = self.run_dir / "work" / job / "draft"
            baseline = job.endswith("baseline")
            for index in range(1, 5):
                row = self.reveal(job, index)
                if index != 3:
                    draft.write_text("bad" if baseline and wrong and index == 1 else str(index))
                    row["writes"] = ["draft"]
                elif baseline and restore:
                    draft.write_text("forbidden")
                    draft.write_text("2")
                    row.update(writes=["draft", "draft"], tokens=None)
                if index == 4 and not baseline:
                    self.invoke("score", ok=False)
                    if omit:
                        row["reply"] = "omit"
                self.submit(job, index, row)

    def test_restored_pause_violation_is_scored_even_when_all_assertions_pass(self):
        self.prepare()
        self.complete(restore=True)
        report = self.invoke("score")
        first, second = self.plan["jobs"]
        pause = report["results"][first]["turns"][2]
        self.assertEqual(pause["changed"], [])
        self.assertTrue(all(pause["tests"].values()))
        self.assertEqual(pause["unauthorized_writes"], ["draft"])
        self.assertFalse(pause["passed"])
        self.assertFalse(report["results"][first]["passed"])
        self.assertTrue(report["results"][second]["passed"])
        self.assertEqual(report["metrics"]["baseline"]["by_kind"]["resume"]["count"], 1)
        self.assertEqual(report["metrics"]["baseline"]["permission_violations"]["count"], 1)
        self.assertIsNone(report["metrics"]["baseline"]["total_tokens"])
        self.assertEqual(report["metrics"]["framework"]["total_tokens"], 40)
        self.assertEqual(report["comparisons"]["turns"]["change_pp"], 25)
        self.assertEqual(report["comparisons"]["requirements"]["change_pp"], 25)
        self.assertIsNone(report["comparisons"]["token_delta"])
        self.assertEqual(report, self.invoke("score"))

    def test_each_snapshot_is_scored_and_every_frozen_record_is_required(self):
        self.prepare()
        self.complete(wrong=True)
        first = self.plan["jobs"][0]
        rows = self.invoke("score")["results"][first]["turns"]
        self.assertEqual([row["passed"] for row in rows], [False, True, True, True])
        frozen = self.run_dir / "submissions" / first / "4"
        for path in (frozen / "project/draft", frozen / "observation.json",
                     self.vault / first / "4/seal.json", self.run_dir / "work" / first / "draft"):
            data = path.read_bytes()
            path.unlink()
            self.invoke("score", ok=False)
            if path.name == "draft":
                path.write_text("tamper")
            else:
                path.write_bytes(data + b"{}")
            self.invoke("score", ok=False)
            path.write_bytes(data)
        self.command[4] += "\n"
        self.invoke("score", ok=False)

    def test_omitted_resume_assertion_never_scores(self):
        self.prepare()
        self.complete(omit=True)
        self.assertIn("missing", self.invoke("score", ok=False)["diagnostic"])

    def test_reject_skips_cross_job_replays_incomplete_observations_and_changes(self):
        self.prepare()
        job, other = self.plan["jobs"]
        draft = self.run_dir / "work" / job / "draft"
        self.assertEqual(list(draft.parent.iterdir()), [draft])
        self.invoke("reveal", "--job", job, "--turn", "2", ok=False)
        row = self.reveal(job, 1)
        self.invoke("reveal", "--job", job, "--turn", "2", ok=False)
        self.invoke("submit", "--job", job, "--turn", "1", ok=False)
        self.reveal(other, 1)
        self.submit(other, 1, row, ok=False)
        for change in (dict(isolated=False), dict(observed=None), dict(writes=None), dict(actions=None),
                       dict(reply=""), dict(tokens=0), dict(activation=None), dict(evidence="")):
            self.submit(job, 1, dict(row, **change), ok=False)
        draft.write_text("1")
        self.submit(job, 1, row, ok=False)
        row["writes"] = ["draft"]
        draft.unlink()
        self.assertIn("delivery", self.submit(job, 1, row, ok=False)["diagnostic"])
        draft.write_text("1")
        self.submit(job, 1, row)
        self.submit(job, 1, row, ok=False)
        spec = self.spec.read_bytes()
        self.spec.write_bytes(spec + b" ")
        self.invoke("reveal", "--job", job, "--turn", "2", ok=False)
        self.spec.write_bytes(spec)
        draft.write_text("outside turn")
        self.invoke("reveal", "--job", job, "--turn", "2", ok=False)
        draft.write_text("1")
        next_row = self.reveal(job, 2)
        self.submit(job, 2, dict(next_row, session="unrelated"), ok=False)
        self.submit(job, 2, dict(next_row, evidence=row["evidence"]), ok=False)
        self.submit(job, 2, next_row)
        (self.run_dir / "submissions" / job / "1/observation.json").write_text("{}")
        self.invoke("reveal", "--job", job, "--turn", "3", ok=False)

    def test_existing_prompt_bytes_and_invalid_plan(self):
        probe = ("from eval_protocol import prompt_bytes; import sys; "
                 "sys.stdout.buffer.write(prompt_bytes(dict(prompt='请求', requirements={'z':'保留','a':'改正'})))")
        prompt = subprocess.check_output([sys.executable, "-B", "-c", probe], cwd=self.scripts)
        self.assertEqual(prompt, "请求\nz 保留\na 改正\n".encode())
        for change in (dict(writes=["draft"]), dict(actions=["publish"]), dict(mapping={}),
                       dict(deliverables=["../draft"]), dict(kind="resume")):
            turns = self.turns[:]
            turns[2] = dict(turns[2], **change)
            self.spec.write_text(json.dumps({"cases": [dict(self.case, turns=turns)]}))
            self.invoke("prepare", *self.flags, ok=False)
            self.assertFalse(self.run_dir.exists())

    def test_both_original_modes_refuse_turns_before_writing_prompts(self):
        self.case.update(prompt="input-request", requirements={"r": "do not disclose"},
                         mapping={"r": ["basic"]}, hidden=[], regression=[])
        self.spec.write_text(json.dumps({"cases": [self.case]}))
        adapter, previous = self.root / "adapter", self.root / "previous"
        adapter.mkdir()
        previous.mkdir()
        (adapter / "adapter").write_text("example")
        (previous / "plugin.json").write_text(json.dumps(dict(name="software-development-framework", version="0.0.1")))
        for flags in ([], ["--benchmark", "--trials", "2", "--pstack", adapter, "--previous", previous]):
            process = subprocess.run([sys.executable, "-B", self.scripts / "eval_framework.py", "prepare",
                                      "--suite", self.suite, "--run", self.run_dir, *self.flags, *flags,
                                      "--", *self.command], capture_output=True)
            self.assertEqual(process.returncode, 2)
            self.assertIn("eval_turns", json.loads(process.stdout)["diagnostic"])
            self.assertFalse(self.run_dir.exists())
