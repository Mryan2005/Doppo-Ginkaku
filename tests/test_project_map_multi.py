"""Multi-root map fixtures use no checkout, credentials or running services."""
import json
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from threading import Thread
import unittest
from urllib.request import urlopen

SCRIPTS = Path(__file__).resolve().parents[1] / "plugins/software-development-framework/skills/project-map/scripts"
sys.path.insert(0, str(SCRIPTS))

from pm_multi import MultiSnapshot
from pm_reading import read_project
from project_map import default_output, make_server, render


def fixture(base):
    roots = [base / name for name in ("词典前端", "词典服务", "公共组件")]
    web, api, shared = roots
    for root in roots:
        root.mkdir()
    (web / "favorites.ts").write_text("""export function addFavorite(word: string) {
    return fetch('/favorites', {method: 'POST', body: JSON.stringify({word})});
}
""", encoding="utf-8")
    (web / "search.ts").write_text("export const lookup = () => fetch('/words?q=private-query');\n", encoding="utf-8")
    (api / "main.py").write_text("""from fastapi import FastAPI
from dataclasses import dataclass
from dictionary_core import normalize

app = FastAPI()

@dataclass
class Favorite:
    word: str

@app.post("/favorites")
def save(item: Favorite) -> Favorite:
    return item

@app.get("/words")
def lookup(q: str):
    return {"word": normalize(q)}
""", encoding="utf-8")
    (api / "pyproject.toml").write_text("""[project]
name = "dictionary-service"
dependencies = ["dictionary-core"]
[tool.uv.sources]
dictionary-core = { path = "../公共组件", editable = true }
""", encoding="utf-8")
    (api / "tables.sql").write_text("CREATE TABLE favorites (id INTEGER PRIMARY KEY, word TEXT);\n")
    (shared / "dictionary_core.py").write_text("def normalize(word):\n    return word.strip()\n")
    return roots


def cross(data):
    return [(e["source"], e["target"]) for e in data["edges"] if e.get("crossProject")]


def annotated(roots):
    snapshot = MultiSnapshot(roots)
    flow = dict(room="查词", name="规范化查询词", summary="接收查询词，去掉首尾空白后返回。",
                steps=[dict(file="词典服务/main.py", line=16, text="读取查询参数 q。",
                            links=["p2:api:main.py:15:GET"]),
                       dict(file="词典服务/main.py", line=17, text="调用 normalize 并将结果放入 word。",
                            links=["p2:local:main"])])
    notes = roots[0].parent / "annotation.json"
    notes.write_text(json.dumps(dict(architecture=snapshot.data["architecture"]["stamp"], business=[flow])))
    return MultiSnapshot(roots, notes=notes).data


class MultiMapTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.base = Path(tmp.name)
        self.roots = fixture(self.base)
        self.web, self.api, self.shared = self.roots

    def cli(self, *args, success=True):
        targets = [arg for root in self.roots for arg in ("--project", str(root))]
        result = subprocess.run([sys.executable, "-B", str(SCRIPTS / "project_map.py"), *targets, *args],
                                capture_output=True, text=True, env=dict(os.environ, CODEX_HOME=str(self.base / "state")))
        self.assertEqual(result.returncode == 0, success, result.stderr)
        return result.stdout.strip() if success else result.stderr

    def test_http_import_dto_and_output(self):
        data = json.loads(self.cli("scan"))
        self.assertEqual(len(data["projects"]), 3)
        self.assertCountEqual(cross(data), [
            ("p1:local:favorites.ts", "p2:api:main.py:11:POST"),
            ("p1:local:search.ts", "p2:api:main.py:15:GET"),
            ("p2:local:main", "p3:local:dictionary_core")])
        result = json.loads(self.cli("read", "--id", "p1:local:search.ts"))
        self.assertTrue(any(i.get("target") == "p2:api:main.py:15:GET" for i in result["items"]))
        self.assertTrue(any(t["source"] == "p1:local:favorites.ts" and t["kind"] == "request"
                            for t in data["architecture"]["transfers"]))
        self.assertFalse((self.base / "state").exists())
        output = Path(self.cli("html", "--view", "2d"))
        self.assertNotEqual(output, default_output(self.web, direct=True))
        page = output.read_text(encoding="utf-8")
        self.assertIn('data-map-view="2d"', page)
        self.assertNotIn(str(self.base), page)
        self.assertNotIn("private-query", page)
        self.assertIn("requires a single", self.cli("analyze", success=False))
        self.assertIn("single --github", self.cli("html", "--github", "org/r@" + "a"*40, success=False))

    def test_ambiguous_and_shadowed_requests_and_changed_target(self):
        (self.web / "ignore.ts").write_text("""function local(fetch) { return fetch('/words'); }
fetch('https://example.org/words'); fetch(url); fetch('/words', {method: 'POST'});
""")
        snapshot = MultiSnapshot(self.roots)
        self.assertEqual(len(cross(snapshot.data)), 3)
        before = snapshot.data["architecture"]["stamp"]
        snapshot.refresh()
        self.assertEqual(snapshot.revision, 1)
        (self.shared / "main.py").write_text('@app.get("/words")\ndef lookup(): pass\n')
        snapshot.refresh()
        self.assertEqual(snapshot.revision, 2)
        self.assertNotEqual(snapshot.data["architecture"]["stamp"], before)
        self.assertFalse(any("search.ts" in key for key, _ in cross(snapshot.data)))
        self.assertTrue(any("匹配多个" in w["message"] for w in snapshot.data["warnings"]))
        (self.shared / "main.py").unlink()
        (self.api / "pyproject.toml").unlink()
        snapshot.refresh()
        self.assertEqual(len(cross(snapshot.data)), 2)
        self.assertFalse(any("dictionary_core" in target for _, target in cross(snapshot.data)))

    def test_business_flow_and_live_refresh(self):
        data = annotated(self.roots)
        flow = next(n for n in data["nodes"] if n["kind"] == "flow")
        self.assertEqual(flow["projectName"], "词典服务")
        self.assertEqual(flow["room"], "词典服务 · 查词")
        self.assertEqual(len(cross(data)), 3)
        snapshot = MultiSnapshot(self.roots)
        server, url = make_server(snapshot, view="2d")
        thread = Thread(target=server.serve_forever, daemon=True)
        with server:
            thread.start()
            try:
                with urlopen(url + "graph", timeout=5) as response:
                    self.assertEqual(len(cross(json.load(response))), 3)
                    tag = response.headers["ETag"]
                (self.web / "search.ts").unlink()
                with urlopen(url + "graph", timeout=5) as response:
                    self.assertNotEqual(response.headers["ETag"], tag)
                    self.assertEqual(len(cross(json.load(response))), 2)
                with urlopen(url + "export/2d", timeout=5) as response:
                    page = response.read()
                    self.assertNotIn(b"p1:local:search.ts", page)
                    self.assertIn(b"p1:local:favorites.ts", page)
            finally:
                server.shutdown()
                thread.join()

    def test_project_isolation_and_references(self):
        one = self.web / "same"
        two = self.api / "same"
        for root in (one, two):
            root.mkdir()
            (root / "models.py").write_text("""class Parent:
    def show(self): pass
class Child(Parent):
    def go(self): self.show()
@app.get('/health')
def health(): return 1
""")
            (root / "db.sql").write_text("CREATE TABLE records (id INTEGER);")
        data = MultiSnapshot([self.web, one, two]).data
        self.assertEqual(len(set(p["name"] for p in data["projects"])), 3)
        self.assertEqual(sum(n["kind"] == "table" for n in data["nodes"]), 2)
        self.assertFalse(cross(data))
        self.assertEqual(len({n["id"] for n in data["nodes"]}), len(data["nodes"]))
        for node in data["nodes"]:
            if not node.get("classes"):
                continue
            parent, child = node["classes"]
            self.assertEqual(child["baseIds"]["Parent"], parent["id"])
            self.assertEqual(parent["methods"][0]["uses"][0]["callerId"], child["methods"][0]["id"])
            fn = node["functions"][0]
            self.assertEqual(fn["apiIds"], [node["projectId"] + ":api:models.py:5:GET"])
            self.assertEqual(read_project(data, target=fn["id"])["owner"], node["id"])
        with self.assertRaisesRegex(ValueError, "duplicate project"):
            MultiSnapshot([one, one])

    def test_reviewed_cross_links_require_current_source(self):
        data = MultiSnapshot(self.roots).data
        link = dict(source="p2:local:main", target="p3:local:dictionary_core",
                    file="词典服务/main.py", line=16, label="归一化查询词")
        notes = self.base / "notes.json"
        payload = dict(architecture=data["architecture"]["stamp"], links=[link])
        notes.write_text(json.dumps(payload))
        snap = MultiSnapshot(self.roots, notes=notes)
        self.assertTrue(any(e["kind"] == "cross" for e in snap.data["edges"]))
        for patch in (dict(target="missing"), dict(line=200), dict(file="公共组件/dictionary_core.py", line=1),
                      dict(target="p2:table:favorites")):
            notes.write_text(json.dumps(dict(payload, links=[{**link, **patch}])))
            with self.assertRaises(ValueError):
                snap.refresh()
        notes.write_text(json.dumps(payload))
        (self.api / "main.py").write_text("# changed\n")
        snap.refresh()
        self.assertFalse(any(e["kind"] == "cross" for e in snap.data["edges"]))
        self.assertIn("已停用", snap.data["warnings"][-1]["message"])


if __name__ == "__main__":
    if sys.argv[1:] == ["--demo"]:
        with TemporaryDirectory() as folder:
            print(render(annotated(fixture(Path(folder))), view="2d"))
    else:
        unittest.main()
