"""Exercise the static scanner, SQL display, AI annotations and local viewer protocol."""
import argparse
import http.client
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory
from threading import Thread
import unittest
from unittest.mock import patch

SCRIPTS = Path(__file__).resolve().parents[1] / "plugins/software-development-framework/skills/project-map/scripts"
sys.path.insert(0, str(SCRIPTS))

from pm_arch import chart_steps
from pm_graph import annotate, explain_inputs, graph
from project_map import Snapshot, coverage, export, github_source, make_server, render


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

    def test_api_methods_and_database_resources_are_separate(self):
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
        self.assertNotIn("接口句柄", {n["room"] for n in nodes.values()})
        self.assertIn("stdlib:sqlite3", nodes)
        self.assertNotIn("private-host", render(self.data))

    def test_only_receiving_window_contracts_are_interfaces(self):
        self.save("viewer.py", """from PySide6.QtWidgets import QWidget
from win32con import WM_COPYDATA
class Search(QWidget):
    def nativeEvent(self, event_type, message):
        msg = MSG.from_address(int(message))
        if msg.message == WM_COPYDATA:
            return self.accept(msg)
        if msg.message == WM_PAINT:
            return False, 0

def WndProc(hwnd, uMsg, wp, lp):
    if uMsg == 0x4A:
        return receive()
""")
        nodes = self.nodes()
        windows = [n for n in nodes.values() if n["kind"] == "handle"]
        self.assertEqual(len(windows), 2)
        self.assertEqual({n["handle"]["handler"] for n in windows}, {"Search.nativeEvent", "WndProc"})
        self.assertTrue(all(n["name"] == "WM_COPYDATA" and n["layers"] == [0]
                            and n["room"] == "接口句柄" and n["handle"]["type"] == "HWND" for n in windows))
        self.assertEqual(windows[0]["evidence"][0]["line"], 6)
        self.assertIn("local:viewer", [e["target"] for e in self.data["edges"] if e["kind"] == "receiver"])
        self.assertEqual(nodes["dist:pyside6"]["layers"], [3])
        step = dict(file="viewer.py", line=7, text="接收查询", links=[windows[0]["id"]])
        annotate(self.data, {"architecture": self.data["architecture"]["stamp"], "business": [
            dict(name="查询", room="检索", summary="处理窗口请求", steps=[step])]})
        self.assertEqual(self.data["edges"][-1]["source"], windows[0]["id"])
        self.assertEqual(self.data["edges"][-1]["target"], "flow:0")

    def test_ignore_outgoing_messages_internal_qt_and_os_resources(self):
        self.save("ordinary.py", """from PyQt6.QtWidgets import QPushButton
import multiprocessing, subprocess, sqlite3, pymssql, pyodbc, sqlalchemy, threading, socket
btn = QPushButton("go")
btn.clicked.connect(onClick)
SendMessage(btn.winId(), WM_COPYDATA, 0, pointer)
conn = sqlite3.connect('private')
conn.cursor()
pymssql.connect()
pyodbc.connect()
sqlalchemy.create_engine()
multiprocessing.Queue()
subprocess.Popen()
open('a')
socket.socket()
threading.Lock()
""")
        self.save("sender.cpp", """void send() { SendMessage(hwnd, WM_COPYDATA, 0, p); }
bool View::nativeEvent(QByteArray name, void *message, qintptr *result) {
    if (m->message == WM_PAINT) return paint();
    switch (state) { case WM_COPYDATA: return false; }
    // if (msg->message == WM_COPYDATA) return true;
    return false;
}
Q_INVOKABLE void changeState();
extern "C" int private_fn(DocumentHandle h);
__declspec(dllimport) void imported(DocumentHandle h);
Q_DECL_EXPORT int ordinary(int value);
Q_DECL_EXPORT void submit(const char *text, void *data);
Q_DECL_EXPORT void callback(void *ctx);
""")
        self.assertFalse(any(n["kind"] == "handle" for n in self.nodes().values()))

    def test_qt_and_win32_window_cases_use_receiving_branch_and_native_source(self):
        self.save("protocol.h", "#define WM_LOOKUP (WM_APP + 7)\n")
        self.save("bridge.cpp", """#include "protocol.h"
bool Window::nativeEvent(const QByteArray &kind, void *message, qintptr *result) {
    auto msg = static_cast<MSG *>(message);
    switch (msg->message) {
    case WM_COPYDATA: return true;
    case WM_PAINT: return false;
    }
}
LRESULT CALLBACK SearchWndProc(HWND hwnd, UINT msg, WPARAM wp, LPARAM lp) {
    if (msg == WM_LOOKUP) return 1;
    return 0;
}
""")
        handles = {n["name"]: n for n in self.nodes().values() if n["kind"] == "handle"}
        self.assertEqual(set(handles), {"WM_COPYDATA", "WM_LOOKUP"})
        self.assertEqual(handles["WM_COPYDATA"]["handle"]["handler"], "Window::nativeEvent")
        self.assertEqual(handles["WM_COPYDATA"]["evidence"][0]["line"], 5)
        self.assertEqual(handles["WM_LOOKUP"]["handle"]["value"], "WM_APP + 7")
        self.assertEqual(handles["WM_LOOKUP"]["handle"]["receiver"], "Win32")
        self.assertEqual(self.data["nativeFiles"], 2)
        self.assertEqual(coverage(self.data)["handles"], 2)

    def test_object_exports_and_lifecycle_without_creating_a_library(self):
        self.save("visibility.hpp", "#define BOOK_API Q_DECL_EXPORT\n")
        self.save("book.h", """#include "visibility.hpp"
typedef struct Book *BookHandle;
extern "C" BOOK_API BookHandle book_create();
BOOK_API int book_query(
    BookHandle handle, const char *word);
BOOK_API void book_destroy(BookHandle handle);
__declspec(dllexport) int total(void* handle);
__attribute__((visibility("default"))) int count(BookHandle handle);
static const char *s = "BOOK_API void phantom(BookHandle h);";
/* BOOK_API void hidden(BookHandle h); */
""")
        rows = {n["name"]: n for n in self.nodes().values()}
        self.assertEqual(set(rows), {"book_query()", "book_destroy()", "total()", "count()"})
        op = rows["book_query()"]["handle"]
        self.assertEqual(op["mode"], "object")
        self.assertEqual(op["argument"], "BookHandle handle")
        self.assertEqual(op["parameters"], ["BookHandle handle", "const char *word"])
        self.assertEqual(op["factories"], [dict(file="book.h", line=3, function="book_create")])
        self.assertEqual(op["releases"][0]["function"], "book_destroy")
        closing = rows["book_destroy()"]
        self.assertEqual(closing["handle"]["releases"], op["releases"])
        self.assertEqual(len(closing["evidence"]), 2)
        self.assertEqual(coverage(self.data)["handles"], 4)
        self.assertEqual(next(explain_inputs(self.data))["handle"]["type"], "BookHandle")
        self.assertNotIn("phantom", render(self.data))

    def test_exported_opaque_type_and_repeated_declaration(self):
        self.save("include/api.h", """typedef struct Engine *engine_t;
#define DICT_EXPORT __declspec(dllexport)
DICT_EXPORT engine_t engine_open();
DICT_EXPORT int lookup(engine_t engine, const char *word);
DICT_EXPORT void engine_close(engine_t engine);
""")
        self.save("engine.cpp", """#include "api.h"
DICT_EXPORT int lookup(engine_t instance, const char *name) { return 0; }
DICT_EXPORT int extra(engine_t instance) { return 1; }
""")
        entries = [n for n in self.nodes().values() if n["kind"] == "handle"]
        self.assertCountEqual([n["name"] for n in entries], ["lookup()", "engine_close()", "extra()"])
        for n in entries:
            self.assertEqual(n["handle"]["type"], "engine_t")
            self.assertEqual(n["handle"]["factories"][0]["file"], "include/api.h")
            self.assertEqual(n["handle"]["releases"][0]["function"], "engine_close")

    def test_custom_window_contracts_hide_registration_strings_and_ignore_nested_switch(self):
        self.save("window.py", """from PyQt6.QtCore import QAbstractNativeEventFilter
from win32gui import RegisterWindowMessage
LOOKUP = RegisterWindowMessage("private-app-name")
class Filter(QAbstractNativeEventFilter):
    def nativeEventFilter(self, kind, message):
        msg = MSG.from_address(int(message))
        if LOOKUP == msg.message: return True, 1
        def unrelated():
            return other.message == WM_COPYDATA
        return False, 0
""")
        self.save("window.cpp", """bool Search::nativeEvent(QByteArray kind, void *message, qintptr *result) {
    auto msg = static_cast<MSG *>(message);
    switch (msg->message) {
      case 0x004A: return true;
      default: switch (state) { case WM_APP + 3: break; }
    }
    return false;
}
""")
        entries = [n for n in self.nodes().values() if n["kind"] == "handle"]
        self.assertCountEqual([n["name"] for n in entries], ["LOOKUP", "WM_COPYDATA"])
        self.assertNotIn("private-app-name", render(self.data))
        self.assertEqual({n["handle"]["receiver"] for n in entries}, {"Qt"})
        self.assertEqual({n["handle"]["handler"] for n in entries},
                         {"Filter.nativeEventFilter", "Search::nativeEvent"})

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

    def test_source_locations_track_physical_sql_lines(self):
        self.save("schema.sql", """CREATE TABLE account (id INT PRIMARY KEY);
CREATE TABLE address (
    owner INT,
    FOREIGN KEY (owner)
        REFERENCES account(id)
);
""")
        self.save("lookup.py", r'query = "SELECT id\nFROM account"')
        self.save("search.py", 'query = """SELECT id\nFROM account"""')
        self.nodes()
        links = {e["file"]: e["line"] for e in self.data["edges"] if e["target"] == "table:account"}
        self.assertEqual(links, {"schema.sql": 5, "lookup.py": 1, "search.py": 2})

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
        self.save("Key.java", '@Embeddable\n@Data\npublic class Key { private Long userId; private String stamp; }')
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
        self.assertIn(dict(file="Key.java", line=3, role="嵌入式主键"), n["evidence"])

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

    def test_legacy_flow_follows_order_without_guessing_branches(self):
        steps = [dict(file="f", line=1, text="是否重复？"), dict(file="f", line=2, text="检查")]
        chart = chart_steps(steps, {"f": 2})
        self.assertEqual(chart[0]["next"], [{"to": 2, "label": ""}])
        self.assertEqual(chart[1]["next"], [])
        self.assertEqual(chart[0]["title"], steps[0]["text"])
        self.assertNotIn("next", steps[0])

    def test_flow_branches_join_and_retry_without_changing_package_graph(self):
        self.save("app.py", "def send():\n    pass")
        data = graph(self.root)
        step = dict(file="app.py", line=1, text="发送消息")
        steps = [
            dict(step, title="缓存命中？", next=[dict(to=2, label="命中"), dict(to=3, label="未命中")]),
            dict(step, next=[dict(to=4)]), step,
            dict(step, next=[dict(to=1, label="重试"), dict(to=5, label="成功"), dict(to=6, label="失败")]),
            dict(step, next=[], outcome="success"), dict(step, outcome="failure")]
        flow = dict(room="通知", name="发送", summary="按需查询", steps=steps)
        annotate(data, dict(architecture=data["architecture"]["stamp"], business=[flow]))
        self.assertEqual(data["edges"], [])
        result = data["nodes"][-1]["evidence"]
        self.assertEqual(result[1]["next"], result[2]["next"])
        self.assertEqual(result[3]["next"], steps[3]["next"])
        self.assertFalse(result[4]["next"])
        self.assertEqual([s["outcome"] for s in result[-2:]], ["success", "failure"])

    def test_flow_rejects_invalid_paths_before_attaching_any_edges(self):
        self.save("app.py", "pass")
        data = graph(self.root)
        step = dict(file="app.py", line=1, text="发送", links=["local:app"])
        flow = dict(room="通知", name="发送", summary="提交消息", steps=[step])
        invalid = [
            {"next": []}, {"next": None}, {"next": [1]}, {"title": " "}, {"outcome": "success"},
        ]
        invalid.extend({"next": [dict(to=n)]} for n in (0, 1, 4, "2", True))
        invalid.extend([
            {"next": [dict(to=2, label="有"), dict(to=2, label="无")]},
            {"next": [dict(to=2, label="有"), dict(to=3, label=" 有 ")]},
            {"next": [dict(to=2), dict(to=3, label="无")]},
            {"next": [dict(to=2, label=42)]},
        ])
        for bad in invalid:
            other = dict(flow, steps=[dict(step, **bad), step, step])
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                annotate(data, dict(architecture=data["architecture"]["stamp"], business=[flow, other]))
            self.assertEqual(data["edges"], [])
            self.assertEqual(coverage(data)["flows"], 0)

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

    def test_pinned_source_links_are_export_only_and_opt_in(self):
        self.save("server.py", "import os\n")
        self.save(".git/config", 'url = https://private-token@example.invalid/secret/project')
        snapshot = Snapshot(self.root, set(), None)
        target = self.root.parent / "snapshot.html"
        sha = "a1" * 20
        base = github_source("example/map@" + sha)
        self.assertEqual(base, "https://github.com/example/map/blob/" + sha)
        export(snapshot, target, github=base)
        page = target.read_text(encoding="utf-8")
        self.assertIn(base, page)
        self.assertNotIn("private-token", page)
        self.assertNotIn(str(self.root), page)
        self.assertNotIn(base, render(snapshot.data))
        self.assertNotIn(base, render(snapshot.data, live=True))
        for ref in ("name/map@main", "name/map@abc", "../repo@" + sha, "user/..@" + sha,
                    "https://example.invalid/map@" + sha, "user/repo?a=b@" + sha):
            with self.subTest(ref=ref), self.assertRaises(argparse.ArgumentTypeError):
                github_source(ref)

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
        self.assertIn(b'data-map-view="3d"', get(path)[2])
        for mode in ("2d", "3d"):
            status, _, body = get(path + "export/" + mode)
            self.assertEqual(status, 200)
            self.assertIn(b'"live":false', body)
            self.assertIn(f'data-map-view="{mode}"'.encode(), body)
        self.assertEqual(get(path + "export/other")[0], 404)

    def test_plan_is_an_offline_view_of_the_same_source_data(self):
        self.save("app.py", "import sqlite3\n@app.get('/orders')\ndef orders(): pass\n")
        target = self.root.parent / "offline.html"
        cmd = [sys.executable, "-B", SCRIPTS / "project_map.py", "--project", self.root,
               "html", "--output", target]

        def payload(*args):
            subprocess.run([*cmd, *args], check=True, capture_output=True)
            page = target.read_text(encoding="utf-8")
            self.assertNotIn("<script src=", page)
            return page, json.loads(page.split('id="projectData">', 1)[1].split("</script>", 1)[0])

        default, first = payload()
        plan, second = payload("--view", "2D")
        self.assertEqual(first, second)
        self.assertFalse(second["live"])
        self.assertIn('data-map-view="3d"', default)
        self.assertIn('data-map-view="2d"', plan)
        self.assertNotEqual(subprocess.run([*cmd, "--view", "unsupported"], capture_output=True).returncode, 0)
        self.assertEqual(plan, target.read_text(encoding="utf-8"))

    def test_direct_html_uses_current_project_and_refreshes_only_its_own_map(self):
        source = self.save("app.py", "import sqlite3\nraise RuntimeError('must not execute')\n")
        home = self.root.parent / "codex"
        env = {**os.environ, "CODEX_HOME": str(home)}

        def generate(*args):
            result = subprocess.check_output([sys.executable, "-B", SCRIPTS / "project_map.py", *args],
                                             env=env, cwd=self.root, text=True)
            target = Path(result.strip())
            self.assertTrue(target.is_absolute() and target.is_file())
            return target

        direct = generate()
        self.assertEqual(direct.name, "project-map.html")
        self.assertTrue(direct.is_relative_to(home))
        page = direct.read_text(encoding="utf-8")
        self.assertIn('"live":false', page)
        self.assertIn('"id":"stdlib:sqlite3"', page)
        self.assertNotIn("<script src=", page)
        self.assertEqual([p for p in home.rglob("*") if p.is_file()], [direct])
        self.assertEqual([source], list(self.root.iterdir()))

        notes = self.root.parent / "notes.json"
        entry = self.nodes()["local:app"]
        notes.write_text(json.dumps([dict(id=entry["id"], stamp=entry["stamp"], what="entry", role="old role")]))
        saved = generate("--project", self.root, "--notes", notes, "export")
        self.assertNotEqual(saved, direct)
        original = saved.read_bytes()
        self.assertIn(b"old role", original)
        source.write_text("import pathlib\n")
        self.assertEqual(generate("--project", self.root, "html"), direct)
        self.assertIn('"id":"stdlib:pathlib"', direct.read_text(encoding="utf-8"))
        self.assertNotIn('"id":"stdlib:sqlite3"', direct.read_text(encoding="utf-8"))
        self.assertEqual(saved.read_bytes(), original)
        self.assertEqual(generate("--project", self.root), direct)

    def test_standalone_map_does_not_need_a_sibling_skill_or_write_to_an_embedded_home(self):
        self.save("module.py", "import os\n")
        isolated = self.root.parent / "skills" / "project-map"
        shutil.copytree(SCRIPTS.parent, isolated)
        args = [sys.executable, "-B", isolated / "scripts/project_map.py", "html"]
        env = {**os.environ, "CODEX_HOME": str(self.root / ".codex")}
        blocked = subprocess.run(args, cwd=self.root, env=env, capture_output=True, text=True)
        self.assertNotEqual(blocked.returncode, 0)
        self.assertIn("--output", blocked.stderr)
        self.assertFalse(Path(env["CODEX_HOME"]).exists())
        home = self.root.parent / "config"
        env["CODEX_HOME"] = str(home)
        target = Path(subprocess.check_output(args, cwd=self.root, env=env, text=True).strip())
        self.assertTrue(target.is_relative_to(home) and target.is_file())

    def test_direct_html_respects_explicit_output_and_rejects_unsafe_destinations(self):
        self.save("api.py", "import json\n")
        folder = self.root.parent / "我的地图 folder"
        custom = folder / "项目地图.html"
        args = [sys.executable, "-B", SCRIPTS / "project_map.py", "html", "--output"]
        env = {**os.environ, "CODEX_HOME": str(self.root.parent / "state")}
        path = subprocess.check_output([*args, custom], env=env, cwd=self.root, text=True).strip()
        self.assertEqual(Path(path), custom)
        self.assertIn('"id":"stdlib:json"', custom.read_text(encoding="utf-8"))
        link = folder / "link.html"
        link.symlink_to(custom)
        existing = folder / "other.html"
        existing.write_text("my personal page")
        for destination in (existing, link, folder / "map.txt"):
            failed = subprocess.run([*args, destination], env=env, cwd=self.root, capture_output=True)
            self.assertNotEqual(failed.returncode, 0)
            self.assertFalse(failed.stdout)
        self.assertTrue(link.is_symlink())
        self.assertEqual(existing.read_text(), "my personal page")
        self.assertFalse((folder / "map.txt").exists())
        self.assertFalse(Path(env["CODEX_HOME"]).exists())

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
