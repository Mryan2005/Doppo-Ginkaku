"""Exercise change-based selection with real modules, distractors and incomplete graphs."""
import unittest

if __package__:
    from .map_fixture import MapCase
else:
    from map_fixture import MapCase

from pm_regression import regression_plan
from pm_workspace import test_source as is_protected_test


class TestRegressionLanguages(MapCase):
    def plan(self, *files, limit=50):
        return regression_plan(self.root, list(files), limit)

    def test_mixed_changes_reach_callers_without_selecting_sibling_tests(self):
        self.save("shop/Cost.java", "package shop; public class Cost { public static int cap(int n){return n;} }")
        self.save("orders/Cart.kt", "package orders\nimport shop.Cost as C\nfun total() = C.cap(2)")
        test = "src/test/kotlin/orders/CartTest.kt"
        self.save(test, "package orders\nclass CartTest { fun run() = total() }")
        self.save("src/test/kotlin/other/CartTest.kt", "package other\nclass CartTest { fun run() = total() }")
        self.save("src/test/java/shop/CostTest.java", 'package shop; class CostTest { String v="Cost"; /* Cost */ }')
        self.save("pkg/limit.go", "package pkg\nfunc Limit() int { return 4 }")
        self.save("pkg/limit_test.go", "package pkg\nfunc TestLimit() { Limit() }")
        self.save("pkg/other_test.go", 'package pkg\n// Limit()\nfunc TestOther() { println("Limit") }')
        self.save("fork/limit_test.go", "package pkg\nfunc TestLimit() { Limit() }")
        self.save("core.py", "def cap(): return 4")
        self.save("test_core.py", "import core\ndef test_limit(): assert core.cap() == 4")
        changes = ["shop/Cost.java", "pkg/limit.go", "core.py"]
        result = self.plan(*changes)
        self.assertEqual(result["tests"], sorted([test, "pkg/limit_test.go", "test_core.py"]))
        self.assertEqual(result["gapCount"], 0)
        self.assertTrue(self.plan(*changes, limit=2)["truncated"])

    def test_typescript_reexports_and_runtime_extension_keep_the_real_paths(self):
        self.save("a/module/value.ts", "export const value = 7;")
        self.save("a/module/index.ts", "export {value} from './value.js';")
        self.save("a/read.spec.tsx", "import {value} from './module'; expect(value).toBe(7);")
        self.save("a/other.test.ts", '''// import './module';\nconst text = "require('./module')";''')
        self.save("b/module/value.ts", "export const value = 3;")
        self.save("b/read.test.ts", "import {value} from './module/value';")
        self.save("a/__tests__/read.cjs", "const r = require('../module');")
        for stage in ("dev", "verify"):
            with self.subTest(stage=stage):
                report = self.read_json("context", "--stage", stage, "--no-save", "--change", "a/module/value.ts")
                self.assertEqual(report["regression"]["tests"], ["a/__tests__/read.cjs", "a/read.spec.tsx"])
                self.assertEqual(report["regression"]["gaps"], [])
        self.assertFalse(self.home.exists())

    def test_header_and_jvm_candidates_survive_cycles(self):
        self.save("shop/Quota.java", "package shop; public record Quota(int max) {}")
        self.save("shop/QuotaTest.java", "package shop; class QuotaTest { Quota q = new Quota(4); }")
        self.save("shop/OtherTest.java", "package shop; class OtherTest {}")
        self.save("src/limits.hpp", '#pragma once\n#include "config.h"')
        self.save("src/config.h", '#pragma once\n#include "limits.hpp"')
        self.save("tests/limit_test.cpp", '#include "../src/limits.hpp"')
        self.save("tests/other_test.cpp", '// #include "../src/limits.hpp"')
        plan = self.plan("shop/Quota.java", "src/config.h")
        self.assertEqual(plan["tests"], ["shop/QuotaTest.java", "tests/limit_test.cpp"])
        self.assertEqual(plan["gapCount"], 0)

    def test_deleted_unresolved_and_ambiguous_do_not_enable_deferral(self):
        self.save("src/val.ts", "export const v = 4")
        self.save("src/val.js", "export const v = 5")
        self.save("src/value.spec.ts", "import {v} from './val';")
        self.save("src/gone.test.js", "import './gone.js';")
        report = self.read_json("context", "--stage", "dev", "--no-save", "--change", "src/val.ts",
                                "--change", "src/gone.js")
        self.assertNotIn("devTestScope", report)
        self.assertTrue(report["tokenEstimate"]["provisional"])
        self.assertIn("src/gone.js", report["regression"]["gaps"])
        self.assertIn("src/value.spec.ts", report["regression"]["gaps"])
        self.assertIn("src/value.spec.ts", report["regression"]["tests"])

    def test_dynamic_load_and_local_reexports_report_only_proven_candidates(self):
        self.save("core.mts", "export const limit = 2")
        self.save("load.spec.mts", "it('x', async () => await import('./core.mjs'));")
        self.save("unknown.test.ts", "import(getPath())")
        self.save("mock.test.ts", "function stub(require) { return require('./core.mts'); }")
        result = self.plan("core.mts")
        self.assertEqual(result["tests"], ["load.spec.mts"])
        self.assertEqual(result["gaps"], ["unknown.test.ts"])

    def test_static_import_and_shadowing_in_other_packages(self):
        self.save("src/Base.java", "package first; public class Base { public static int cap() {return 2;} }")
        self.save("src/another/Base.java", "package second; public class Base {}")
        self.save("src/test/java/CapIT.java", "package api; import static first.Base.cap; class CapIT { int v = cap(); }")
        self.save("suite/OtherTest.java", "package api; import second.Base; class OtherTest { Base x; }")
        self.assertEqual(self.plan("src/Base.java")["tests"], ["src/test/java/CapIT.java"])

    def test_no_test_inference_from_an_unrelated_kotlin_member(self):
        self.save("Profile.kt", "package user\nclass Profile { fun run() = 1 }")
        self.save("src/test/kotlin/ProfileSpec.kt", "package user\nclass ProfileSpec { val p = Profile() }")
        self.save("OtherTest.kt", "package user\nclass OtherTest { fun run() = 2 }")
        self.assertEqual(self.plan("Profile.kt")["tests"], ["src/test/kotlin/ProfileSpec.kt"])

    def test_unreadable_source_remains_a_gap_even_if_a_test_was_found(self):
        self.save("a.go", "package p\nfunc Sum() {}")
        self.save("a_test.go", "package p\nfunc TestSum() { Sum() }")
        self.save("bad.go", "").write_bytes(b"\xff\x00")
        plan = self.plan("a.go")
        self.assertEqual(plan["tests"], ["a_test.go"])
        self.assertEqual(plan["gaps"], ["bad.go"])

    def test_go_receiver_and_plain_function_in_one_file(self):
        self.save("repo/types.go", "package repo\ntype Service struct{}")
        self.save("repo/service.go", "package repo\nfunc (s *Service) Page() int {return 2}\nfunc Empty() int {return 0}")
        self.save("repo/page_test.go", "package repo\nfunc TestPage() { s:=Service{}; _ = s.Page() }")
        self.save("repo/empty_test.go", "package repo\nfunc TestEmpty() { _ = Empty() }")
        self.save("repo/other_test.go", "package repo\nfunc TestOther() { Page := 3; _ = Page }")
        self.assertEqual(self.plan("repo/service.go")["tests"], ["repo/empty_test.go", "repo/page_test.go"])

    def test_require_alias_and_es_import_produce_the_same_regression_scope(self):
        self.save("keys.ts", "export const key = 4")
        self.save("legacy.test.ts", "import access = require('./keys'); expect(access.key).toBe(4);")
        self.save("current.test.ts", "import {key} from './keys'; expect(key).toBe(4);")
        self.assertEqual(self.plan("keys.ts")["tests"], ["current.test.ts", "legacy.test.ts"])

    def test_custom_test_names_and_uncertain_receiver_types_block_deferral(self):
        self.save("shop/Quote.java", "package shop; public class Quote {}")
        self.save("shop/QuoteTest.java", "package shop; class QuoteTest { Quote q; }")
        self.save("suite/QuoteIT.java", "package shop; class QuoteIT { Quote q; }")
        self.save("repo/file.go", "package repo\nfunc (s Service) Read() int {return 3}")
        self.save("repo/file_test.go", "package repo\nfunc TestRead() { _ = f.Read() }")
        page = self.read_json("context", "--stage", "dev", "--no-save", "--change", "shop/Quote.java",
                              "--change", "repo/file.go")
        self.assertNotIn("devTestScope", page)
        self.assertEqual(page["regression"]["gaps"], ["repo/file_test.go", "suite/QuoteIT.java"])
        self.assertEqual(page["regression"]["tests"], ["repo/file_test.go", "shop/QuoteTest.java"])

    def test_go_constants_and_package_variables_are_not_masked_by_a_function_hit(self):
        self.save("shop/limit.go", """package shop
const Standard = 2
const (
    Premium = int((2 + 2))
    Bulk = 10
)
var First, Last = 1, 20
func Cap() int { const Local = 1; return Local }
""")
        for name in ("Standard", "Premium", "Bulk", "Last", "Local", "Cap"):
            self.save(f"shop/{name}_test.go", f"package shop\nfunc Test{name}() {{ _ = {name} }}")
        plan = self.plan("shop/limit.go")
        self.assertEqual(plan["tests"], [f"shop/{key}_test.go" for key in ("Bulk", "Cap", "Last", "Premium", "Standard")])
        self.assertFalse(plan["gaps"])

    def test_candidate_names_do_not_freeze_production_sources(self):
        source = "store/src/main/java/shop/OrderSpec.java"
        self.save(source, "package shop; public class OrderSpec {}")
        self.save("store/src/test/java/shop/OrderTest.java", "package shop; class OrderTest { OrderSpec order; }")
        self.assertEqual(self.plan(source)["tests"], ["store/src/test/java/shop/OrderTest.java"])
        self.assertFalse(is_protected_test(source))
        self.assertFalse(is_protected_test("limits/OrderSpec.kt"))
        self.assertFalse(is_protected_test("server/AUDIT.java"))
        self.assertTrue(is_protected_test("src/test/java/shop/OrderSpec.java"))

    def test_jvm_fully_qualified_calls_and_nonstandard_production_layouts(self):
        java, kotlin = "shop/AUDIT.java", "shop/RuleSpec.kt"
        self.save(java, "package shop; public class AUDIT { public static int cap() {return 2;} }")
        self.save(kotlin, "package shop\ndata class RuleSpec(val amount: Int)")
        self.save("tests/ImportTest.java", "package tests; import shop.AUDIT; class ImportTest { int a=AUDIT.cap(); }")
        self.save("tests/CallTest.java", "package tests; class CallTest { int a=shop.AUDIT.cap(); }")
        self.save("tests/RuleTest.kt", "package tests\nclass RuleTest { val rule = shop.RuleSpec(5) }")
        self.save("tests/IgnoreTest.java", 'package tests; class IgnoreTest { String s="shop.AUDIT.cap()"; }')
        self.assertEqual(self.plan(java)["tests"], ["tests/CallTest.java", "tests/ImportTest.java"])
        self.assertEqual(self.plan(kotlin)["tests"], ["tests/RuleTest.kt"])

    def test_qualified_extension_joins_the_function_and_not_its_receiver_type(self):
        self.save("view/Value.kt", "package view\nfun Int?.getOrZero() = this ?: 0")
        self.save("view/KindTest.kt", "package view\nclass KindTest { fun verify() = check(1.getOrZero() == 1) }")
        self.save("view/OtherTest.kt", "package view\nclass OtherTest { val size: Int = 3 }")
        self.assertEqual(self.plan("view/Value.kt")["tests"], ["view/KindTest.kt"])

    def test_a_hit_does_not_cover_a_second_unrelated_change(self):
        self.save("p/found.go", "package p\nfunc Add() {}")
        self.save("p/missing.go", "package p\nfunc Other() {}")
        self.save("p/add_test.go", "package p\nfunc TestAdd() { Add() }")
        plan = self.plan("p/found.go", "p/missing.go")
        self.assertEqual(plan["tests"], ["p/add_test.go"])
        self.assertEqual(plan["gaps"], ["p/missing.go"])
        self.assertEqual(self.plan("p/add_test.go")["tests"], ["p/add_test.go"])


if __name__ == "__main__":
    unittest.main()
