"""Project orientation, focused evidence and source-checked reading paths."""
from copy import deepcopy
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

SCRIPTS = Path(__file__).resolve().parents[1] / "plugins/software-development-framework/skills/project-map/scripts"
sys.path.insert(0, str(SCRIPTS))

from pm_graph import annotate, graph
from pm_reading import read_project
from project_map import render


class ProjectReadingTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        (self.root / "job.py").write_text("""class Job:
    def __init__(self):
        self.state = "secret-value"
    def finish(self):
        return self.state

def work():
    return Job().finish()

def retry():
    return Job().finish()
""")
        (self.root / "main.py").write_text("""import job
@app.post("/jobs")
def submit():
    return job.work()
""")
        (self.root / "schema.sql").write_text("CREATE TABLE jobs(id INTEGER PRIMARY KEY);")
        self.data = graph(self.root)
        self.notes = dict(architecture=self.data["architecture"]["stamp"], business=[
            dict(room="任务", name="提交任务", summary="交给任务模块", steps=[
                dict(file="main.py", line=3, text="接收请求", links=["api:main.py:2:POST"]),
                dict(file="main.py", line=4, text="处理任务", links=["local:job"])
            ])
        ], guide=dict(summary="任务服务", paths=[
            dict(question="提交后谁来处理？", answer="任务模块读取处理结果。", stops=[
                dict(id="flow:0", step=2, why="从调用位置开始。"),
                dict(id="function:job.py:7", why="找到入口。"),
                dict(id="job.py:1", why="核实任务的职责。"),
                dict(id="job.py:4:finish", why="查调用者。"),
                dict(id="job.py:3:state", why="检查状态。")
            ])
        ]))

    def test_orientation_and_search(self):
        first = read_project(self.data, limit=1)
        self.assertEqual(first["items"][0]["handler"], "submit")
        self.assertGreater(first["total"], len(first["items"]))
        self.assertEqual(first["counts"]["function"], 3)
        self.assertEqual(first["counts"]["class"], 1)
        self.assertEqual(first["counts"]["method"], 2)
        self.assertNotIn("symbols", first)
        self.assertEqual(read_project(self.data, "submit", only="api")["total"], 1)
        self.assertEqual(read_project(self.data, only="table")["items"][0]["name"], "jobs")
        self.assertEqual(read_project(self.data, "job.finish()")["items"][0]["id"], "job.py:4:finish")
        self.assertEqual(read_project(self.data, "work", only="function")["items"][0]["line"], 7)
        self.assertEqual(read_project(self.data, "job.py", start=999)["items"], [])
        self.assertEqual(read_project(self.data, "no-such-name")["total"], 0)

    def test_detail_pages_and_calls(self):
        first = read_project(self.data, target="job.py:4:finish", limit=1)
        self.assertEqual(first["total"], 2)
        self.assertEqual(first["owner"], "local:job")
        self.assertEqual(first["selected"]["signature"], "finish()")
        self.assertEqual(first["items"][0]["kind"], "call")
        second = read_project(self.data, target="job.py:4:finish", start=1, limit=1)
        self.assertEqual({first["items"][0]["who"], second["items"][0]["who"]}, {"work()", "retry()"})
        members = read_project(self.data, target="job.py:1")["items"]
        self.assertEqual(len(members), 3)
        self.assertNotIn("secret-value", json.dumps(members))
        uses = read_project(self.data, target="job.py:3:state")["items"]
        self.assertEqual({s["kind"] for s in uses}, {"read", "write"})
        package = read_project(self.data, target="local:job")["items"]
        self.assertTrue(any(r.get("id") == "function:job.py:7" for r in package))
        self.assertTrue(any(r.get("source") == "local:main" for r in package))
        for kwargs in [dict(start=-1), dict(limit=0), dict(limit=51), dict(target="unknown")]:
            with self.assertRaises(ValueError):
                read_project(self.data, **kwargs)

    def test_guide_only_reuses_real_evidence(self):
        other = deepcopy(self.data)
        annotate(other, {k: v for k, v in self.notes.items() if k != "guide"})
        self.notes["guide"]["paths"][0]["stops"][1].update(file="/wrong/path.py", line=998)
        annotate(self.data, self.notes)
        self.assertEqual(self.data["edges"], other["edges"])
        self.assertEqual(len(self.data["nodes"]), len(other["nodes"]))
        stops = self.data["guide"]["paths"][0]["stops"]
        self.assertEqual([(s["file"], s["line"]) for s in stops],
                         [("main.py", 4), ("job.py", 7), ("job.py", 1), ("job.py", 4), ("job.py", 3)])
        self.assertEqual(stops[3]["memberId"], "job.py:4:finish")
        self.assertEqual(stops[4]["classId"], "job.py:1")
        self.assertEqual(stops[4]["id"], "local:job")
        self.assertEqual(read_project(self.data)["summary"], "任务服务")
        self.assertEqual(read_project(self.data, "处理任务")["items"][0]["id"], "flow:0")
        self.assertEqual(read_project(self.data, target="flow:0")["items"][1]["links"], ["local:job"])
        self.assertNotIn("/wrong/path.py", render(self.data))
        self.assertEqual(next(n for n in self.data["nodes"] if n["id"] == "local:job")["guideSites"][0]["line"], 7)

    def test_invalid_guide_rejected(self):
        for update in [dict(id="missing"), dict(step=True), dict(step=0), dict(step=3), dict(step="1"),
                       dict(id="local:job", step=1), dict(why=" "), dict(why="x"*401)]:
            with self.subTest(update=update), self.assertRaises(ValueError):
                notes = deepcopy(self.notes)
                notes["guide"]["paths"][0]["stops"][0].update(update)
                annotate(deepcopy(self.data), notes)
        for value in [None, [], {}, dict(summary="test", paths=[]), dict(summary="test", paths=[None])]:
            with self.subTest(value=value), self.assertRaises(ValueError):
                annotate(deepcopy(self.data), dict(self.notes, guide=value))

    def test_old_guide_disabled_after_edit(self):
        (self.root / "job.py").write_text("def other(): pass")
        data = graph(self.root)
        annotate(data, self.notes)
        self.assertNotIn("guide", data)
        self.assertTrue(any("导读" in w["message"] for w in data["warnings"]))
        self.assertFalse(any("guideSites" in n for n in data["nodes"]))

    def test_command_summary(self):
        args = [sys.executable, "-B", str(SCRIPTS / "project_map.py"), "--project", str(self.root)]
        report = json.loads(subprocess.check_output(args + ["check", "--summary"]))
        self.assertEqual(report["missingMembers"], 3)
        self.assertEqual(report["missingClasses"], 1)
        self.assertIsInstance(report["missing"], int)
        self.assertIsInstance(report["warnings"], int)
        found = json.loads(subprocess.check_output(args + ["read", "--query", "Job", "--kind", "class"]))
        self.assertEqual(found["items"][0]["id"], "job.py:1")
        for flags in [["--query", "X", "--id", "Y"], ["--id", "Y", "--kind", "class"], ["--limit", "51"]]:
            result = subprocess.run(args + ["read", *flags], capture_output=True)
            self.assertNotEqual(result.returncode, 0)
            self.assertNotIn(b"Traceback", result.stderr)


if __name__ == "__main__":
    unittest.main()
