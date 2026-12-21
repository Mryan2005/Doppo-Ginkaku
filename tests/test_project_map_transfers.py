"""Only source-backed data transfers belong in the map."""
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
import json
import sys
import unittest

SCRIPTS = Path(__file__).resolve().parents[1] / "plugins/software-development-framework/skills/project-map/scripts"
sys.path.insert(0, str(SCRIPTS))

from pm_graph import annotate, graph
from pm_index import SourceIndex
from pm_sources import inventory


class TransferTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)

    def save(self, file, text):
        path = self.root / file
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")

    def test_single_value_notes_require_evidence_and_distinguish_views_from_responses(self):
        self.save("app.py", """@app.delete('/images/{id}')
def delete_image(image_key):
    return render(image_key)
""")
        self.save("db.sql", "CREATE TABLE images (id INTEGER PRIMARY KEY);")
        data = graph(self.root)
        arch = data["architecture"]
        api = "api:app.py:1:DELETE"
        value = dict(id="param", name="image_key", valueKind="parameter", valueType="int", file="app.py", line=2)
        view = dict(value, id="page", name="page", valueKind="view", valueType="str", line=3)
        delete = dict(objectId="param", source="local:app", target="table:images", kind="delete", file="app.py", line=3)
        show = dict(delete, objectId="page", target=api, kind="view")
        notes = dict(architecture=arch["stamp"], transferObjects=[value, view], transfers=[delete, show])
        for change in (dict(value="private-value"), dict(fields=[dict(name="id", type="str")]),
                       dict(table="images"), dict(valueType=" "), dict(valueKind="body"),
                       dict(valueType=123), dict(id="page"), dict(line=0), dict(file="../app.py")):
            with self.subTest(change=change), self.assertRaises(ValueError):
                annotate(data, dict(notes, transferObjects=[dict(value, **change), view]))
        for bad in (dict(show, kind="response"), dict(show, objectId="param"), dict(show, source="table:images"),
                    dict(show, target="table:images"), dict(delete, target=api), dict(show, value="private-value")):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                annotate(data, dict(notes, transfers=[bad]))
        annotate(data, dict(notes, architecture="stale"))
        self.assertEqual(arch["transferObjects"], [])
        self.assertEqual(arch["transfers"], [])
        annotate(data, notes)
        self.assertEqual(arch["transferObjects"], [value, view])
        self.assertEqual([s["label"] for s in arch["transfers"]], ["删除", "视图名"])
        annotate(data, dict(architecture=arch["stamp"], business=[dict(
            name="Delete", room="Images", summary="Delete image",
            steps=[dict(file="app.py", line=3, text="Return view")])],
            transfers=[dict(show, source="flow:0", flowId="flow:0")]))
        self.assertEqual(arch["transfers"][-1]["source"], "flow:0")

    def scan(self, **options):
        data = graph(self.root, **options)
        arch = data["architecture"]
        ids = {n["id"] for n in data["nodes"]}
        self.objects = {obj["id"]: obj for obj in arch["transferObjects"]}
        self.assertEqual(len(self.objects), len(arch["transferObjects"]))
        self.rows = arch["transfers"]
        self.assertNotIn("private-value", json.dumps([self.rows, self.objects]))
        for obj in self.objects.values():
            if obj.get("valueKind") == "path":
                self.assertEqual(set(obj), {"id", "name", "valueKind", "valueType", "file", "line"})
                self.assertTrue(obj["valueType"])
            else:
                self.assertTrue(obj["fields"])
            self.assertGreater(obj["line"], 0)
            self.assertTrue((self.root / obj["file"]).is_file())
        for row in self.rows:
            self.assertIn(row["objectId"], self.objects)
            self.assertIn(row["source"], ids)
            self.assertIn(row["target"], ids)
            if row["source"] == row["target"]:
                self.assertNotEqual(row["fromFunction"], row["toFunction"])
            self.assertTrue(0 < row["line"] <= arch["lines"][row["file"]])
        return [(r["kind"], self.objects[r["objectId"]]["name"], r["fromFunction"], r["toFunction"])
                for r in self.rows]

    def test_explicit_return_status_belongs_to_the_matching_route(self):
        self.save("app.py", """@app.delete('/items/{key}', status_code=204)
@app.post('/archive/{key}', status_code=202)
def remove(key: int):
    store.delete(key)
@app.delete('/emails/{key}')
def remove_email(key: int):
    return Response(status_code=204)
@app.delete('/threads/{key}')
def remove_thread(key: int):
    def unrelated():
        return Response(status_code=204)
    clear(key)
""")
        statuses = {n["api"]["path"]: n["api"]["statuses"] for n in graph(self.root)["nodes"] if n.get("api")}
        self.assertEqual(statuses, {"/items/{key}": [204], "/archive/{key}": [202],
                                    "/emails/{key}": [204], "/threads/{key}": []})

    def test_path_only_handler_and_direct_argument_survive_cached_scan(self):
        self.save("service.py", "async def remove(key): pass\n")
        self.save("app.py", """from service import remove
@app.delete('/images/{id}')
async def delete_image(
    id: Annotated[int, Path(description='private-value')], note: str = 'private-value'
):
    await remove(key=id)
    await remove(note)
    return 'private-value'
""")
        self.save("client.ts", "axios.delete('/images/{id}', {id: 1});")
        index = SourceIndex(self.root, inventory(self.root))
        expected = [("request", "id", "", "delete_image"), ("argument", "id", "delete_image", "remove")]
        self.assertEqual(self.scan(index=index), expected)
        obj, = self.objects.values()
        self.assertEqual((obj["file"], obj["line"], obj["valueType"]), ("app.py", 4, "int"))
        self.assertEqual([(r["source"], r["target"], r["line"]) for r in self.rows], [
            ("api:app.py:2:DELETE", "local:app", 4), ("local:app", "local:service", 6)])
        other = SourceIndex(self.root, [])
        other.units, other.rows = index.units, json.loads(json.dumps(index.rows))
        with patch("pm_index.ast.parse", side_effect=AssertionError("unexpected parse")):
            self.assertEqual(self.scan(index=other), expected)

    def test_path_requires_matching_route_and_unshadowed_argument(self):
        self.save("service.py", "def save(key): pass\nasync def remove(key): pass\n")
        self.save("app.py", """from service import save, remove
@app.get('/images/<int:id>')
@app.get('/images')
def show(id, other: int):
    save(other)
    save(str(id))
    remove(id)
    [save(id) for id in items]
    unknown(id)
    id = 7
    save(id)
@app.get('/other/{key}')
def mismatch(id):
    save(id)
@app.get('/check/{auth}/{token}/{code}')
def check(auth=Depends(get_user), token: Annotated[str, Security(check_user)] = None, code=Query()):
    save(token)
@app.get('/conflict/{id}')
def conflict(id: int = Path(alias='different')):
    save(id)
""")
        self.assertEqual(self.scan(), [("request", "id", "", "show")])
        self.assertEqual(self.rows[0]["source"], "api:app.py:2:GET")

    def test_path_captures_do_not_forward_the_original_value(self):
        self.save("app.py", """def save(key): pass
@app.get('/images/{id}/{slug}')
def show(id, slug: str):
    save(id)
    try: pass
    except Exception as id:
        save(id)
    match other:
        case {'key': slug}: save(slug)
""")
        self.assertCountEqual(self.scan(), [
            ("request", "id", "", "show"), ("request", "slug", "", "show"),
            ("argument", "id", "show", "save")])
        self.assertEqual([r["line"] for r in self.rows if r["kind"] == "argument"], [4])

    def test_path_fallback_leaves_structured_requests_and_responses_unchanged(self):
        self.save("app.py", """class Image:
    name: str
def save(key):
    pass
@app.put('/images/{id}')
def update(id: int, image: Image):
    save(id)
@app.get('/images/{id}')
def show(id: int):
    save(id)
    return Image()
""")
        self.save("client.ts", "axios.put('/images/{id}', {name: 'private-value'});")
        self.assertCountEqual(self.scan(), [
            ("request", "Image", "", "update"), ("request", "Image", "", ""),
            ("response", "Image", "show", "")])
        self.assertEqual({row["source"] for row in self.rows},
                         {"api:app.py:5:PUT", "local:app", "local:client.ts"})

    def test_handler_cross_file_call_and_same_box_return_chain(self):
        self.save("models.py", """from dataclasses import dataclass
@dataclass
class OrderDTO:
    title: str = 'private-value'
    category: ClassVar[str] = 'private-value'
class Order(Base):
    __tablename__ = 'orders'
    id = Column(Integer, primary_key=True)
    title: Mapped[str] = mapped_column(String)
""")
        self.save("service.py", """from models import Order, OrderDTO
async def save(data: OrderDTO) -> Order:
    return Order(title=data.title)
""")
        self.save("app.py", """from models import OrderDTO as Body, Order
import service as repo
@app.post('/orders')
async def create(payload: Body, count: int) -> Order:
    row = await repo.save(data=payload)
    return format_order(row)
def format_order(row: Order):
    return row
""")
        self.assertCountEqual(self.scan(), [
            ("request", "OrderDTO", "", "create"), ("argument", "OrderDTO", "create", "save"),
            ("return", "Order", "save", "create"), ("argument", "Order", "create", "format_order"),
            ("return", "Order", "format_order", "create"), ("response", "Order", "create", "")])
        dto, entity = sorted(self.objects.values(), key=lambda obj: obj["line"])
        self.assertEqual(dto["fields"], [dict(name="title", type="str")])
        self.assertNotIn("table", dto)
        self.assertEqual(entity["table"], "orders")
        self.assertCountEqual(entity["fields"], [dict(name="id", type="INTEGER"), dict(name="title", type="str")])
        self.assertIn(("api:app.py:3:POST", "local:app", 4),
                      [(r["source"], r["target"], r["line"]) for r in self.rows])
        self.assertIn(("local:app", "local:service", 5),
                      [(r["source"], r["target"], r["line"]) for r in self.rows])

    def test_mapped_attribute_names_and_numeric_precision(self):
        self.save("app.py", """class Bill:
    __tablename__ = "bills"
    record_id: Mapped[int] = mapped_column("id", Integer)
    amount = Column(Numeric(12, 2), nullable=False)
@app.post("/bills")
def save(item: Bill):
    pass
""")
        self.scan()
        bill, = self.objects.values()
        self.assertEqual(bill["fields"], [{"name": "record_id", "type": "int"},
                                          {"name": "amount", "type": "NUMERIC(12, 2)"}])

    def test_pydantic_forward_references_and_bound_methods(self):
        self.save("app.py", """class User(BaseModel):
    name: str = Field(default='private-value')
class Auth:
    key: str
class Controller:
    @router.post('/users')
    def receive(self, body: 'User', auth: Auth = Depends(check)):
        return self.process(body)
    def process(self, data: User):
        return data
""")
        self.assertCountEqual(self.scan(), [
            ("request", "User", "", "Controller.receive"),
            ("argument", "User", "Controller.receive", "Controller.process"),
            ("return", "User", "Controller.process", "Controller.receive"),
            ("response", "User", "Controller.receive", "")])

    def test_excludes_sql_scalars_shadowed_calls_and_empty_structures(self):
        self.save("server.py", """import os
class Config:
    VERSION: ClassVar[str] = 'private-value'
class Order:
    __tablename__ = 'orders'
    title: str
def save(value):
    return 123
@app.post('/orders')
def handle(config: Config, count: int):
    def nested():
        return Order()
    db.execute('UPDATE orders SET id = 1')
    row = Order()
    save(count)
    save(row.title)
    callback = save
    row = 42
    save(row)
    return None
def other(save):
    save(Order())
""")
        self.assertEqual(self.scan(), [])
        self.assertEqual(self.objects, {})

    def test_same_package_names_and_discarded_returns(self):
        self.save("pkg/__init__.py", "")
        self.save("pkg/a.py", """from .b import process as forward
class Item:
    name: str
def process():
    forward(Item())
""")
        self.save("pkg/b.py", """class Item:
    code: int
def process(data):
    return Item()
""")
        self.assertEqual(self.scan(), [("argument", "Item", "pkg.a.process", "pkg.b.process")])
        obj, = self.objects.values()
        self.assertEqual(obj["file"], "pkg/a.py")
        self.assertEqual(obj["fields"], [dict(name="name", type="str")])

    def test_inherited_fields_and_async_result_requires_await(self):
        self.save("api.py", """class BaseItem(BaseModel):
    name: str
class Item(BaseItem):
    sku: int
async def produce():
    return Item(name='private-value', sku=1)
def store(data):
    pass
async def receive():
    store(produce())
    store(await produce())
""")
        self.assertCountEqual(self.scan(), [
            ("return", "Item", "produce", "receive"), ("argument", "Item", "receive", "store")])
        self.assertTrue(all(r["line"] == 11 for r in self.rows))
        obj, = self.objects.values()
        self.assertEqual(obj["fields"], [dict(name="name", type="str"), dict(name="sku", type="int")])

    def test_cached_facts_match_clean_scan_without_reparsing(self):
        self.save("app.py", """class Body:
    value: str
def store(record: Body):
    return record
@app.post('/create')
def handle(body: Annotated[Body, BodyMarker()]):
    return store(body)
""")
        files = inventory(self.root)
        index = SourceIndex(self.root, files)
        expected = self.scan(index=index)
        self.assertEqual(len(expected), 4)
        other = SourceIndex(self.root, [])
        other.units = index.units
        other.rows = json.loads(json.dumps(index.rows))
        with patch("pm_index.ast.parse", side_effect=AssertionError("unexpected parse")):
            self.assertEqual(self.scan(index=other), expected)
