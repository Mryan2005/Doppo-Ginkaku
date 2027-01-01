"""An as-built draft must only claim relationships supported by a single snapshot."""
from copy import deepcopy
import unittest

if __package__:
    from .map_fixture import MapCase, run_script
else:
    from map_fixture import MapCase, run_script

from pm_as_built import business_model, inventory, render, requirements
from pm_graph import annotate
from project_map import Snapshot


class AsBuiltTests(MapCase):
    def snapshot(self):
        return Snapshot(self.root, set(), None)

    def checked(self, snapshot):
        before = deepcopy(snapshot.data)
        prepared = inventory(snapshot.data)
        chapter = business_model(prepared)
        draft = render(snapshot, prepared)
        self.assertEqual(snapshot.data, before)
        self.assertRegex(draft, r"^# .+ 设计稿\n")
        self.assertIn(chapter + "\n\n## 需求分析（/wish）", draft)
        self.assertNotIn("## 业务建模", "\n".join(requirements(snapshot.data, prepared[-1])))
        self.assertTrue(chapter.startswith("## 业务建模（/business-model）\n"))
        for field in ("关联需求", "参与者", "触发", "业务对象", "流程", "规则与例外", "结果", "来源"):
            self.assertEqual(chapter.count(f"\n**{field}** "), chapter.count("\n### B"))
        self.assertIn("## 建模与详细设计（/design）", draft)
        self.assertIn("- R001 · ", draft)
        self.assertIn("### D001 R001 ", draft)
        self.assertIn("test check_R001:", draft)
        self.assertTrue(draft.endswith("\n"))
        self.assertIn(snapshot.data["architecture"]["stamp"], draft)
        self.assertIn("未确认草稿", draft)
        self.assertIn("未运行", draft)
        check = run_script("check_design_syntax.py", "--format", "markdown", "--require-behavior",
                           "--require-tests", "-", input=draft, text=True)
        self.assertEqual(check.returncode, 0, check.stderr)
        return draft

    def test_route_call_effect_and_test_are_linked_by_identity(self):
        self.save("storage.py", """class History:
    def remove(self, key: int):
        self.last_removed = key
        db.execute("DELETE FROM words WHERE token='private-sql'")

def forget(key, token="private-default"):
    History().remove(key)
""")
        self.save("api.py", """from storage import forget as drop
raise RuntimeError("project must never execute")
@app.delete('/history/{key}', status_code=204)
def remove(key: int):
    drop(key)
""")
        self.save("test_history.py", """from storage import forget
def check():
    forget("private-test")
def test_delete():
    check()
def test_callback():
    register(forget)
""")
        self.save("README.md", "DELETE /history/{key} HTTP 200 token=private-doc\n")
        self.save("tests/fake.py", "@app.get('/secret')\ndef mock(): return 'SELECT * FROM fake'\n")
        draft = self.checked(self.snapshot())
        business = draft.partition("## 需求分析")[0]
        for fact in ("**参与者** 外部调用方", "**触发** 请求 `DELETE /history/{key}`", "输入字段 `key`",
                     "`forget`", "`History.remove`", "相关类 `History`", "History.last_removed", "HTTP 204",
                     "`test_delete test_history.py:5` 涉及 `forget storage.py:6`",
                     "未运行", "**来源** `api.py:4`"):
            self.assertIn(fact, business)
        for hidden in ("words", "storage.py:4", "test_callback", "测试通过", "```"):
            self.assertNotIn(hidden, business)
        behavior = draft.split("```pseudocode")[1].split("```")[0]
        for fact in ("DELETE /history/{key}", "remove", "forget", "History.remove"):
            self.assertIn(fact, behavior)
        for fact in ("api.py:3", "api.py:4", "api.py:5", "storage.py:7", "History.last_removed",
                     "storage.py:3", "HTTP 204", "副作用", "候选测试", "test_delete", "test_history.py:5",
                     "test_history.py:3", "断言", "差异待核对", "README.md:1", "HTTP 200", "words", "storage.py:4"):
            self.assertIn(fact, draft)
        for hidden in (str(self.root), "private-", "test_callback", "/secret", "DELETE FROM", "fake"):
            self.assertNotIn(hidden, draft)

    def test_same_names_and_sibling_calls_do_not_create_paths(self):
        self.save("left.py", "def save(): pass\n")
        self.save("right.py", "def save(): pass\n")
        self.save("app.py", """import left
@app.post('/items')
def submit():
    left.save()
    audit()
def audit(): pass
""")
        self.save("test_others.py", "import right\ndef test_unrelated(): right.save()\n")
        draft = self.checked(self.snapshot())
        entry = draft.split("### D001 R001 `POST /items`")[1].split("### ")[0]
        self.assertIn("left.py:1", entry)
        self.assertNotIn("right.py", entry)
        self.assertNotIn("test_unrelated", entry)
        self.assertIn("test_unrelated", draft)
        behavior = draft.split("```pseudocode")[1].split("```")[0]
        self.assertFalse("save" in behavior and "audit" in behavior)

    def test_map_explanations_and_knowledge_keep_their_provenance(self):
        self.save("work.py", "def save(): pass\ndef edit(): pass\n")
        self.save("store.sql", "CREATE TABLE words (id INTEGER PRIMARY KEY);")
        snapshot = self.snapshot()
        module = next(n for n in snapshot.data["nodes"] if n["kind"] == "local")
        snapshot.annotations = dict(
            architecture=snapshot.data["architecture"]["stamp"],
            business=[dict(name="入库", summary="记录用户词条", room="词典",
                           steps=[dict(file="work.py", line=1, text="接受保存请求", links=[module["id"]]),
                                  dict(file="work.py", line=1, text="确认词条", links=["table:words"])])],
            notes=[dict(id=module["id"], stamp=module["stamp"], what="保存记录", role="更新词典")],
            knowledge=[dict(scope="modules", kind="map", file="work.py", line=1, text="待核对异常场景")])
        annotate(snapshot.data, snapshot.annotations)
        draft = self.checked(snapshot)
        business = draft.partition("## 需求分析")[0]
        self.assertIn("### B001 入库\n\n**关联需求** R001\n", business)
        self.assertIn("### B002 `edit`（业务目标待确认）", business)
        for fact in ("地图标注", "记录用户词条", "接受保存请求", "更新词典", "待核对异常场景", "work.py:1"):
            self.assertIn(fact, draft)
        snapshot.annotations["architecture"] = "old"
        with self.assertRaisesRegex(ValueError, "source changed"):
            render(snapshot)

    def test_public_recursion_stays_bounded_and_does_not_rescan(self):
        self.save("jobs.py", "def start(): return _task()\ndef _task(): return start()\n" +
                  "".join(f"def extra_{i}(): pass\n" for i in range(10)))
        snapshot = self.snapshot()
        self.save("jobs.py", "def later(): pass\n")
        draft = self.checked(snapshot)
        self.assertIn("_task", draft)
        self.assertNotIn("later", draft)
        self.assertEqual(draft.count("test check_R"), 11)
        self.assertIn("未确认与所列入口相关的测试调用", draft)

    def test_all_external_cases_have_a_model_and_checked_skeletons(self):
        self.save("app.py", "".join(f"@app.get('/r{i}')\nasync def read_{i}(key: int=72) -> str:\n"
                                    "    return {'key': key}, 200\n" for i in range(12)))
        self.save("README.md", "".join(f"GET /r{i} HTTP 404\n" for i in range(12)))
        draft = self.checked(self.snapshot())
        self.assertEqual(draft.count("差异待核对"), 12)
        self.assertEqual(draft.count("test check_R"), 12)
        self.assertIn("class 外部调用方(Actor)", draft)
        self.assertIn("参与 R012_read_11", draft)
        self.assertIn("class R012_read_11(UseCase):", draft)
        self.assertIn("### D012 R012", draft)
        self.assertIn("async def read_11(key: int=...) -> str: ...", draft)
        self.assertIn("def test_check_R012(self)", draft)
        self.assertNotIn("=72", draft)
        self.assertIn("模块职责", draft)
        self.assertIn("处理 12 个接口入口", draft)

    def test_annotated_goals_and_distinct_response_branches(self):
        self.save("app.py", """@app.post('/words')
def submit():
    if 'word' not in request.json:
        return {'error': 'private-message'}, 400
    return {'created': True}, 201
""")
        snapshot = self.snapshot()
        api = next(n for n in snapshot.data["nodes"] if n["kind"] == "api")
        snapshot.annotations = dict(architecture=snapshot.data["architecture"]["stamp"], business=[
            dict(name="存词", room="词库", summary="将输入的单词加入词库", steps=[
                dict(file="app.py", line=2, text="检查词条", links=[api["id"]],
                     next=[dict(to=2, label="缺词"), dict(to=3, label="有词")]),
                dict(file="app.py", line=4, text="报告缺少字段", next=[], outcome="failure"),
                dict(file="app.py", line=5, text="报告已创建", outcome="success")])])
        annotate(snapshot.data, snapshot.annotations)
        draft = self.checked(snapshot)
        business = draft.partition("## 需求分析")[0]
        for fact in ("### B001 存词", "检查词条", "缺词", "报告缺少字段", "报告已创建",
                     "HTTP 400", "HTTP 201", "字段并集", "`created`", "`error`"):
            self.assertIn(fact, business)
        wishes, details = draft.split("## 建模与详细设计（/design）")
        self.assertIn("将输入的单词加入词库", wishes)
        self.assertIn("报告缺少字段", details)
        self.assertIn("报告已创建", details)
        self.assertIn("验证响应状态覆盖 HTTP 201、HTTP 400", details)
        self.assertIn("各响应的字段并集包含 created、error", details)
        self.assertIn("{201, 400} <= statuses", details)
        self.assertNotIn("private-message", draft)

    def test_only_explicit_flows_share_cases_and_subset_numbers_follow_the_caller(self):
        self.save("app.py", """class Word:
    text: str = 'private-value'
@app.post('/words?token=private-query')
def submit(word: Word):
    if 'word' not in request.json: return {'error': 'private-message'}, 400
    return {'created': True}, 201
@app.get('/words/{key}')
def read(key: int): return Word()
""")
        self.save("other.py", "@app.get('/words/{key}')\ndef read(key): pass\n")
        snapshot = self.snapshot()
        apis = {n["api"]["handler"]: n["id"] for n in snapshot.data["nodes"]
                if n["kind"] == "api" and n["evidence"][0]["file"] == "app.py"}
        shared = dict(name="词条管理", room="词典", summary="提交并查看词条", steps=[
            dict(file="app.py", line=4, text="检查输入", links=[apis["submit"]],
                 next=[dict(to=2, label="缺词"), dict(to=3, label="有词")]),
            dict(file="app.py", line=5, text="提示补充", next=[], outcome="failure"),
            dict(file="app.py", line=8, text="查看词条", links=[apis["read"]], outcome="success")])
        related = dict(name="词条管理", room="词典", summary="另一个明确标注的流程", steps=[
            dict(file="app.py", line=4, text="提交", links=[apis["submit"]])])
        annotate(snapshot.data, dict(architecture=snapshot.data["architecture"]["stamp"], business=[shared, related]))
        prepared = inventory(snapshot.data)
        by_source = {case.source: case for case in prepared[-1]}
        ordered = [by_source[key] for key in ("`app.py:8`", "`other.py:2`", "`app.py:4`")]
        chapter = business_model((*prepared[:3], ordered))
        self.assertEqual(chapter.count("### B"), 3)
        first, second, third = chapter.split("### B")[1:]
        self.assertIn("**关联需求** R001、R003\n", first)
        self.assertIn("**来源** `app.py:8`、`app.py:4`", first)
        self.assertIn("传输对象 `Word`", first)
        self.assertIn("R003 异常响应 HTTP 400", first)
        self.assertIn("R003 响应状态 HTTP 201", first)
        self.assertNotIn("private-", chapter)
        self.assertIn("**关联需求** R002\n", second)
        self.assertIn("**来源** `other.py:2`", second)
        self.assertNotIn("词条管理", second)
        self.assertIn("**关联需求** R003\n", third)
        self.assertIn("另一个明确标注的流程", third)
        subset = business_model((*prepared[:3], ordered[2:]))
        self.assertEqual(subset.count("**关联需求** R001\n"), 2)
        self.assertNotIn("R002", subset)
        self.assertNotIn("app.py:8", subset)
        self.assertEqual(business_model((*prepared[:3], [])), "")

    def test_only_a_linked_transfer_establishes_a_target_table(self):
        self.save("app.py", """@app.delete('/words/{key}')
def remove(key: int):
    db.execute("DELETE FROM words WHERE id=?", [key])
""")
        snapshot = self.snapshot()
        arch = snapshot.data["architecture"]
        flow = dict(name="移除词条", room="词典", summary="按标识移除词条", steps=[
            dict(file="app.py", line=2, text="接收请求", links=["api:app.py:1:DELETE"])])
        delete = dict(source="local:app", target="table:words", kind="delete", file="app.py", line=3,
                      objectId=arch["transferObjects"][0]["id"])
        annotate(snapshot.data, dict(architecture=arch["stamp"], business=[flow], transfers=[delete]))
        self.assertNotIn("目标表", business_model(inventory(snapshot.data)))
        annotate(snapshot.data, dict(architecture=arch["stamp"], transfers=[dict(delete, flowId="flow:0")]))
        chapter = business_model(inventory(snapshot.data))
        self.assertIn("删除操作涉及 `key`，目标表为 `words`", chapter)
        self.assertNotIn("删除 `key`", chapter)
        self.assertNotIn("DELETE FROM", chapter)

    def test_parameter_hints_only_use_the_bound_entry_when_other_object_evidence_is_missing(self):
        self.save("words.py", """@app.post('/favorites')
def add(word: str='private-default'): pass
@app.get('/favorites')
def listing(): pass
@app.post('/words/{key}')
def edit(key: int, word: str): pass
class Commands:
    def clear(self): pass
    @classmethod
    def reset(cls): pass
""")
        self.save("other.py", "def add(unrelated: str): pass\n")
        prepared = inventory(self.snapshot().data)
        chapter = business_model((*prepared[:3], [c for c in prepared[-1] if "words.py" in c.source]))
        self.assertIn("**业务对象** 入口参数 `word: str`，业务含义待确认", chapter)
        self.assertEqual(chapter.count("入口参数"), 1)
        self.assertEqual(chapter.count("**业务对象** 待确认"), 3)
        self.assertIn("输入字段 `key`", chapter)
        self.assertNotIn("private-default", chapter)
        self.assertNotIn("unrelated", chapter)

    def test_class_skeletons_keep_receiver_and_parameter_conventions(self):
        self.save("commands.py", """class Commands:
    @classmethod
    def create(cls, *, label: str='private-value'): pass
    @staticmethod
    def clear(scope: int, /): pass
    async def load(self, term: str) -> str: pass
""")
        draft = self.checked(self.snapshot())
        self.assertIn("@classmethod\n    def create(cls, *, label: str=...)", draft)
        self.assertIn("@staticmethod\n    def clear(scope: int, /)", draft)
        self.assertIn("async def load(self, term: str) -> str:", draft)
        self.assertNotIn("private-value", draft)

    def test_non_http_evidence(self):
        for name, source, label in (
                ("schema.sql", "CREATE TABLE items (v TEXT DEFAULT 'private-value')", "items"),
                ("dto.py", "class Record:\n    number: int\n", "number"),
                ("message.py", "def WndProc(hwnd, msg, w, l):\n    if msg == 74: receive()\n", "WM_COPYDATA")):
            with self.subTest(name=name):
                self.save(name, source)
                draft = self.checked(self.snapshot())
                business = draft.partition("## 需求分析")[0]
                if name == "message.py":
                    self.assertIn("**触发** 收到 `WM_COPYDATA`", business)
                else:
                    self.assertIn("数据对象线索（流程待确认）", business)
                    self.assertIn("**触发** 待确认", business)
                    self.assertIn("**结果** 待确认", business)
                    self.assertIn("**来源** `" + name + ":1`", business)
                self.assertIn(label, draft)
                self.assertNotIn("private-value", draft)
                if name == "schema.sql":
                    self.assertNotIn("```python", draft)
                    self.assertIn("字段 v", draft)
                if name == "dto.py":
                    self.assertIn("class Record:\n    number: int", draft)
                (self.root / name).unlink()

    def test_no_implementation_evidence(self):
        self.assertEqual(render(self.snapshot()), "")
        self.assertEqual(business_model(inventory(self.snapshot().data)), "")
        self.save("README.md", "GET /words HTTP 200")
        self.save("main.py", "import os\nSECRET = 'private'\n")
        self.save("tests/fixtures.py", "class Fake:\n    value: int\n    def run(self): pass\n")
        self.save("tests/data.sql", "CREATE TABLE words (id INTEGER)")
        self.save("test_app.py", "@app.get('/words')\ndef test_words(): pass\n")
        self.save("conftest.py", "def fixture(): pass\n")
        self.assertEqual(render(self.snapshot()), "")

    def test_acceptance_script_and_test_entries_are_not_business_features(self):
        self.save("acceptance.py", """def forbidden(): raise AssertionError
def test_nonpositive(): forbidden()
""")
        self.assertEqual(render(self.snapshot()), "")
        self.save("sample.py", """def test_example(): pass
class TestFeature:
    def test_check(self): self.value = 1
""")
        self.assertEqual(render(self.snapshot()), "")
        self.save("service.py", """def test_local(): pass
def suggest(): pass
""")
        draft = self.checked(self.snapshot())
        self.assertIn("suggest", draft)
        self.assertEqual(draft.count("test check_R"), 1)
        for name in ("test_example", "test_local", "test_nonpositive", "forbidden", "TestFeature"):
            self.assertNotIn(name, draft)


if __name__ == "__main__":
    unittest.main()
