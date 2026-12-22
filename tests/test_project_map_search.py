"""Project-wide search in the reader and the single-file viewer."""
import json

if __package__:
    from .map_fixture import MapCase
else:
    from map_fixture import MapCase

from pm_graph import graph
from pm_reading import read_project
from project_map import report_data


class ProjectSearchTests(MapCase):
    def setUp(self):
        super().setUp()
        self.save("app.py", """import sqlite3

@app.post('/items')
def create_item():
    def prepare():
        return 'private-body'
    data = request.get_json()
    return jsonify({'item_id': data['sku']}), 201

class Reader:
    cursor: int
    def find_items(self): ...
    def find_item(self): ...
""")
        self.save("other.py", "class Reader: pass\n")
        self.save("schema.sql", "CREATE TABLE items(id INTEGER PRIMARY KEY, stock_code TEXT);")
        self.save("requirements.txt", "only-declared==1.2.3\n")
        self.save("bridge.cpp", """bool Window::nativeEvent(const QByteArray &type, void *message, qintptr *result) {
    auto msg = static_cast<MSG *>(message);
    if (msg->message == WM_COPYDATA) return true;
    return false;
}
Q_DECL_EXPORT BookHandle book_create();
Q_DECL_EXPORT int book_query(BookHandle h, const char *key);
Q_DECL_EXPORT void book_close(BookHandle h);
""")
        self.data = graph(self.root)

    def find(self, kind, query=""):
        return read_project(self.data, only=kind, query=query, limit=50)["items"]

    def test_interface_search(self):
        self.assertCountEqual([r["kind"] for r in self.find("interface")], ["api"] + ["handle"]*3)
        self.assertEqual([r["name"] for r in self.find("api", "sku POST 201")], ["POST /items"])
        self.assertEqual([r["name"] for r in self.find("interface", "Qt 0x004a")], ["WM_COPYDATA"])
        self.assertCountEqual([r["name"] for r in self.find("handle", "BookHandle book_create")],
                              ["book_query()", "book_close()"])
        self.assertFalse(self.find("handle", "sqlite3"))

    def test_symbol_and_column_search(self):
        self.assertCountEqual([r["file"] for r in self.find("class", "Ｒｅａｄｅｒ")], ["app.py", "other.py"])
        self.assertEqual([r["name"] for r in self.find("method", "Reader.find_item()")],
                         ["Reader.find_item", "Reader.find_items"])
        self.assertEqual(self.find("attribute", "Reader cursor")[0]["file"], "app.py")
        self.assertEqual(self.find("table", "stock_code")[0]["name"], "items")
        self.assertEqual(self.find("function", "CREATE_ITEM()")[0]["line"], 4)

    def test_packages_and_cli_groups(self):
        self.assertEqual({r["kind"] for r in self.find("package")}, {"local", "stdlib", "library"})
        self.assertEqual(self.find("package", "1.2.3")[0]["name"], "only-declared")
        for kind, keyword in [("interface", "create_item"), ("package", "sqlite3")]:
            result = self.read_json("read", "--kind", kind, "--query", keyword)
            self.assertEqual(result["items"], self.find(kind, keyword))

    def test_nested_function_locations_keep_source_private(self):
        report = report_data(self.data)
        self.assertNotIn("architecture", report)
        self.assertNotIn("private-body", json.dumps(report))
        self.assertFalse(any("innerFunctions" in n for n in self.data["nodes"]))
        nested = [fn for n in report["nodes"] for fn in n.get("innerFunctions", [])]
        self.assertEqual([r["id"] for r in nested], ["function:app.py:5"])
        self.assertEqual(nested[0]["id"], self.find("function", "prepare")[0]["id"])
        self.assertFalse(self.find("function", "private-body"))
