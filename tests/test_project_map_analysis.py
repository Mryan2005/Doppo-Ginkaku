"""Run the installed-style analyzer CLI against disposable sources without importing them."""
import json
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest


SCRIPT = Path(__file__).resolve().parents[1] / "plugins/software-development-framework/skills/project-map/scripts/project_map.py"


class AnalysisTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name) / "state"
        self.root = Path(tmp.name) / "project"
        self.root.mkdir()

    def write(self, name, text):
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
        return path

    def run_cli(self, *args, before=(), ok=True):
        proc = subprocess.run([sys.executable, "-B", SCRIPT, "--project", self.root, *before, "analyze", *args],
                              cwd=self.root.parent, env={**os.environ, "CODEX_HOME": str(self.home)},
                              input="", capture_output=True, text=True, timeout=10)
        self.assertFalse(self.home.exists())
        if not ok:
            self.assertNotEqual(proc.returncode, 0)
            self.assertFalse(proc.stdout)
            return
        self.assertEqual(proc.returncode, 0, proc.stderr)
        return json.loads(proc.stdout)

    def test_locations_are_advisory_and_sources_are_never_executed_or_returned(self):
        path = self.write("agent.py", """open("secret-body", "w").close()
async def save(rows, *, cache=[]):
    try:
        for row in rows:
            db.execute("select secret_value", row)
        time.sleep(1)
    except Exception:
        pass
    return True
    close()
""")
        contents = path.read_bytes()
        report = self.run_cli()
        self.assertFalse((self.root.parent / "secret-body").exists())
        self.assertTrue(report["advisory"])
        self.assertEqual(report["scanned"], {"Python": 1})
        self.assertNotIn("secret", json.dumps(report))
        self.assertNotIn(str(self.root), json.dumps(report))
        for group, expected in (("risks", {"mutableDefault": 2, "ignoredException": 7, "unreachable": 10}),
                                ("ideas", {"syncWait": 6, "loopExecute": 5})):
            items = report[group]["items"]
            evidence = {i["kind"]: i["sites"][0]["line"] for i in items}
            self.assertEqual(evidence, expected)
            self.assertEqual(set(report[group]["checks"]), set(expected))
        self.assertEqual(list(self.root.iterdir()), [path])
        self.assertEqual(path.read_bytes(), contents)

    def test_nested_functions_and_handlers_do_not_inherit_false_evidence(self):
        self.write("run.py", """async def schedule(rows):
    for row in rows:
        def later():
            time.sleep(1)
            db.execute(row)
        try:
            await asyncio.sleep(1)
        except KeyError:
            pass
    else:
        db.execute('after')
""")
        report = self.run_cli()
        self.assertFalse(report["risks"]["items"])
        self.assertFalse(report["ideas"]["items"])

    def test_desktop_patterns_ignore_comments_and_string_examples(self):
        self.write("shell/window.cpp", """// waitForFinished();
auto docs = "QApplication::processEvents()";
QThread::msleep(5);
qApp->processEvents();
""")
        self.write("src/session.rs", """/* task.unwrap(); */
let message = "thread::sleep(1)";
request.unwrap();
std::thread::sleep(delay);
""")
        self.write("shell/Panel.qml", """// Qt.createQmlObject(text)
onClicked: Qt.createQmlObject(model.data, window)
""")
        report = self.run_cli()
        self.assertEqual(report["risks"]["counts"], {"uncheckedUnwrap": 1, "eventReentry": 1})
        self.assertEqual(report["ideas"]["counts"], {"syncWait": 2, "dynamicQml": 1})
        self.assertEqual(report["scanned"], {"Rust": 1, "C/C++": 1, "QML": 1})
        self.assertEqual({i["sites"][0]["line"] for i in report["risks"]["items"]}, {3, 4})

    def test_scope_is_relative_bounded_and_independent_of_siblings(self):
        self.write("app/shell.rs", "item.unwrap();\n")
        self.write("app/tests/demo.rs", "value.unwrap();")
        self.write("app/ui/Tray.qml", "Qt.createQmlObject(data)")
        other = self.write("app2/outside.rs", "a.unwrap();")
        self.write("target/generated.rs", "x.unwrap();")
        args = ("--path", "app", "--path", "app/ui/Tray.qml")
        first = self.run_cli(*args)
        self.assertEqual(first["scanned"], {"Rust": 1, "QML": 1})
        self.assertEqual(first["skipped"]["testFiles"], 1)
        other.write_text("b.unwrap();")
        self.assertEqual(first, self.run_cli(*args))
        (self.root / "alias").symlink_to(other)
        self.assertEqual(self.run_cli()["scanned"]["Rust"], 2)
        for path in ("", "alias", "../state", str(self.root), "absent"):
            self.run_cli("--path", path, ok=False)

    def test_one_nested_file_and_disjoint_directory_do_not_include_siblings(self):
        self.write("app/views/Detail.qml", "Qt.createQmlObject(body, view)")
        self.write("app/views/Other.qml", "Qt.createQmlObject(other, view)")
        self.write("backend/model.py", "def collect(cache={}): pass")
        self.write("backend/deeper/db.py", "def query(cache=[]): pass")
        self.write("app/other.py", "def invalid(:")
        report = self.run_cli("--path", "app/views/Detail.qml", "--path", "backend")
        self.assertEqual(report["scanned"], {"QML": 1, "Python": 2})
        self.assertEqual(report["ideas"]["items"][0]["sites"], [{"file": "app/views/Detail.qml", "line": 1}])
        self.assertEqual(report["risks"]["counts"], {"mutableDefault": 2})
        self.assertEqual(report["unreadableCount"], 0)

    def test_analysis_only_sources_preserve_existing_quality_snapshots(self):
        def quality_revision():
            data = subprocess.check_output([sys.executable, "-B", SCRIPT, "--project", self.root,
                                            "quality", "--no-save"], cwd=self.root.parent,
                                           env={**os.environ, "CODEX_HOME": str(self.home)})
            return json.loads(data)["revision"]

        self.write("backend/store.py", "def save(): pass")
        previous = quality_revision()
        self.write("view.qml", "Qt.createQmlObject(data)")
        self.assertEqual(self.run_cli()["scanned"], {"QML": 1, "Python": 1})
        self.assertEqual(quality_revision(), previous)
        self.assertFalse(self.home.exists())

    def test_bad_sources_are_reported_without_claiming_success(self):
        self.write("oops.py", "def invalid(:")
        (self.root / "bad.qml").write_bytes(b"\xff")
        self.write("app.ts", "const missing = 1")
        report = self.run_cli()
        self.assertEqual(report["scanned"], {})
        self.assertEqual(report["unreadableCount"], 2)
        self.assertEqual(report["unreadable"], ["bad.qml", "oops.py"])
        self.assertEqual(report["skipped"]["otherSourcesAndManifests"], 1)
        self.assertNotIn("passed", report)

    def test_reuses_duplicate_and_cycle_signals_with_bounded_paging(self):
        for n in range(6):
            self.write(f"module{n}.py", f"""import module{(n + 1) % 6}
def load():
    conn.open()
    conn.execute('SELECT private_column')
    conn.close()
""")
        report = self.run_cli("--limit", "1")
        self.assertEqual(report["ideas"]["counts"], {"duplicateQueries": 1, "duplicateBodies": 1, "importCycles": 1})
        self.assertNotIn("private_column", json.dumps(report))
        items = [self.run_cli("--limit", "1", "--start", str(i))["ideas"]["items"][0] for i in range(3)]
        self.assertEqual({i["kind"] for i in items}, set(report["ideas"]["counts"]))
        self.assertTrue(all(i["siteCount"] == 6 and len(i["sites"]) == 4 for i in items))
        self.assertEqual(self.run_cli("--start", "3")["ideas"]["items"], [])

    def test_frequent_pattern_does_not_hide_a_second_kind_of_risk(self):
        path = self.write("app.py", "try: load()\nexcept: pass\n" * 5 + "def accept(items=[]): pass\n")
        report = self.run_cli("--limit", "2")
        self.assertEqual(report["risks"]["total"], 6)
        items = report["risks"]["items"] + self.run_cli("--start", "2")["risks"]["items"]
        self.assertEqual([item["kind"] for item in items[:2]], ["ignoredException", "mutableDefault"])
        self.assertCountEqual([item["sites"][0]["line"] for item in items], [2, 4, 6, 8, 10, 11])
        path.write_text("def accept(items=None): pass\n")
        fresh = self.run_cli()
        self.assertNotEqual(report["revision"], fresh["revision"])
        self.assertEqual(fresh["risks"]["total"], 0)

    def test_does_not_accept_remote_metadata_or_output_options(self):
        self.run_cli(before=("--pypi", "alpha==1"), ok=False)
        self.run_cli(before=("--notes", "-"), ok=False)
        for args in (("--limit", "0"), ("--limit", "31"), ("--start", "-1"), ("--index",),
                     ("--output", str(self.root / "report.html"))):
            self.run_cli(*args, ok=False)
        self.assertEqual(list(self.root.iterdir()), [])
