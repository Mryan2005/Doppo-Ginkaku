"""Multi-language source evidence from disposable projects. No toolchains or network."""
import json
import unittest
from unittest.mock import patch

if __package__:
    from .map_fixture import MapCase
else:
    from map_fixture import MapCase

from pm_graph import graph
from pm_multi import MultiSnapshot
from pm_reading import read_project


class LanguageMapTests(MapCase):
    def setUp(self):
        super().setUp(".")
        self.projects = [self.root / "web", self.root / "api"]

    def test_modules_and_type_evidence(self):
        examples = {
            "api/A.kt": ("import a.b.C\ndata class Book(val n: Int)", "Kotlin", "a.b.C"),
            "api/B.java": ("import a.b.C; class Book {}", "Java", "a.b.C"),
            "api/C.cs": ("using System.IO; public record Book();", "C#", "System.IO"),
            "api/D.rs": ("use std::io; pub struct Book {}", "Rust", "std::io"),
            "api/E.go": ('import (\n"net/http"\n)\ntype Book struct {}', "Go", "net/http"),
            "api/F.php": (r"<?php use App\Page; class Book {}", "PHP", r"App\Page"),
            "api/G.swift": ("import Foundation\nstruct Book {}", "Swift", "Foundation"),
            "api/H.rb": ("require 'json'\nclass Book\nend", "Ruby", "json"),
            "api/I.dart": ("import 'dart:io'; class Book {}", "Dart", "dart:io"),
            "api/J.cpp": ('#include "book.h"\nclass Book {};', "C/C++", "book.h"),
            "api/K.c": ('#include <stdio.h>\nstruct Book {};', "C/C++", "<stdio.h>"),
            "web/L.ts": ("import x from 'pkg'; export interface Book {}", "TypeScript", "pkg"),
            "web/M.js": ("const x = require('pkg'); class Book {}", "JavaScript", "pkg"),
        }
        for file, (code, _, _) in examples.items():
            self.save(file, code)
        data = MultiSnapshot(self.projects).data
        modules = {n["files"][0]: n for n in data["nodes"] if n["kind"] == "local"}
        self.assertEqual(set(modules), set(examples))
        for file, (_, lang, package) in examples.items():
            with self.subTest(file=file):
                node = modules[file]
                self.assertEqual(node["language"], lang)
                self.assertEqual(node["classes"][0]["name"], "Book")
                self.assertEqual(node["evidence"][0]["module"], package)
                cls = read_project(data, target=node["classes"][0]["id"])
                self.assertEqual(cls["owner"], node["id"])
        self.assertFalse(data["edges"])
        self.assertIn("Go", data["projects"][1]["languages"])
        self.assertIn("local:E.go", {n["id"] for n in graph(self.projects[1])["nodes"]})

    def test_static_requests_and_ambiguous_routes(self):
        self.save("web/page.vue", """<template>fetch('/books')</template>
<!-- <script>fetch('/books')</script> -->
<script setup lang="ts">
import { x } from '../api/shared';
fetch('/v1/books?token=private-value');
fetch('/books');
fetch('/go');
axios.post('/cs');
fetch('/php');
fetch('/rust');
fetch('/rb');
fetch('/express');
</script>""")
        self.save("api/shared.ts", "export const x = 5")
        self.save("api/App.kt", '''@RequestMapping("/v1")
class App {
    @GetMapping("/books") fun books() {}
    // @GetMapping("/books")
    @GetMapping("/books" + version) fun old() {}
}''')
        self.save("api/main.go", 'import "net/http"\nfunc main(){ http.HandleFunc("GET /go", h) }')
        self.save("api/App.cs", 'app.MapPost("/cs", h);')
        self.save("api/api.php", "<?php Route::get('/php', cb);")
        self.save("api/lib.rs", '#[get("/rust")] async fn list() {}')
        self.save("api/routes.rb", "get '/rb' do\nend")
        self.save("api/app.js", "const express=require('express'); const app=express(); app.get('/express', handler)")
        snapshot = MultiSnapshot(self.projects)
        data = snapshot.data
        calls = [e for e in data["edges"] if e.get("crossProject")]
        self.assertEqual(len(calls), 8, calls)
        self.assertEqual(sorted(e["line"] for e in calls), [4, 5, 7, 8, 9, 10, 11, 12])
        self.assertNotIn("private-value", json.dumps(data))
        self.assertEqual(len(data["nodes"]), len({n["id"] for n in data["nodes"]}))
        self.save("api/shared.js", "export const x = 12")
        self.save("api/More.java", 'class More { @GetMapping("/v1/books") void get() {} }')
        snapshot.refresh()
        self.assertEqual(sum(bool(e.get("crossProject")) for e in snapshot.data["edges"]), 6)
        self.assertTrue(any("匹配多个" in w["message"] for w in snapshot.data["warnings"]))

    def test_relative_imports_use_only_selected_files(self):
        self.save("web/page.dart", "import '../api/models.dart';")
        self.save("api/models.dart", "class Book {}")
        self.save("web/include.c", '#include "../api/shared.h"')
        self.save("api/shared.h", "struct Book {};")
        self.save("web/shadow.js", "function demo(require) {require('../api/lib.js')}")
        self.save("api/lib.js", "export class Lib {}")
        self.save("web/external.ts", "import 'https://example.com/private'; import '../hidden/lib';")
        self.save("hidden/lib.ts", "export class Hidden {}")
        data = MultiSnapshot(self.projects).data
        self.assertNotIn("private", json.dumps(data))
        self.assertNotIn("Hidden", json.dumps(data))
        self.assertCountEqual([(e["source"], e["target"]) for e in data["edges"] if e.get("crossProject")], [
            ("p1:local:page.dart", "p2:local:models.dart"), ("p1:local:include.c", "p2:local:shared.h")])

    def test_missing_parser_retains_script_module_only(self):
        self.save("web/client.ts", "fetch('/test'); class Foo {}")
        self.save("api/main.java", 'class API { @GetMapping("/test") void f() {} }')
        with patch.dict("sys.modules", {"tree_sitter": None}):
            data = MultiSnapshot(self.projects).data
        self.assertIn("p1:local:client.ts", {n["id"] for n in data["nodes"]})
        self.assertNotIn("Foo", json.dumps(data))
        self.assertFalse(any(e.get("crossProject") for e in data["edges"]))

    def test_skip_non_code_and_unbound_calls(self):
        self.save("web/other.svelte", "<p>fetch('/test')</p>\n<script>fetch('/test')</script>")
        self.save("api/fake.kt", '''// @GetMapping("/test")
val fake = """ @GetMapping("/test") """
@RequestMapping(prefix)
class App { @GetMapping("/test") fun f() {} }''')
        self.save("api/fake.js", "cache.get('/test', value);")
        self.save("api/fake.cs", '/* app.MapGet("/test", f); */')
        self.save("api/fake.go", 'http.HandleFunc("/test", f)')
        self.save("api/node_modules/fake.js", "class Ignored {}")
        self.save("api/large.rs", " " * (2 * 1024 * 1024 + 1))
        data = MultiSnapshot(self.projects).data
        self.assertFalse(data["edges"])
        self.assertFalse(any(n["kind"] == "api" for n in data["nodes"]))
        self.assertNotIn("Ignored", json.dumps(data))
        self.assertTrue(any("2 MiB" in w["message"] for w in data["warnings"]))


if __name__ == "__main__":
    unittest.main()
