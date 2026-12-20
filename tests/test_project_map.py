"""Exercise the static scanner, SQL display, AI annotations and local viewer protocol."""
import http.client
import json
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from threading import Thread
import unittest
from unittest.mock import patch

SCRIPTS = Path(__file__).resolve().parents[1] / "plugins/software-development-framework/skills/project-map/scripts"
sys.path.insert(0, str(SCRIPTS))

from pm_graph import annotate, explain_inputs, graph
from project_map import Snapshot, coverage, export, make_server, render


class ProjectMapTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name) / "sample"
        self.root.mkdir()

    def save(self, name, content):
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")
        return path

    def nodes(self, **kwargs):
        self.data = graph(self.root, **kwargs)
        return {n["id"]: n for n in self.data["nodes"]}

    def test_no_execution_or_dependency_download(self):
        self.save("app.py", "import os\nimport flask_cors as cors\n__import__(dynamic_name)\nraise SystemExit()")
        self.save("setup.py", 'raise RuntimeError()\nsetup(install_requires=["ignored==2"])')
        self.save("x.py", "if broken")
        self.save("requirements.txt", "unused==1.0\nsecret @ https://user:password@localhost/foo.whl")
        self.save("node_modules/evil.py", "import never")
        self.save(".venv/lib/python3.11/site-packages/not_local.py", "import never")
        outside = self.root.parent / "outside.py"
        outside.write_text("import never")
        (self.root / "link.py").symlink_to(outside)
        with patch("pm_packages.public_release", side_effect=AssertionError("network")):
            nodes = self.nodes()
        self.assertTrue(nodes["dist:unused"]["declaredOnly"])
        self.assertIn("dist:ignored", nodes)
        self.assertIn("stdlib:os", nodes)
        self.assertIn("dist:flask-cors", nodes)
        self.assertNotIn("dist:never", nodes)
        self.assertNotIn("password", json.dumps(self.data))
        self.assertEqual(len(self.data["warnings"]), 2)
        self.assertTrue(all(n["layers"] == [3] for n in nodes.values()))

    def test_relative_imports_local_shadowing_and_metadata_alias(self):
        self.save("pkg/__init__.py", "")
        self.save("pkg/util.py", "from . import other\nimport json\nimport alias")
        self.save("pkg/other.py", "")
        self.save("json.py", "")
        for suffix in ("one", "two"):
            base = ".venv/lib/python3.11/site-packages/pkg" + suffix + ".dist-info/"
            self.save(base + "top_level.txt", "alias")
            self.save(base + "METADATA", "Name: pkg" + suffix + "\nVersion: 1.0\n")
        nodes = self.nodes()
        self.assertIn("unknown:alias", nodes)
        self.assertIn("local:json", nodes)
        self.assertNotIn("stdlib:json", nodes)
        self.assertNotIn("dist:other", nodes)
        self.assertFalse(any(e["source"] == e["target"] for e in self.data["edges"]))

    def test_public_versions_are_opt_in_and_conflicts_respect_scope(self):
        self.save("main/requirements.txt", "alpha==1\nbeta==2\n")
        self.save("other/requirements.txt", "gamma==4\n")
        self.save("app.py", "import alpha")
        with patch("pm_packages.public_release", return_value=("A", ["beta<2", "gamma<4", "extra-lib; extra == 'docs'"])) as call:
            nodes = self.nodes(allowed={("alpha", "1"), ("beta", "7")})
        call.assert_called_once_with("alpha", "1")
        self.assertNotIn("dist:extra-lib", nodes)
        conflicts = coverage(self.data)["conflicts"]
        self.assertEqual([(e["target"], e["file"], e["line"]) for e in conflicts],
                         [("dist:beta", "main/requirements.txt", 2)])
        self.assertEqual(nodes["dist:alpha"]["summary"], "A")

    def test_lockfile_and_transitive_dependency_cycle(self):
        self.save("pyproject.toml", '[project]\nname="app"\ndependencies=["alpha"]')
        self.save("uv.lock", """[[package]]
name = "alpha"
version = "1.1"
dependencies = [{name="beta"}]
[[package]]
name = "beta"
version = "2"
dependencies = [{name="alpha"},{name="sub"}]
""")
        nodes = self.nodes()
        self.assertEqual(len(self.data["edges"]), 3)
        self.assertIn("dist:sub", nodes)

    def test_api_methods_handlers_and_handles(self):
        self.save("app.py", """import sqlite3 as db
@app.route('/notes', methods=['POST'])
def save():
    values = request.get_json()
    if 'name' not in values:
        return jsonify({'error':'no name'}), 400
    conn = db.connect("private-host")
    conn.cursor()
    active = values.get("active", True)
    return jsonify({'ok':True}), 201

@app.get('/notes')
def index():
    return request.args.get("page")

@app.get('/notes/<int:key>')
def lookup(key):
    return request.headers.get("Accept")
""")
        nodes = self.nodes()
        routes = {n["name"]: n["api"] for n in nodes.values() if n["kind"] == "api"}
        self.assertEqual(routes["POST /notes"]["handler"], "save")
        self.assertEqual(routes["POST /notes"]["required"], ["name"])
        self.assertEqual(routes["POST /notes"]["statuses"], [201, 400])
        self.assertEqual(routes["POST /notes"]["types"], {"active":"bool"})
        self.assertEqual(routes["GET /notes"]["query"], ["page"])
        self.assertEqual(routes["GET /notes/<int:key>"]["routeArgs"], ["key"])
        self.assertEqual(routes["GET /notes/<int:key>"]["headers"], ["Accept"])
        self.assertEqual({n["name"] for n in nodes.values() if n["room"] == "接口句柄"},
                         {"sqlite3 连接", "数据库游标"})
        self.assertNotIn("private-host", render(self.data))

    def test_inline_ddl_is_multiline_and_does_not_split_nested_commas(self):
        self.save("schema.sql", """CREATE TABLE account (id INTEGER PRIMARY KEY);
CREATE TABLE [dbo].[invoice] (id INT, amount DECIMAL(10, 2) CHECK (amount in (1,2)), memo TEXT DEFAULT 'private, -- data', PRIMARY KEY (id, amount), FOREIGN KEY (id) REFERENCES account(id) ON DELETE CASCADE ON UPDATE CASCADE);
INSERT INTO dbo.invoice VALUES (1, 1, 'private-row');
""")
        table = self.nodes()["table:dbo.invoice"]
        self.assertEqual(table["ddl"].splitlines(), [
            "CREATE TABLE [dbo].[invoice] (",
            "  id INT,",
            "  amount DECIMAL(10, 2) CHECK (amount in (1,2)),",
            "  memo TEXT DEFAULT '<已隐藏>',",
            "  PRIMARY KEY (id, amount),",
            "  FOREIGN KEY (id)",
            "    REFERENCES account(id)",
            "    ON DELETE CASCADE",
            "    ON UPDATE CASCADE",
            ");",
        ])
        self.assertEqual(coverage(self.data)["tables"], 2)
        self.assertEqual(self.data["edges"][0]["target"], "table:account")
        self.assertNotIn("private", json.dumps(self.data))

    def test_real_main_guard_ddl_and_multiple_definitions(self):
        self.save("run.py", """if __name__ == "__main__":
    conn.execute("CREATE TABLE people(id INT, name TEXT)")
""")
        self.save("next.sql", "CREATE TABLE people (id INT, age INT);")
        table = self.nodes()["table:people"]
        self.assertIn("多份定义", table["ddlType"])
        self.assertIn(");\n\nCREATE TABLE people (\n", table["ddl"])
        self.assertEqual(len(table["evidence"]), 2)

    def test_sql_priority_and_unknowns(self):
        self.save("models.py", """class User:
    __tablename__ = 'users'
    id = Column(Integer, primary_key=True)
    name = Column(String(40), nullable=False)
class Other:
    __tablename__ = 'other'
    name = mapped_column(Unknown)
sql = 'SELECT * FROM sales.users WHERE id=1'
""")
        nodes = self.nodes()
        self.assertIn("id INTEGER PRIMARY KEY,\n  name VARCHAR(40) NOT NULL", nodes["table:users"]["ddl"])
        self.assertIn("ORM", nodes["table:users"]["ddlType"])
        self.assertIn("类型未知", nodes["table:other"]["ddl"])
        self.assertIn("未找到字段", nodes["table:sales.users"]["ddl"])
        self.save("users.sql", "CREATE TABLE users (id INTEGER PRIMARY KEY, handle TEXT);")
        source = self.nodes()["table:users"]
        self.assertIn("源码 DDL", source["ddlType"])
        self.assertNotIn("VARCHAR", source["ddl"])
        self.assertIn("\n  handle TEXT\n);", source["ddl"])

    def test_composite_jpa_keys_and_explicit_cascades(self):
        self.save("User.java", '@Entity @Table(name="users") class User { @Id private Long id; }')
        self.save("Key.java", '@Embeddable class Key { private Long userId; private String stamp; }')
        self.save("Note.java", """@Entity @Table(name="notes") class Note {
    @EmbeddedId private Key key;
    @MapsId("userId") @JoinColumn(name = "user_id")
    @OnDelete(action = OnDeleteAction.CASCADE) private User user;
    @Column(length = 48) private String title;
}""")
        n = self.nodes()["table:notes"]
        self.assertIn("JPA", n["ddlType"])
        self.assertIn("PRIMARY KEY (user_id, stamp)", n["ddl"])
        self.assertIn("title VARCHAR(48)", n["ddl"])
        self.assertIn("FOREIGN KEY (user_id)\n    REFERENCES users(id)\n    ON DELETE CASCADE", n["ddl"])
        self.assertEqual(n["layers"], [2])
        self.assertTrue(any(e["file"] == "Key.java" for e in n["evidence"]))

    def test_flow_links_and_stale_evidence(self):
        self.save("app.py", "@app.post('/save')\ndef save():\n    return 1\n")
        data = graph(self.root)
        notes = {"architecture": data["architecture"]["stamp"], "business": [
            dict(name="保存", room="记录", summary="处理保存", steps=[
                dict(file="app.py", line=2, text="保存请求", links=["api:app.py:1:POST", "local:app"])])],
            "notes": [dict(id=n["id"], stamp=n["stamp"], what="入口", role="保存") for n in explain_inputs(data)]}
        annotate(data, notes)
        self.assertFalse(coverage(data)["missing"])
        self.assertEqual(data["nodes"][-1]["layers"], [1])
        self.assertEqual([(e["source"],e["target"]) for e in data["edges"] if e["kind"] == "business"],
                         [("api:app.py:1:POST", "flow:0"), ("flow:0","local:app")])
        self.assertEqual(len(list(explain_inputs(data))), 2)
        step = notes["business"][0]["steps"][0]
        for invalid in ({"line": 77}, {"file": "../outside.py"}, {"links": ["missing"]}):
            with self.assertRaises(ValueError), patch.dict(step, invalid):
                annotate(graph(self.root), notes)
        self.save("app.py", "@app.post('/save')\ndef save():\n    return 2\n")
        changed = graph(self.root)
        annotate(changed, notes)
        self.assertEqual(coverage(changed)["flows"], 0)
        self.assertEqual(len(coverage(changed)["missing"]), 2)

    def test_html_is_self_contained_and_does_not_overwrite_user_html(self):
        self.save("app.py", "import os")
        snapshot = Snapshot(self.root, set(), None)
        snapshot.data["project"] = "</script><script>alert('unexpected')</script>"
        page = render(snapshot.data)
        self.assertNotIn(snapshot.data["project"], page)
        self.assertNotIn('<script src=', page)
        self.assertNotIn("/*PROJECT_DATA*/", page)
        self.assertIn('"live":false', page)
        target = self.save("page.html", "<p>original</p>")
        with self.assertRaises(ValueError):
            export(snapshot, target)
        self.assertEqual(target.read_text(), "<p>original</p>")

    def test_live_poll_export_and_invalid_paths(self):
        self.save("app.py", "import os")
        server, url = make_server(Snapshot(self.root, set(), None))
        worker = Thread(target=server.serve_forever, daemon=True)
        worker.start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        conn = http.client.HTTPConnection(*server.server_address, timeout=4)
        self.addCleanup(conn.close)
        path = "/" + url.split("/", 3)[-1]

        def get(endpoint, headers=None):
            conn.request("GET", endpoint, headers=headers or {})
            response = conn.getresponse()
            return response.status, response.getheader("ETag"), response.read()

        self.assertEqual(get("/")[0], 404)
        self.assertEqual(get(path, {"Host": "example.com"})[0], 403)
        self.assertEqual(get(path + "../app.py")[0], 404)
        self.assertIn(b'"live":true', get(path)[2])
        status, tag, payload = get(path + "graph")
        self.assertEqual(status, 200)
        self.assertNotIn("architecture", json.loads(payload))
        self.assertEqual(get(path + "graph", {"If-None-Match": tag})[0], 304)
        self.save("app.py", "import sqlite3")
        status, updated, payload = get(path + "graph", {"If-None-Match": tag})
        self.assertNotEqual(tag, updated)
        self.assertIn(b"stdlib:sqlite3", payload)
        self.assertIn(b'"live":false', get(path + "export")[2])

    def test_scan_is_read_only_and_default_export_is_outside_project(self):
        self.save("app.py", "import os")
        home = self.root.parent / "codex"
        args = [sys.executable, "-B", str(SCRIPTS/"project_map.py"), "--project", str(self.root)]
        env = {**os.environ, "CODEX_HOME": str(home)}
        before = list(self.root.rglob("*"))
        result = subprocess.run(args + ["scan"], capture_output=True, check=True, env=env)
        self.assertEqual(json.loads(result.stdout)["files"], 1)
        self.assertFalse(home.exists())
        path = subprocess.check_output(args + ["export"], env=env, text=True).strip()
        self.assertTrue(Path(path).is_relative_to(home))
        self.assertTrue(Path(path).is_file())
        self.assertEqual(before, list(self.root.rglob("*")))
