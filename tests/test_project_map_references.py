"""Tests of source-backed class member usage, purpose, and revision handling."""
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest

SCRIPTS = Path(__file__).resolve().parents[1] / "plugins/software-development-framework/skills/project-map/scripts"
sys.path.insert(0, str(SCRIPTS))

from pm_graph import annotate, graph
from project_map import coverage, render


class MemberTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.save("pkg/__init__.py", "")

    def save(self, file, source):
        target = self.root / file
        target.parent.mkdir(exist_ok=True)
        target.write_text(source, encoding="utf-8")

    def scan(self):
        self.data = graph(self.root)
        self.members = {m["id"]: m for n in self.data["nodes"] for c in n.get("classes", [])
                        for m in c["attributes"] + c["methods"]}
        return next(n for n in self.data["nodes"] if n["id"] == "local:pkg")

    def uses(self, key):
        return [(u["who"], u["kind"], u["line"]) for u in self.members[key]["uses"]]

    def test_imports_identical_names_and_constructor_injection(self):
        for file in ("pkg/a.py", "pkg/b.py"):
            self.save(file, """class Store:
    def __init__(self): pass
    def save(self): pass
""")
        self.save("worker.py", """from pkg.a import Store as Database
import pkg.b as cache
class Worker:
    def commit(self):
        self.db.save()
        cache.Store().save()
    def __init__(self, db: Database):
        self.db = db

def run():
    s = Database()
    action = s.save
    action()
    register(s.save)
""")
        self.scan()
        self.assertEqual(self.uses("pkg/a.py:2:__init__"), [("run()", "call", 11)])
        self.assertEqual(self.uses("pkg/b.py:3:save"), [("Worker.commit()", "call", 6)])
        self.assertEqual(self.uses("pkg/a.py:3:save"), [
            ("Worker.commit()", "call", 5), ("run()", "reference", 12), ("run()", "call", 13),
            ("run()", "reference", 14)])
        self.assertEqual(self.members["pkg/a.py:3:save"]["uses"][0]["callerId"], "worker.py:4:commit")
        self.assertNotIn("callerId", self.members["pkg/a.py:3:save"]["uses"][1])

    def test_unknown_receivers_and_shadowed_names_are_not_matched(self):
        self.save("pkg/mod.py", """class Task:
    def run(self): pass
t = Task()
def other(t):
    t.run()
def nested(xs):
    [t.run() for t in xs]
    handler = lambda t: t.run()
    t.run()
def choose(flag):
    if flag:
        t = Task()
    else:
        t = unknown()
    t.run()
for t in objects:
    t.run()
""")
        self.scan()
        self.assertEqual(self.uses("pkg/mod.py:2:run"), [("nested()", "call", 9)])

    def test_inherited_calls_and_callback_reference(self):
        self.save("pkg/base.py", """class Base:
    def load(self): pass
    @classmethod
    def run(cls): pass
""")
        self.save("pkg/task.py", """from .base import Base
class Task(Base):
    def load(self):
        super().load()
        self.run()
        dispatch(callback=self.load)
    async def start(self):
        self.load()
        self.load()
""")
        self.scan()
        self.assertEqual(self.uses("pkg/base.py:2:load"), [("Task.load()", "call", 4)])
        self.assertEqual(self.uses("pkg/base.py:4:run"), [("Task.load()", "call", 5)])
        self.assertEqual(self.uses("pkg/task.py:3:load"), [
            ("Task.load()", "reference", 6), ("Task.start()", "call", 8), ("Task.start()", "call", 9)])

    def test_class_instance_property_and_container_use(self):
        self.save("pkg/state.py", """class State:
    count = 0
    def __init__(self):
        self.data = {}
        self.log = []
    @property
    def active(self): return self.data["key"]
    @active.setter
    def active(self, value):
        self.data["key"] = value

    def update(self):
        State.count += 1
        self.active = True
        self.log.append(self.active)
        return len(self.log)
""")
        self.scan()
        self.assertEqual(self.uses("pkg/state.py:2:count"), [
            ("State.update()", "read", 13), ("State.update()", "write", 13)])
        self.assertEqual(self.uses("pkg/state.py:4:data"), [
            ("State.__init__()", "write", 4), ("State.active.getter", "read", 7),
            ("State.active.setter", "mutate", 10)])
        self.assertEqual(self.uses("pkg/state.py:5:log"), [
            ("State.__init__()", "write", 5), ("State.update()", "mutate", 15), ("State.update()", "read", 16)])
        self.assertEqual(self.uses("pkg/state.py:7:active"), [
            ("State.update()", "write", 14), ("State.update()", "read", 15)])

    def test_container_writes_cross_module_boundaries(self):
        self.save("pkg/queue.py", """class Queue:
    index: dict[str, int]
    def __init__(self):
        self.items = []
""")
        self.save("client.py", """from pkg.queue import Queue
def populate(q: Queue):
    q.items.append(1)
    q.index.update({})
    return q.items[0]
""")
        self.scan()
        self.assertIn(("populate()", "mutate", 3), self.uses("pkg/queue.py:4:items"))
        self.assertIn(("populate()", "read", 5), self.uses("pkg/queue.py:4:items"))
        self.assertEqual(self.uses("pkg/queue.py:2:index"), [("populate()", "mutate", 4)])
        self.assertNotIn("_container", str(self.members))

    def test_scrapy_fields_require_known_item_and_literal_field_name(self):
        self.save("pkg/entries.py", """import scrapy
class Entry(scrapy.Item):
    name = scrapy.Field()
def collect(other):
    entry = Entry()
    entry["name"] = "private-literal"
    other["name"] = 0
    return entry["name"], entry[indirect]
""")
        self.scan()
        self.assertEqual(self.uses("pkg/entries.py:3:name"), [("collect()", "write", 6), ("collect()", "read", 8)])
        self.assertNotIn("private-literal", render(self.data))

    def test_member_purpose_checks_identity_and_caller_revision(self):
        self.save("pkg/models.py", """class Book:
    name: str
    def read(self): pass
""")
        self.save("other.py", "class Other:\n    def read(self): pass")
        self.save("client.py", "from pkg.models import Book\nBook().read()  # first")
        node = self.scan()
        key = "pkg/models.py:3:read"
        note = dict(id=node["id"], stamp=node["stamp"], what="Library", role="Books", members={key:"Read a book"})
        annotate(self.data, [note])
        self.assertEqual(coverage(self.data)["members"], 3)
        self.assertCountEqual(coverage(self.data)["missingMembers"], ["pkg/models.py:2:name", "other.py:2:read"])
        self.assertEqual(self.members[key]["purpose"], "Read a book")
        for bad in ([], {"other.py:2:read":"unrelated"}, {key:"  "}, {key:1}, {key:"x"*401}):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                annotate(graph(self.root), [dict(note, members=bad)])
        self.save("client.py", "from pkg.models import Book\nBook().read()  # second")
        self.scan()
        annotate(self.data, [note])
        self.assertIn(key, coverage(self.data)["missingMembers"])
        self.assertNotIn("Read a book", render(self.data))
