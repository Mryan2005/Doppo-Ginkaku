"""Check upstream evidence across ordinary functions, methods, attributes and tests."""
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
from project_map import coverage, render


class ImpactTests(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)

    def save(self, name, code):
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(code, encoding="utf-8")

    def test_plain_functions_distinguish_calls_and_references(self):
        self.save("app.py", """import jobs as queue
from jobs import save as write

@app.post("/items")
def add():
    return write()

@app.get("/items")
def list_items():
    return queue.save()

@app.get("/hooks")
def setup():
    register(queue.save)
    subscribe(write)
""")
        self.save("jobs.py", "def save(mode='secret-default'):\n    pass\n")
        data = graph(self.root)
        key = "function:jobs.py:1"
        detail = read_project(data, target=key)
        self.assertEqual(detail["selected"]["signature"], "save(mode=…)")
        self.assertNotIn("secret-default", render(data))
        self.assertEqual([s["kind"] for s in detail["items"]], ["call", "call", "reference", "reference"])
        report = read_project(data, trace=key)
        self.assertEqual(report["directSites"], 2)
        self.assertEqual(report["references"], 2)
        self.assertEqual({r["name"] for r in report["items"]}, {"POST /items", "GET /items"})
        self.assertEqual({r["hops"][0]["line"] for r in report["items"]}, {6, 10})
        self.assertFalse(any(e["kind"] == "call" for e in data["edges"]))

    def test_recursive_diamond_uses_shortest_witness_and_pages(self):
        self.save("app.py", """@app.post("/jobs")
def submit():
    indirect()
    return second()

def indirect():
    return first()

def first():
    return second()

def second():
    first()
    return save()

def save():
    pass
""")
        self.save("tests/test_jobs.py", "from app import first\ndef test_save():\n    first()\n")
        self.save("example.py", "from app import first\ndef test_example():\n    first()\n")
        data = graph(self.root)
        key = "function:app.py:16"
        report = read_project(data, trace=key, limit=1)
        self.assertEqual((report["apis"], report["testCandidates"], report["total"]), (1, 1, 2))
        self.assertEqual(len(report["items"]), 1)
        rows = report["items"] + read_project(data, trace=key, limit=1, start=1)["items"]
        api = next(item for item in rows if item["kind"] == "api")
        self.assertEqual([h["line"] for h in api["hops"]], [4, 14])
        self.assertEqual(next(i["name"] for i in rows if i["kind"] == "test"), "test_save")

    def test_attribute_through_method_and_service_to_route(self):
        self.save("pkg/__init__.py", "")
        self.save("pkg/repo.py", """class Store:
    def __init__(self):
        self.state = 0
    def load(self):
        return self.state
""")
        self.save("pkg/service.py", """from .repo import Store
def read(store: Store):
    return store.load()
""")
        self.save("web.py", """import pkg.service as service
@app.get("/orders")
def orders(request):
    return service.read(request.store)
""")
        self.save("orders_test.py", """from pkg.service import read
class TestOrders:
    def test_query(self, store):
        read(store)
""")
        data = graph(self.root)
        for key in ["pkg/repo.py:3:state", "pkg/repo.py:4:load"]:
            report = read_project(data, trace=key)
            self.assertEqual(report["apis"], 1)
            self.assertEqual(report["testCandidates"], 1)
            route = next(r for r in report["items"] if r["kind"] == "api")
            self.assertEqual(route["name"], "GET /orders")
            self.assertEqual(route["hops"][-1]["target"], key)
            self.assertEqual(route["hops"][-1]["kind"], "read" if key.endswith("state") else "call")
        self.assertEqual(read_project(data, trace="function:web.py:3")["items"][0]["hops"], [])

    def test_rebinding_parameters_and_duplicate_definitions_never_link_by_name(self):
        self.save("a.py", "def store(): pass\n")
        self.save("b.py", "def store(): pass\ndef store(): pass\n")
        self.save("app.py", """from a import store
import b
def shadow(store):
    store()
def conditional(flag):
    if flag:
        store = unknown
    store()
def indirect():
    getattr(b, "store")()
    b.store()
def genuine():
    action = store
    action()
""")
        data = graph(self.root)
        sites = read_project(data, target="function:a.py:1")["items"]
        self.assertEqual([(s["who"], s["kind"]) for s in sites], [
            ("genuine()", "reference"), ("genuine()", "call")])
        for line in (1, 2):
            self.assertEqual(read_project(data, target=f"function:b.py:{line}")["total"], 0)
        for key in ("local:a", "function:unknown.py:99"):
            with self.assertRaises(ValueError):
                read_project(data, trace=key)

    def test_shadowing_a_dotted_import_cannot_invent_an_entry(self):
        self.save("pkg/actions.py", "def save(): pass\n")
        self.save("app.py", """import pkg.actions
@app.post("/ignored")
def bad(pkg):
    pkg.actions.save()
@app.post("/known")
def good():
    pkg.actions.save()
""")
        report = read_project(graph(self.root), trace="function:pkg/actions.py:1")
        self.assertEqual([r["name"] for r in report["items"]], ["POST /known"])

    def test_chain_length_does_not_expand_the_response_without_bound(self):
        self.save("chain.py", '@app.get("/long")\n' +
                  "".join(f"def f{i}(): return f{i+1}()\n" for i in range(16)) +
                  "def f16(): pass\n")
        result = read_project(graph(self.root), trace="function:chain.py:18")
        self.assertEqual(result["apis"], 1)
        self.assertEqual(len(result["items"][0]["hops"]), 12)
        self.assertEqual(result["items"][0]["continueAt"], "function:chain.py:14")

    def test_checked_function_descriptions_and_cli(self):
        self.save("work.py", "def finish(): pass\n")
        self.save("test_work.py", "import work\ndef test_job(): work.finish()\n")
        data = graph(self.root)
        n = next(n for n in data["nodes"] if n["id"] == "local:work")
        key = "function:work.py:1"
        note = dict(id=n["id"], stamp=n["stamp"], what="任务", role="管理任务", functions={key: "完成收尾"})
        annotate(data, [note])
        self.assertEqual(read_project(data, query="收尾")["items"][0]["id"], key)
        self.assertEqual(coverage(data)["missingFunctions"], ["function:test_work.py:2"])
        for value in [None, {key: ""}, {key: "x"*401}, {"function:test_work.py:2": "别处的说明"}]:
            with self.assertRaises(ValueError):
                annotate(graph(self.root), [dict(note, functions=value)])
        self.save("test_work.py", "import work\ndef test_job(): pass\n")
        new = graph(self.root)
        annotate(new, [note])
        self.assertIn(key, coverage(new)["missingFunctions"])
        args = [sys.executable, "-B", str(SCRIPTS / "project_map.py"), "--project", str(self.root), "read"]
        result = json.loads(subprocess.check_output(args + ["--impact", key]))
        self.assertEqual(result["total"], 0)
        for bad in [["--kind", "method"], ["--id", key], ["--query", "finish"]]:
            self.assertNotEqual(subprocess.run(args+["--impact", key, *bad], capture_output=True).returncode, 0)
