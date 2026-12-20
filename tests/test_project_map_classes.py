"""Class details stay inside the owning package and never run application code."""
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest

SCRIPTS = Path(__file__).resolve().parents[1] / "plugins/software-development-framework/skills/project-map/scripts"
sys.path.insert(0, str(SCRIPTS))

from pm_graph import annotate, explain_inputs, graph
from project_map import coverage, render


class ProjectClassTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.save("pkg/__init__.py", "")

    def save(self, file, source):
        target = self.root / file
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(source, encoding="utf-8")

    def package(self):
        self.data = graph(self.root)
        return next(n for n in self.data["nodes"] if n["id"] == "local:pkg")

    def test_members_and_signatures_omit_values_and_do_not_cross_scopes(self):
        self.save("pkg/data.py", """class Cache(Base[str]):
    active = True
    def __init__(self, key="private-default"):
        self.__key = key
        self.items: list[str] = []
        self.owner, self.mode = load()
        def unrelated():
            self.foreign = 2

    @classmethod
    def build(cls, name: str, /, *, limit: int = 5) -> "Cache": ...

    @staticmethod
    async def read(client, *keys: str, **options) -> str | None:
        client.fake = 2

    @property
    def current(self) -> str:
        return self.items[0]

    @current.setter
    def current(self, value):
        self.items[0] = value

    def update(self, token: Literal["private-literal"] = "private-token"):
        self.items = []
        self.current = token

    class Other:
        inner = "private-initializer"

def test_local():
    class Temporary: pass

raise RuntimeError("never import")
""")
        n = self.package()
        c, nested = n["classes"]
        self.assertEqual(n["layers"], [3])
        self.assertEqual(nested["name"], "Cache.Other")
        self.assertEqual(c["bases"], ["Base[str]"])
        attrs = {attr["name"]: attr for attr in c["attributes"]}
        self.assertEqual(len(c["attributes"]), 6)
        self.assertEqual(set(attrs), {"active","__key","items","owner","mode","current"})
        self.assertEqual(attrs["current"]["kind"], "property")
        self.assertEqual(attrs["current"]["setterLine"], 22)
        self.assertEqual(attrs["items"]["type"], "list[str]")
        self.assertEqual(attrs["active"]["kind"], "class")
        methods = {m["name"]: m for m in c["methods"]}
        self.assertEqual(methods["build"]["kind"], "class")
        self.assertEqual(methods["build"]["signature"], "build(name: str, /, *, limit: int=…) -> Cache")
        self.assertEqual(methods["read"]["signature"], "read(client, *keys: str, **options) -> str | None")
        self.assertEqual(methods["read"]["kind"], "static")
        self.assertTrue(methods["read"]["isAsync"])
        self.assertNotIn("current", methods)
        self.assertNotIn("private-", render(self.data))
        self.assertNotIn("private-", json.dumps(list(explain_inputs(self.data))))

    def test_dataclass_slots_and_readonly_properties(self):
        self.save("pkg/item.py", """@dataclass(frozen=True)
class Item:
    count: ClassVar[int] = 1
    title: str
    items: list[str] = field(default_factory=list)
    copy: InitVar[str]
    @property
    def size(self) -> int: return len(self.items)

class Slim:
    __slots__ = ("left", "right")
    def __init__(this):
        this.left = 0
""")
        item, slim = self.package()["classes"]
        self.assertEqual([(a["name"], a["kind"]) for a in item["attributes"]],
                         [("count","class"), ("title","instance"), ("items","instance"), ("size","property")])
        self.assertNotIn("setterLine", item["attributes"][-1])
        self.assertEqual([a["name"] for a in slim["attributes"]], ["left", "right"])

    def test_link_only_evidenced_bases_within_package(self):
        self.save("pkg/first.py", "class Base: pass")
        self.save("pkg/other.py", "class Base: pass")
        self.save("pkg/service.py", """from .first import Base as Parent
class Child(Parent): pass
class Extension(Child): pass
class Mystery(Base): pass
""")
        classes = self.package()["classes"]
        by_name = {c["name"]: c for c in classes}
        self.assertEqual(len({c["id"] for c in classes}), 5)
        self.assertEqual(by_name["Child"]["baseIds"], {"Parent":"pkg/first.py:1"})
        self.assertEqual(by_name["Extension"]["baseIds"], {"Child":"pkg/service.py:2"})
        self.assertNotIn("baseIds", by_name["Mystery"])
        self.assertNotIn("_origins", json.dumps(classes))
        self.assertEqual(len([n for n in self.data["nodes"] if n["kind"] == "local"]), 1)

    def test_class_descriptions_match_exact_package_revision(self):
        self.save("pkg/a.py", "class A: pass")
        self.save("pkg/b.py", "class A: pass")
        n = self.package()
        stamp = n["stamp"]
        explanation = next(explain_inputs(self.data))
        a, b = [c["id"] for c in explanation["classes"]]
        note = dict(id=n["id"], stamp=stamp, what="Package", role="Tests", classes={a:"First role"})
        annotate(self.data, [note])
        self.assertEqual(coverage(self.data)["missingClasses"], [b])
        self.assertEqual(n["classes"][0]["purpose"], "First role")
        self.assertNotIn("purpose", n["classes"][1])
        for invalid in ([], {"pkg/a.py:88":"Guess"}, {a:""}, {a:"x"*401}):
            with self.subTest(invalid=invalid), self.assertRaises(ValueError):
                annotate(graph(self.root), [dict(note, classes=invalid)])
        self.save("pkg/a.py", "class A: changed = 1")
        self.package()
        annotate(self.data, [note])
        self.assertEqual(coverage(self.data)["missingClasses"], [a,b])
        self.assertNotIn("First role", render(self.data))
