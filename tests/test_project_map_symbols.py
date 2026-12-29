"""Read declaration evidence first and only expand a unique, current definition."""
import json
import os

if __package__:
    from .map_fixture import MapCase
else:
    from map_fixture import MapCase


class SymbolLookup(MapCase):
    def symbol(self, name, *args, path="service.py"):
        return self.read_json("symbol", "--path", path, "--name", name, *args)

    def test_summary_and_body_share_context_pin_and_external_index(self):
        definition = ('@router.get("/private")\nasync def load(\n    key: str = "private-default",\n'
                      ') -> str:\n    return "private-value"\n')
        self.save("service.py", 'raise RuntimeError("never execute")\n' + definition + 'other = "unrelated"\n')
        self.save("client.py", "from service import load as fetch\ndef request(): return fetch()\ncallback = fetch\n")
        self.save("app.toml", 'token = "private-config"')
        flags = ("--file", "app.toml", "--index")
        context = self.read_json("context", "--stage", "dev", "--query", "load", *flags)
        revision = context["project_context"]["revision"]
        flags += ("--expect", revision)
        report = self.symbol("load", *flags, "--limit", "1")
        self.assertEqual(report["revision"], revision)
        self.assertEqual(report["index"]["parsed"], 0)
        self.assertEqual(report["selected"], dict(name="load", kind="function", id="function:service.py:3",
                                                  signature="async load(key: str=…) -> str", line=3,
                                                  startLine=2, endLine=6))
        self.assertEqual(report["total"], 2)
        self.assertEqual([(s["file"], s["line"], s["kind"]) for s in report["sites"]], [("client.py", 2, "call")])
        self.assertEqual(self.symbol("load", *flags, "--start", "1")["sites"][0]["kind"], "reference")
        self.assertNotIn("private", json.dumps(report))
        cache = next(self.home.rglob("context.json"))
        before = cache.stat()
        full = self.symbol("load", *flags, "--body")
        self.assertEqual(full["body"], definition)
        self.assertEqual(full["selected"], report["selected"])
        self.assertNotIn("index", full)
        self.assertEqual(before.st_mtime_ns, cache.stat().st_mtime_ns)
        self.assertNotIn("private-value", cache.read_text())

    def test_qualified_names_and_ambiguous_lines_never_guess(self):
        self.save("service.py", "class A:\n    def run(self): return 1\n"
                  "class B:\n    def run(self): return 2\n    def run(self): return 3\n")
        self.save("other.py", "class A:\n    def run(self): return 'other'\n")
        self.save("user.py", "from service import A\nA().run()\n")
        first = self.symbol("run", "--limit", "1")
        self.assertEqual(first["total"], 3)
        self.assertEqual([r["name"] for r in first["candidates"]], ["A.run"])
        pin = ("--expect", first["revision"])
        unique = self.symbol("A.run", *pin)
        self.assertEqual(unique["selected"]["signature"], "run()")
        self.assertEqual(unique["sites"][0]["file"], "user.py")
        for flags in ((), ("--line", "2")):
            ambiguous = self.symbol("B.run", "--body", *pin, *flags)
            self.assertNotIn("body", ambiguous)
            self.assertEqual([r["line"] for r in ambiguous["candidates"]], [4, 5])
        self.assertEqual(self.symbol("B.run", "--body", "--line", "5", *pin)["body"],
                         "    def run(self): return 3\n")
        self.assertFalse(self.home.exists())

    def test_stale_location_or_caller_fails_even_with_unchanged_size_and_mtime(self):
        source = self.save("service.py", "def foo(): return 1\n")
        caller = self.save("use.py", "from service import foo\nfoo()\n")
        previous = self.symbol("foo", "--index")
        for path, before, after in ((caller, "foo()", "bar()"), (source, "1", "2")):
            stat = path.stat()
            path.write_text(path.read_text().replace(before, after))
            os.utime(path, ns=(stat.st_atime_ns, stat.st_mtime_ns))
            stale = self.invoke("symbol", "--path", "service.py", "--name", "foo", "--index", "--body",
                                "--expect", previous["revision"])
            self.assertNotEqual(stale.returncode, 0)
            self.assertEqual(stale.stdout, "")
            self.assertIn("context changed", stale.stderr)
            previous = self.symbol("foo", "--index")
            self.assertEqual(previous["sites"], [])
            self.assertIn("gap", previous)

    def test_multiline_decorator_class_constructor_and_non_utf8_source(self):
        definition = "@(\n    wrap\n)\nclass Box(Base):\n    def __init__(self): self.label = 'café'\n"
        source = "# coding: latin-1\n" + definition + "box = Box()\n"
        (self.root / "service.py").write_bytes(source.encode("latin-1"))
        page = self.symbol("Box")
        self.assertEqual(page["selected"]["signature"], "class Box(Base)")
        self.assertEqual(page["selected"]["startLine"], 2)
        self.assertEqual(page["via"], "__init__")
        self.assertEqual(page["sites"][0]["line"], 7)
        self.assertEqual(self.symbol("Box", "--body", "--expect", page["revision"])["body"], definition)

    def test_gaps_are_explicit_and_read_only(self):
        self.save("service.py", "def outer():\n    def inner(x): return x\n    return inner(1)\n")
        self.save("broken.py", "def foo(!\n")
        self.save("app.rs", "fn foo() { return 'private'; }")
        nested = self.symbol("outer.inner", "--index", "--no-save")
        self.assertEqual(nested["selected"]["signature"], "inner(x)")
        self.assertIn("gap", nested)
        for file in ("app.rs", "broken.py", "service.py"):
            page = self.symbol("foo", "--body", "--expect", nested["revision"], path=file)
            self.assertTrue(page["gap"])
            self.assertTrue(page["coverage"])
            self.assertNotIn("selected", page)
            self.assertNotIn("body", page)
            self.assertNotIn("private", json.dumps(page))
        self.assertFalse(self.home.exists())

    def test_invalid_or_unpinned_selectors_fail_closed(self):
        self.save("service.py", "def start(): pass\n")
        outside = self.work / "outside.py"
        outside.write_text("def start(): return 'private'\n")
        (self.root / "linked.py").symlink_to(outside)
        for path in ("linked.py", "../outside.py", str(outside), "missing.py"):
            self.assertIn("project-relative", self.output("symbol", "--path", path, "--name", "start", ok=False))
        for flags in (("--line", "1"), ("--body",), ("--limit", "51"), ("--start", "-1")):
            self.output("symbol", "--path", "service.py", "--name", "start", *flags, ok=False)

    def test_typescript_qualified_method_is_exact_even_with_same_line_neighbors(self):
        method = '@logged()\n  static async run(k: number = 23): Promise<string> { return "private"; }'
        self.save("orders.ts", 'export class A {\n  ' + method + ' other() { return "adjacent"; }\n}\n'
                  'class B { run() {} }\nA.run(2);\nB.run();\n// A.run()\nconst s = "B.run()";\n')
        first = self.symbol("run", path="orders.ts")
        self.assertEqual([c["name"] for c in first["candidates"]], ["A.run", "B.run"])
        self.assertNotIn("private", json.dumps(first))
        self.assertNotIn("23", first["candidates"][0]["signature"])
        pin = ("--expect", first["revision"])
        page = self.symbol("A.run", *pin, path="orders.ts")
        self.assertEqual(page["selected"]["signature"], "static async run(k: number=…): Promise<string>")
        self.assertEqual(page["selected"]["line"], 3)
        self.assertEqual(page["selected"]["startLine"], 2)
        self.assertEqual(page["candidateCallLines"], [6, 7])
        self.assertIn("gap", page)
        self.assertNotIn("sites", page)
        self.assertEqual(self.symbol("run", "--line", "3", "--body", *pin, path="orders.ts")["body"], method)
        self.assertNotIn("body", self.symbol("run", "--body", *pin, path="orders.ts"))
        self.assertFalse(self.home.exists())

    def test_tsx_arrow_and_ts_overloads_require_unique_declarations(self):
        arrow = 'export const Banner = (label: string = "private") => <h1>{label}</h1>;'
        self.save("ui.tsx", arrow + ' const other = "adjacent";')
        self.save("local.ts", "function parse(k: string): number;\nfunction parse(k) {return 1;}\n")
        page = self.symbol("Banner", path="ui.tsx")
        self.assertEqual(page["selected"]["signature"], "Banner(label: string=…)")
        flags = ("--body", "--expect", page["revision"])
        self.assertEqual(self.symbol("Banner", *flags, path="ui.tsx")["body"], arrow)
        self.assertEqual(self.symbol("parse", *flags, path="local.ts")["total"], 2)
        self.assertEqual(self.symbol("parse", *flags, "--line", "2", path="local.ts")["body"],
                         "function parse(k) {return 1;}")
        self.save("local.ts", "function parse( {\n")
        self.assertIn("gap", self.symbol("parse", path="local.ts"))
        self.assertIn("context changed", self.output("symbol", "--path", "ui.tsx", "--name", "Banner", *flags,
                                                     ok=False))

    def test_missing_script_parser_returns_gap_without_text(self):
        from unittest.mock import patch
        import project_map

        self.save("ui.tsx", 'export function Banner() {return "private";}')
        args = ["project_map.py", "--project", str(self.root), "symbol", "--path", "ui.tsx", "--name", "Banner"]
        with patch("sys.argv", args), patch.dict("sys.modules", {"tree_sitter": None}):
            page = project_map.run(*project_map.parse_args())
        self.assertIn("requirements-map.txt", page["gap"])
        self.assertNotIn("private", json.dumps(page))
        self.assertNotIn("selected", page)

    def test_namespaces_and_static_arrow_fields_preserve_the_calling_contract(self):
        self.save("service.ts", """
export namespace Orders.Internal {
    export class Shop {
        static readonly save = async (id: number) => id
    }
    export function* render() { yield 1 }
}
namespace Other { export function render() { return 2 } }
""")
        field = self.symbol("Orders.Internal.Shop.save", path="service.ts")
        self.assertEqual(field["selected"]["signature"], "static async save(id: number)")
        body = self.symbol("save", "--expect", field["revision"], "--body", path="service.ts")
        self.assertEqual(body["body"], "static readonly save = async (id: number) => id")
        self.assertEqual(self.symbol("Orders.Internal.render", path="service.ts")["selected"]["signature"], "*render()")
        self.assertEqual([c["name"] for c in self.symbol("render", path="service.ts")["candidates"]],
                         ["Orders.Internal.render", "Other.render"])
