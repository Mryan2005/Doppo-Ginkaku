"""Round trips through /init, the two /design review CLIs, and /wish intake."""
import json
import os
from uuid import UUID

if __package__:
    from .map_fixture import MAP, SCRIPTS, MapCase
else:
    from map_fixture import MAP, SCRIPTS, MapCase

TOOL = SCRIPTS / "init_design.py"
DRAFTS = SCRIPTS / "requirement_drafts.py"


# Only the isolated Codex process is substituted. The real syntax and coverage checks still run.
REVIEWER = """#!/usr/bin/env python3
import json, os, sys
from pathlib import Path
root = Path(__file__).parent
packet = json.load(sys.stdin)
role = "logic" if "coverage" in packet else "syntax"
assert os.environ["SDF_ISOLATED_REVIEW"] == "1"
if role == "syntax":
    assert packet["require_behavior"] and packet["require_tests"]
(root / (role + ".json")).write_text(json.dumps(packet))
mode = (root / "mode").read_text()
if mode == "mutate" and role == "logic":
    (root / "project/app.py").write_text("def changed(): pass")
fail = mode == role
thread = "shared" if mode == "shared" else role
print(json.dumps(dict(type="thread.started", thread_id=thread)))
print(json.dumps(dict(type="turn.started")))
print(json.dumps(dict(type="turn.completed")))
answer = dict(verdict="fail", diagnostics=[dict(line=1, message="rejected")]) if fail else dict(verdict="pass", diagnostics=[])
if role == "logic" and mode != "missing-checks":
    answer["safeguards"] = {key: dict(status="pass", evidence="R001 uses only local fixture data")
                            for key in ("privacy", "security")}
Path(sys.argv[sys.argv.index("--output-last-message")+1]).write_text(json.dumps(answer))
"""


TWICE = """# 计算设计稿
## 需求分析（/wish）
- R001 · 调用方需要输入一个整数得到两倍值，业务动机待确认 · 来源 `main.go:2`
## 建模与详细设计（/design）
输入整数 → 加法 → 返回整数。无存储状态。
### D001 R001 计算两倍
```pseudocode
def twice(x):
    return x + x
test doubled:
    when:
        result = twice(3)
    then:
        assert result == 6
```
```go
func twice(x int) int { panic("待实现") }
```
```go
func TestDoubled(t *testing.T) { if twice(3) != 6 { t.Fail() } } // doubled
```
"""


class InitDesign(MapCase):
    def setUp(self):
        super().setUp(home="home")
        self.mode = self.work / "mode"
        self.mode.write_text("pass")
        self.env.update(OPENAI_API_KEY="fixture", PATH=str(self.work) + os.pathsep + os.environ["PATH"])
        fake = self.work / "codex"
        fake.write_text(REVIEWER)
        fake.chmod(0o700)
        self.source = self.root / "app.py"
        self.source.write_text("""raise RuntimeError('must not run')
@app.post("/favorites")
def add(word: str):
    if not word:
        return {"error": "fixture-secret"}, 400
    return {"added": True}, 201
@app.get("/favorites")
def listing():
    return {"words": []}, 200
""")

    def run_cli(self, *args, tool=TOOL, data=None, error=False):
        result = self.invoke(*args, tool=tool, input=json.dumps(data) if data else "", cwd=self.work)
        self.assertNotIn("Traceback", result.stderr)
        self.assertEqual(bool(result.returncode), error, result.stderr or result.stdout[:140])
        return result.stderr if error else result.stdout

    def test_preview_no_write_no_review(self):
        content = self.run_cli("--no-save")
        self.assertLess(content.index("产品定义（/product）"), content.index("业务建模（/business-model）"))
        self.assertLess(content.index("业务建模（/business-model）"), content.index("需求分析（/wish）"))
        self.assertLess(content.index("需求分析（/wish）"), content.index("建模与详细设计（/design）"))
        for word in ["- R001 ·", "D001 R001", "D002 R002", "app.py:", "```uml", "```pseudocode",
                     "test check_R001:", "```python", "def add(word: str)", "400"]:
            self.assertIn(word, content)
        self.assertNotIn("fixture-secret", content)
        self.assertEqual(list(self.root.iterdir()), [self.source])
        self.assertFalse(self.home.exists())
        self.assertFalse((self.work / "syntax.json").exists())

    def test_product_only_distinguishes_documented_scope_and_observed_callers(self):
        text = self.run_cli("--check-product")
        self.assertIn("外部调用方", text)
        self.assertIn("实际使用者待确认", text)
        self.assertNotIn("读者", text)
        self.save("README.md", """# 词典
用途：查询释义和回看收藏
使用者：读者
边界：词条在外部编辑系统维护
```text
使用者：示例管理员
```
token=<redacted>
""")
        prior = self.save("docs/requirements/product.md", "# 现有定义\n**使用者** 课程平台\n")
        before = {p: p.read_bytes() for p in self.root.rglob("*") if p.is_file()}
        text = self.run_cli("--check-product")
        for item in ("查询释义和回看收藏", "读者", "词条在外部编辑系统维护", "课程平台", "核对差异",
                     "README.md:3", "product.md:2", "POST /favorites", "app.py:3"):
            self.assertIn(item, text)
        for item in ("示例管理员", "<redacted>", "fixture-secret", "业务建模", "需求分析", "建模与详细设计", "R001", "B001"):
            self.assertNotIn(item, text)
        for args in (("--draft", "-"), ("--output", "docs/design/new.md"), ("--rewrite-from", prior.name),
                     ("--module", "读回=R002"), ("--check-wish",), ("--check-business",)):
            self.run_cli("--check-product", *args, error=True)
        self.assertEqual(before, {p: p.read_bytes() for p in self.root.rglob("*") if p.is_file()})
        self.assertFalse(self.home.exists())
        self.assertFalse((self.work / "syntax.json").exists())

    def test_product_from_readme_without_code_stays_a_documented_goal(self):
        self.source.unlink()
        self.assertIn("缺少可核实的产品依据", self.run_cli("--check-product"))
        readme = self.save("README.zh.md", "# 借还登记\n本程序面向社团成员，提供相机借还登记。\n用途：token fixture-secret\n")
        for args in (("--check-product",), ("--no-save",)):
            text = self.run_cli(*args)
            self.assertIn("提供相机借还登记", text)
            self.assertIn("**使用者** 社团成员（文档目标）", text)
            self.assertIn("README.zh.md:2", text)
            self.assertIn("待确认", text)
            self.assertNotIn("fixture-secret", text)
            self.assertNotIn("## 业务建模", text)
        self.assertEqual(list(self.root.iterdir()), [readme])
        self.save("docs/design.md", "# 旧设计")
        text = self.run_cli("--no-save")
        self.assertIn("未生成新的需求分析", text)
        self.assertEqual(text.count("未识别到 /wish 编号条目"), 1)
        self.assertFalse(self.home.exists())

    def test_inferred_product_carries_only_its_pinned_excerpts_into_review(self):
        lines = ["**用途：** 回看收藏", "使用者：词典读者", "边界：词库编辑由外部负责"]
        self.save("README.md", "# 词典\n" + "\n".join(lines) + "\n用途：token fixture-secret")
        draft = self.shared_input()
        draft["project_context"] = json.loads(self.run_cli(
            "context", "--stage", "design", "--no-save", "--file", "README.md", tool=MAP))["project_context"]
        draft["evidence"].append(dict(source="README.md:2", text=lines[0]))
        self.run_cli("--draft", "-", data=draft)
        packet = json.loads((self.work / "logic.json").read_bytes())
        excerpts = [e for e in packet["evidence"] if e["source"].startswith("README.md:")]
        self.assertCountEqual(excerpts, [dict(source=f"README.md:{i}", text=value)
                                        for i, value in enumerate(lines, 2)])
        self.assertNotIn("fixture-secret", str(packet))
        self.assertIn("**用途** 回看收藏", self.run_cli("--check-product"))

    def test_product_definition_is_reviewed_once_and_shared_across_requirements(self):
        draft = self.shared_input()
        chapter = """## 产品定义（/product）
**用途** 词典收藏提交和查询，持久化待确认。
**使用者** 词典客户端，终端用户待确认。
**边界** 处理收藏请求，词条的编辑责任待核对。
**来源** `app.py:3`、`app.py:8`

"""
        start = "## 业务建模（/business-model）"
        for invalid in (chapter * 2, chapter.replace("**边界**", "**用途**"),
                        chapter.replace("**用途**", "**功能**"), chapter.replace("app.py:3", "app.py:99")):
            body = draft["design"].replace(start, invalid + start)
            self.assertIn("产品定义", self.run_cli("--draft", "-", data=dict(draft, design=body), error=True))
        late = draft["design"].replace("## 需求分析", chapter + "## 需求分析")
        self.assertIn("之前", self.run_cli("--draft", "-", data=dict(draft, design=late), error=True))
        self.assertFalse((self.work / "syntax.json").exists())
        self.assertFalse((self.root / "docs").exists())
        draft["design"] = draft["design"].replace(start, chapter + start)
        self.run_cli("--draft", "-", "--module", "读回=R002", data=draft)
        reviewed = json.loads((self.work / "logic.json").read_bytes())["design"]
        self.assertEqual(reviewed, json.loads((self.work / "syntax.json").read_bytes())["content"])
        self.assertEqual(reviewed.count(chapter), 1)
        self.save("docs/export.md", draft["design"])
        split = json.loads(self.run_cli("split", "docs/export.md", "--no-save", tool=DRAFTS))
        for part in split["preview"].values():
            text = part.get("business") or part["wish"]
            self.assertIn("产品定义见原稿 docs/export.md", text)
            self.assertNotIn("词典客户端", text)
        root = self.root / "docs/requirements"
        product = root / "product.md"
        self.assertEqual([p for p in root.rglob("*.md") if "词典客户端" in p.read_text()], [product])
        self.assertIn("**来源** `app.py:3`、`app.py:8`", product.read_text())
        self.run_cli("reindex", tool=DRAFTS)
        self.assertIn("[产品定义](product.md)", (root / "INDEX.md").read_text())
        self.assertIn("R002", self.run_cli("search", "R002", tool=DRAFTS))
        saved = {p: p.read_bytes() for p in root.rglob("*.md")}
        self.assertIn("保留", self.run_cli())
        self.assertEqual(saved, {p: p.read_bytes() for p in root.rglob("*.md")})

    def test_unstructured_product_takes_precedence_over_readme_in_a_legacy_review(self):
        name = "docs/requirements/product.md"
        self.save(name, "读者只查询词条，编辑由外部平台负责。")
        self.save("README.md", "Users can look up words.\n**用途：** 编辑词条\n使用者：编辑人员\n")
        text = self.run_cli("--check-product")
        self.assertIn("原稿未自动识别", text)
        self.assertIn("**用途** 编辑词条", text)
        self.assertNotIn("can look up words", text)
        draft = self.reviewed_input()
        draft["project_context"] = json.loads(self.run_cli(
            "context", "--stage", "design", "--no-save", "--file", name, "--file", "README.md",
            tool=MAP))["project_context"]
        text = self.run_cli("--draft", "-", "--no-save", data=draft)
        self.assertIn("请先回读", text)
        self.assertNotIn("编辑词条", text)
        self.assertNotIn("编辑人员", text)

    def test_manual_product_is_pinned_preserved_and_never_counted_as_a_design(self):
        name = "docs/requirements/product.md"
        original = "# 手写定义\n用途：保留用户收藏记录\n"
        product = self.save(name, original)
        draft = self.reviewed_input()
        self.assertIn("--file", self.run_cli("--draft", "-", data=draft, error=True))
        draft["project_context"] = json.loads(self.run_cli(
            "context", "--stage", "design", "--no-save", "--file", name, tool=MAP))["project_context"]
        product.write_text(original + "人工补充")
        self.assertIn("修订", self.run_cli("--draft", "-", data=draft, error=True))
        self.assertFalse((self.work / "syntax.json").exists())
        product.write_text(original)
        contrary = """## 产品定义（/product）
**用途** 维护词典内容
**使用者** 编辑
**边界** 维护词条
**来源** `app.py:3`

"""
        changed = draft["design"].replace("## 需求分析", contrary + "## 需求分析")
        self.assertIn("候审产品定义", self.run_cli("--draft", "-", data=dict(draft, design=changed), error=True))
        self.assertFalse((self.work / "syntax.json").exists())
        self.assertEqual(product.read_text(), original)
        self.run_cli("--draft", "-", data=draft)
        self.assertEqual(product.read_text(), original)
        self.assertIn("保留用户收藏记录", json.loads((self.work / "logic.json").read_bytes())["design"])
        self.assertEqual(len(list(product.parent.glob("*/R*/design.md"))), 2)

    def test_wish_only_no_design_or_side_effects(self):
        text = self.run_cli("--check-wish")
        for value in ("角色", "场景与目标", "已见结果", "app.py:", "需求分析检查", "静态线索待补", "HTTP 400，核对触发输入"):
            self.assertIn(value, text)
        for value in ("## 产品定义", "建模与详细设计", "```python", "fixture-secret"):
            self.assertNotIn(value, text)
        self.assertEqual(list(self.root.iterdir()), [self.source])
        self.assertFalse(self.home.exists())
        self.assertFalse((self.work / "syntax.json").exists())

    def test_check_old_wish_reports_stale_sources_and_unmapped_entries(self):
        manual = self.root / "docs/design.md"
        manual.parent.mkdir()
        original = ("## 需求分析（/wish）\n- R001 · 读取收藏 · 来源 `app.py:90`\n"
                    "```text\n- R002 · 伪造 · 来源 `app.py:8`\n```\n")
        manual.write_text(original)
        for args in ((), ("--no-save",), ("--check-wish",)):
            result = self.run_cli(*args)
            for value in ("保留已有设计", "app.py:90", "未直接关联需求", "GET", "POST"):
                self.assertIn(value, result)
            self.assertNotIn("伪造", result)
            self.assertEqual(manual.read_text(), original)
        self.assertFalse(self.home.exists())

    def test_numbering_choice_for_existing_requirements_is_read_only(self):
        manual = self.root / "docs/design.md"
        manual.parent.mkdir()
        numbered = "## 需求分析（/wish）\n- R009 · 收藏 · 来源 `app.py:1`\n"
        for text, expected in [
            ("# 需求\n支持收藏", "补入原文"),
            (numbered + "- 取消收藏\n", "第 3 行 → R010"),
            (numbered + "- REQ-9 收藏\n - 取消收藏\n", "第 4 行 → R010"),
            (numbered + "1. R010 已有编号\n- 新功能\n## 设计\n关联 R011", "第 4 行 → R012"),
            (numbered + "- R009 · 删除 · 来源 `app.py:1`", "重复需求编号"),
        ]:
            manual.write_text(text)
            result = self.run_cli("--check-wish")
            for item in (expected, "另建对照表", "暂不处理"):
                self.assertIn(item, result)
            self.assertEqual(manual.read_text(), text)
        manual.write_text(numbered + "```md\n- 示例\n```\n")
        self.assertNotIn("另建对照表", self.run_cli("--no-save"))
        self.assertFalse(self.home.exists())

    def test_check_wish_flags_duplicate_and_conflict_before_design(self):
        draft = self.reviewed_input()
        draft["design"] = """## 需求分析（/wish）
- R001 · 用户可以重复收藏 · 来源 `app.py:3`
- R002 · 用户禁止重复收藏 · 来源 `app.py:8`
- R003 · 用户可以重复收藏 · 来源 `app.py:8`
- R003 · 另一个动作 · 来源 `app.py:3`
"""
        text = self.run_cli("--check-wish", "--draft", "-", data=draft)
        for value in ("R001 与 R002 表述可能冲突", "R001 与 R003 可能重复", "重复需求编号"):
            self.assertIn(value, text)
        self.assertFalse(self.home.exists())

    def test_named_manual_wish_checks_all_sources_and_ignores_examples(self):
        manual = self.root / "docs/design/orders.md"
        manual.parent.mkdir(parents=True)
        (manual.parent / "example.md").write_text("```md\n## 需求分析（/wish）\n```")
        original = ("## 需求分析（/wish）\n- R001 · 收藏失败时应有提示 · 来源 `app.py:3`"
                    " · 来源 `app.py:4` · 来源 `app.py:8` · 来源 `app.py:99`")
        manual.write_text(original)
        result = self.run_cli("--check-wish")
        self.assertIn("orders.md", result)
        self.assertIn("R001 附加来源失效 app.py:99", result)
        self.assertNotIn("未直接关联需求", result)
        self.assertNotIn("附加来源失效 app.py:4", result)
        self.assertEqual(original, manual.read_text())

    def test_empty_wish_blocks_before_review(self):
        draft = self.reviewed_input()
        for body in ("", "TODO · ", "角色 用户 · 场景与目标 收藏 · 可观察结果 待补 · "):
            bad = draft["design"].replace("调用方提交单词，希望确认是否被接受。空词应收到拒绝。", body)
            result = self.run_cli("--draft", "-", data=dict(draft, design=bad), error=True)
            self.assertIn("R001 缺少", result)
        self.assertFalse((self.work / "syntax.json").exists())
        self.assertFalse((self.root / "docs").exists())

    def reviewed_input(self):
        pin = json.loads(self.run_cli("context", "--stage", "design", "--no-save", tool=MAP))["project_context"]
        return dict(project_context=pin, evidence=[dict(source="app.py:4", text="if not word:")], design="""# 收藏设计稿
## 需求分析（/wish）
- R001 · 调用方提交单词，希望确认是否被接受。空词应收到拒绝。来源 `app.py:3`
- R002 · 调用方读取收藏，现有实现始终返回空列表。来源 `app.py:8`
是否持久化待确认。只分析处理逻辑，模块启动时主动抛错，接口无法运行。
## 建模与详细设计（/design）
调用方 → 收藏处理函数 → 响应。提交和读取没有共享状态。
### D001 R001 提交单词
```pseudocode
def add(word):
    if not word:
        return 400
    return 201
test check_R001:
    when:
        result = add("")
    then:
        assert result == 400
```
```python
def add(word: str): ...
```
```python
def test_check_R001():
    assert add("")[1] == 400
```
### D002 R002 读取收藏
```pseudocode
def listing():
    return {"words": []}, 200
test check_R002:
    when:
        result = listing()
    then:
        assert result[0]["words"] == []
```
```python
def listing(): ...
```
```python
def test_check_R002():
    assert listing()[0]["words"] == []
```
""")

    def shared_input(self):
        draft = self.reviewed_input()
        model = """## 业务建模（/business-model）
### B001 收藏与读回
**关联需求** R001、R002
**参与者** 词典使用者
**触发** 提交或查询词条
**业务对象** 生词记录
**流程** 接收提交，随后请求读回
**规则与例外** 空词被拒绝，是否持久化待确认
**结果** 当前读取返回空列表
**来源** `app.py:3`、`app.py:8`
### B002 处理空词
**关联需求** R001
**参与者** 调用方
**触发** 提交空词
**业务对象** 空词
**流程** 检查输入
**规则与例外** 拒绝空词
**结果** HTTP 400
**来源** `app.py:3`
"""
        draft["design"] = draft["design"].replace("## 需求分析", model + "## 需求分析")
        return draft

    def test_business_preview_only_and_separate_wish_check(self):
        text = self.run_cli("--check-business")
        for term in ("### B001 ", "**参与者**", "**触发**", "**规则与例外**", "**结果**",
                     "HTTP 400", "`app.py:3`", "`app.py:8`", "未运行"):
            self.assertIn(term, text)
        for term in ("## 产品定义", "## 需求分析", "## 建模与详细设计", "fixture-secret"):
            self.assertNotIn(term, text)
        draft = self.shared_input()
        result = self.run_cli("--check-wish", "--draft", "-", data=draft)
        self.assertIn("需求分析检查", result)
        self.assertNotIn("### B001", result)
        self.assertNotIn("### D001", result)
        self.run_cli("--check-business", "--draft", "-", data=draft, error=True)
        self.source.unlink()
        self.assertIn("未创建业务模型", self.run_cli("--check-business"))
        self.assertFalse(list(self.root.iterdir()))
        self.assertFalse(self.home.exists())
        self.assertFalse((self.work / "syntax.json").exists())

    def test_shared_business_flows_are_saved_once_and_searchable_across_modules(self):
        draft = self.shared_input()
        self.run_cli("--draft", "-", "--module", "读回=R002", data=draft)
        index = self.root / "docs/requirements/INDEX.md"
        shared, = index.parent.glob("*/B001/business.md")
        task = shared.parents[1]
        links = ["B001", "B002"]
        checkpoint = json.loads(self.run_cli("show", task.name, tool=SCRIPTS / "design_intake.py"))
        self.assertEqual([item["business_flows"] for item in checkpoint["items"]], [links, ["B001"]])
        self.assertEqual(len(list(task.rglob("business.md"))), 2)
        self.assertNotIn("### B002", shared.read_text())
        self.assertNotIn("## 需求分析", shared.read_text())
        self.assertIn("**关联需求** R001、R002", shared.read_text())
        self.assertNotIn("生词记录", (task / "B002/business.md").read_text())
        self.assertIn("**业务流程** B001、B002", (task / "R001/wish.md").read_text())
        self.assertIn("**业务流程** B001", (task / "读回/R002/wish.md").read_text())
        self.assertEqual([p for p in task.rglob("*.md") if "生词记录" in p.read_text()], [shared])

        def search(term, *opts):
            return json.loads(self.run_cli("search", term, "--task", task.name, *opts, tool=DRAFTS))["matches"]

        before = index.read_bytes()
        self.run_cli("reindex", tool=DRAFTS)
        self.assertEqual(index.read_bytes(), before)
        self.assertEqual([m["id"] for m in search("R001")], ["R001", "R001"])
        self.assertEqual([m["id"] for m in search("R001", "--stage", "business")], links)
        self.assertEqual({m["id"] for m in search("B001", "--stage", "wish")}, {"R001", "R002"})
        hit, = search("生词记录")
        self.assertIn("生词记录", shared.read_text().splitlines()[hit["line"] - 1])
        self.assertEqual(search("R0010", "--stage", "business"), [])
        shared.write_text(shared.read_text() + "\n人工补充\n")
        self.assertIn("保留", self.run_cli())
        self.assertTrue(shared.read_text().endswith("人工补充\n"))

    def test_reuse_on_later_wish_without_rewriting_the_reviewed_business_model(self):
        draft = self.shared_input()
        draft["design"] = draft["design"].replace("（/business-model）", "").replace("R001、R002", "R001、 R002")
        self.run_cli("--draft", "-", data=draft)
        index = self.root / "docs/requirements/INDEX.md"
        flow, = index.parent.glob("*/B001/business.md")
        folder = flow.parents[1]
        task = folder.name
        original = flow.read_bytes()
        self.assertEqual([p for p in folder.rglob("*.md") if "生词记录" in p.read_text()], [flow])

        def search(term, stage):
            hit = self.run_cli("search", term, "--stage", stage, "--task", task, "--limit", "10", tool=DRAFTS)
            return {row["id"] for row in json.loads(hit)["matches"]}

        def add(revision, link):
            item = dict(text="复核收藏记录", source="用户补充", status="confirmed", business_flows=[link])
            self.run_cli("update", task, revision, tool=SCRIPTS / "design_intake.py", data=[item])

        self.assertEqual(search("R002", "business"), {"B001"})
        add("1", "B001")
        self.run_cli("save-wish", task, "2", tool=DRAFTS)
        self.assertEqual(search("R003", "business"), {"B001"})
        self.assertEqual(search("B001", "wish"), {"R001", "R002", "R003"})
        self.assertEqual(flow.read_bytes(), original)
        # Quoted text resembling index terms must never create a real link, even after reindex.
        extra = dict(text="归还 · 25 **业务流程** B001", source="**业务流程** B999", status="confirmed")
        self.run_cli("update", task, "2", tool=SCRIPTS / "design_intake.py",
                     data=[dict(extra, new_id="REQ-37", business_flows=["B001"])])
        self.run_cli("save-wish", task, "3", tool=DRAFTS)
        self.run_cli("reindex", tool=DRAFTS)
        self.assertEqual(search("REQ-37", "business"), {"B001"})
        self.assertIn("REQ-37", search("B001", "wish"))
        self.run_cli("update", task, "3", tool=SCRIPTS / "design_intake.py",
                     data=[dict(extra, id="REQ-37", business_flows=[])])
        self.run_cli("save-wish", task, "4", tool=DRAFTS)
        self.run_cli("reindex", tool=DRAFTS)
        self.assertEqual(search("REQ-37", "business"), set())
        self.assertNotIn("REQ-37", search("B001", "wish"))
        before = index.read_bytes()
        add("4", "B888")
        self.assertIn("B888", self.run_cli("save-wish", task, "5", tool=DRAFTS, error=True))
        self.assertEqual(index.read_bytes(), before)
        self.assertFalse((folder / "R004").exists())

    def test_wrong_business_links_or_incomplete_models_cannot_be_sent_for_review(self):
        draft = self.shared_input()
        for original, invalid in [
            ("## 业务建模（/business-model）", "## 业务建模（未知拼写）"),
            ("## 业务建模（/business-model）", ""),
            ("# 收藏设计稿", "# 收藏设计稿\n**业务流程** B002"),
            ("- R002 ·", "  **业务流程** B002\n- R002 ·"),
            ("B002 处理空词", "B001 重复"),
            ("R001、R002", "R001、R009"),
            ("R001、R002", "R001"),
            ("R001、R002", "R001、R001"),
            ("、`app.py:8`", ""),
            ("、`app.py:8`", "、`app.py:8`、`app.py:999`"),
            ("**结果** HTTP 400", "```text\n**结果** HTTP 400\n```"),
            ("**业务对象** 空词", "**业务对象** "),
            ("**业务对象** 空词", "**业务对象** 空词\n**业务对象** 表"),
        ]:
            with self.subTest(invalid=invalid):
                changed = draft["design"].replace(original, invalid)
                self.assertNotEqual(changed, draft["design"])
                self.run_cli("--draft", "-", data=dict(draft, design=changed), error=True)
        self.assertFalse(self.home.exists())
        self.assertFalse((self.work / "syntax.json").exists())
        self.assertFalse((self.root / "docs").exists())

    def test_reviewed_requirements_are_paired_and_intake_is_reusable(self):
        draft = self.reviewed_input()
        plan = "  **初步设计**\n  **总体流程** 提交 → 校验空值 → 接受或拒绝\n  **模块分工** 收藏入口负责校验"
        draft["design"] = draft["design"].replace("\n- R002", f"\n{plan}\n- R002")
        self.run_cli("--draft", "-", data=draft)
        base, = (self.root / "docs/requirements").glob("*/R001")
        task = str(UUID(base.parent.name))
        path = base / "design.md"
        checkpoint = json.loads(self.run_cli("show", task, tool=SCRIPTS / "design_intake.py"))
        self.assertEqual(checkpoint["revision"], 1)
        first, second = checkpoint["items"]
        self.assertEqual(first["preliminary"]["modules"], "收藏入口负责校验")
        self.assertNotIn("preliminary", second)
        hit, = json.loads(self.run_cli("search", "校验空值", "--stage", "wish", tool=DRAFTS))["matches"]
        self.assertEqual(hit["id"], "R001")
        logic = json.loads((self.work / "logic.json").read_bytes())
        self.assertEqual(logic["requirements"], checkpoint["items"])
        self.assertIn("add", logic["evidence"][0]["text"])
        self.assertIn({"source": "app.py:4", "text": "if not word:"}, logic["evidence"])
        self.assertNotIn("希望确认", str(logic["evidence"]))
        self.assertEqual(logic["coverage"]["R002"], {"section": "D002", "tests": ["check_R002"]})
        self.assertLess(logic["design"].index("需求分析检查"), logic["design"].index("建模与详细设计"))
        reviewed = json.loads((self.work / "syntax.json").read_bytes())["content"]
        self.assertEqual(logic["design"], reviewed)
        for key, other in (("R001", "R002"), ("R002", "R001")):
            folder = base.parent / key
            analysis = (folder / "wish.md").read_text()
            detail = (folder / "design.md").read_text()
            self.assertIn(f"- {key} · ", analysis)
            self.assertEqual(plan in analysis, key == "R001")
            self.assertNotIn(f"- {other} · ", analysis)
            self.assertNotIn("建模与详细设计", analysis)
            self.assertIn(f"test check_{key}:", detail)
            self.assertNotIn(f"test check_{other}:", detail)
            self.assertNotIn("需求分析检查", detail)
            self.assertIn(detail.split(f"### D{key[1:]} ")[1], reviewed)
        self.assertNotIn("未识别到 /wish", self.run_cli("--check-wish"))
        self.run_cli("update", task, "1", tool=SCRIPTS / "design_intake.py",
                     data=[dict(first, focus=dict(target="收藏", entry="提交"))])
        self.run_cli("save-wish", task, "2", tool=DRAFTS)
        revised = (base / "wish.md").read_text()
        self.assertIn("调用方提交单词", revised)
        found, = json.loads(self.run_cli("search", "调用方提交单词", "--stage", "wish", tool=DRAFTS))["matches"]
        self.assertIn("调用方提交单词", revised.splitlines()[found["line"] - 1])
        self.assertIn("收藏入口负责校验", revised)
        self.assertIn("**业务流程** " + "、".join(first["business_flows"]), revised)
        self.assertNotIn("调用方读取收藏", revised)
        self.assertFalse((self.root / ".github").exists())
        path.write_text(path.read_text() + "\n人工修订\n")
        self.assertIn("保留", self.run_cli())
        self.assertTrue(path.read_text().endswith("人工修订\n"))
        self.assertEqual(set(path.parent.iterdir()), {path, base / "wish.md"})

    def test_no_evidence_or_existing_manual_design_does_not_start_review(self):
        self.source.unlink()
        self.assertIn("缺少", self.run_cli())
        self.assertFalse((self.root / "docs").exists())
        self.source.write_text("def main(): pass")
        manual = self.root / "docs/design.md"
        manual.parent.mkdir()
        manual.write_text("已有人工设计")
        self.assertIn("保留", self.run_cli())
        self.assertEqual(manual.read_text(), "已有人工设计")
        self.assertFalse((self.work / "syntax.json").exists())

    def test_init_analysis_survives_sibling_revision(self):
        draft = self.reviewed_input()
        draft["design"] = draft["design"].replace("\n- R", "\n  - R")
        self.run_cli("--draft", "-", "--module", "提交=R001", "--module", "A组=R002", data=draft)
        base, = (self.root / "docs/requirements").glob("*/提交/R001")
        task = base.parents[1].name
        self.assertNotIn("需求编号应为", self.run_cli("--check-wish"))
        wish = base / "wish.md"
        original = wish.read_bytes()
        self.run_cli("save-wish", task, "1", tool=DRAFTS)
        self.run_cli("update", task, "1", tool=SCRIPTS / "design_intake.py",
                     data=[dict(id="R002", text="只读本机收藏", source="只读本机", status="confirmed")])
        self.run_cli("save-wish", task, "2", tool=DRAFTS)
        self.assertIn("普通需求稿", self.run_cli("--check-wish"))
        self.assertEqual(wish.read_bytes(), original)
        self.assertIn("调用方提交单词", wish.read_text())

    def test_legacy_process_prose_is_not_a_link(self):
        path = "docs/design.md"
        prose = "**业务流程** 顾客选货、付款后发货"
        text = self.reviewed_input()["design"].replace("\n- R001", f"\n{prose}\n- R001")
        self.save(path, text)
        self.run_cli("split", path, tool=DRAFTS)
        folder, = (self.root / "docs/requirements").glob("*/R001")
        self.assertIn(prose, (folder / "wish.md").read_text())
        self.assertFalse(list(folder.parent.rglob("business.md")))

    def test_only_explicit_legacy_split_keeps_original_and_multiline_boundaries(self):
        name = "docs/design.md"
        draft = self.reviewed_input()["design"].replace("- R002", "  第一条专有条件\n- R002")
        manual = self.save(name, draft)
        original = manual.read_bytes()
        self.run_cli()
        self.run_cli("split", name, "--no-save", tool=DRAFTS)
        self.assertFalse((self.root / "docs/requirements").exists())
        result = json.loads(self.run_cli("split", name, tool=DRAFTS))
        base = self.root / "docs/requirements" / result["task"]
        self.assertIn("第一条专有条件", (base / "R001/wish.md").read_text())
        self.assertNotIn("第一条专有条件", (base / "R002/wish.md").read_text())
        self.assertNotIn("check_R002", (base / "R001/design.md").read_text())
        self.assertEqual(json.loads(self.run_cli("split", name, tool=DRAFTS))["updated"], 0)
        self.assertEqual(manual.read_bytes(), original)
        self.assertFalse(self.home.exists() and list(self.home.rglob("*.json")))
        for malformed in (draft.replace("### D002 R002", "### D002 R003"),
                          draft.replace("- R002", "- INVITE · 邀请分享\n- R002"),
                          draft + "\n### D003 邀请分享\n"):
            manual.write_text(malformed)
            self.run_cli("split", name, tool=DRAFTS, error=True)

    def test_existing_design_choice_and_reviewed_rewrite(self):
        old = "docs/design/favorites.md"
        original = "# 收藏需要持久化"
        manual = self.save(old, original)
        args = ("--rewrite-from", old)
        target = manual.with_name("favorites-rewrite.md")
        self.assertIn("按新版架构重写", self.run_cli())
        self.assertNotIn("按新版架构重写", self.run_cli("--check-wish"))
        self.assertIn("重写预览骨架", self.run_cli(*args, "--no-save"))
        draft = self.reviewed_input()
        draft["project_context"] = json.loads(self.run_cli(
            "context", "--stage", "design", "--no-save", "--file", old, tool=MAP))["project_context"]
        self.assertIn("引用旧稿", self.run_cli(*args, "--draft", "-", data=draft, error=True))
        draft["evidence"].append(dict(source=old + ":1", text=original))
        draft["design"] = draft["design"].replace("是否持久化待确认。", f"旧稿 `{old}:1` 要求持久化，当前未实现。")
        self.assertIn("当前未实现", self.run_cli(*args, "--draft", "-", "--no-save", data=draft))
        self.assertFalse(target.exists())
        self.assertFalse((self.work / "logic.json").exists())
        self.run_cli(*args, "--draft", "-", data=draft)
        saved = target.read_text()
        self.assertIn(f"按新版架构重写自 `{old}`", saved)
        self.assertIn("当前未实现", saved)
        self.assertTrue((self.work / "logic.json").exists())
        self.assertIn("未覆盖", self.run_cli(*args))
        self.assertEqual(target.read_text(), saved)
        self.assertEqual(manual.read_text(), original)

    def test_nested_design_requires_old_ids_in_mapping(self):
        old = "docs/design/store/orders.md"
        row = "- R008 · 收藏应持久化"
        self.save(old, "## 需求分析（/wish）\n" + row)
        self.save("docs/design/index.md", "# 目录")
        result = self.run_cli()
        self.assertIn(old, result)
        self.assertNotIn("index.md", result)
        draft = self.reviewed_input()
        draft["project_context"] = json.loads(self.run_cli(
            "context", "--stage", "design", "--no-save", "--file", old, tool=MAP))["project_context"]
        draft["evidence"].append(dict(source=old + ":2", text=row))
        draft["design"] = draft["design"].replace("是否持久化待确认。", f"旧稿 `{old}:2` 要求持久化。")
        args = ("--rewrite-from", old, "--draft", "-", "--no-save")
        self.assertIn("R008", self.run_cli(*args, data=draft, error=True))
        draft["design"] = draft["design"].replace("旧稿", "R008 → R002 旧稿")
        self.assertIn("R008 → R002", self.run_cli(*args, data=draft))

    def test_rewrite_rejects_unsafe_or_stale_source(self):
        old = "docs/design.md"
        manual = self.save(old, "# 收藏")
        manual.with_name("link.md").symlink_to(manual)
        for source in ("../design.md", "docs/link.md", "docs/absent.md"):
            self.run_cli("--rewrite-from", source, error=True)
        args = ("--rewrite-from", old)
        self.run_cli(*args, "--check-wish", error=True)
        self.run_cli(*args, "--output", old, error=True)
        draft = self.reviewed_input()
        draft["project_context"] = json.loads(self.run_cli(
            "context", "--stage", "design", "--no-save", "--file", old, tool=MAP))["project_context"]
        manual.write_text("# 已修改")
        self.assertIn("修订已变", self.run_cli(*args, "--draft", "-", data=draft, error=True))
        self.assertFalse((self.root / "docs/design").exists())

    def test_stop_on_review_failure_reused_thread_and_changed_source(self):
        draft = self.reviewed_input()
        for mode in ("syntax", "logic", "missing-checks", "shared", "mutate"):
            with self.subTest(mode=mode):
                self.mode.write_text(mode)
                self.run_cli("--draft", "-", data=draft, error=True)
                self.assertFalse((self.root / "docs").exists())
                self.assertFalse(self.home.exists())

    def test_scaffold_and_unsupported_evidence_cannot_be_published(self):
        self.assertIn("--draft", self.run_cli(error=True))
        draft = self.reviewed_input()
        self.run_cli("--draft", "-", data=dict(draft, design=self.run_cli("--no-save")), error=True)
        self.run_cli("--draft", "-", data=dict(draft, evidence=[dict(source="app.py:4", text="if word:")]), error=True)
        for before, after in (("app.py:3", "app.py:1"), ("app.py:8", "app.py:9"),
                              ("def listing(): ...", "# 待补"),
                              ("def listing(): ...", "..."), ("def test_check_R002", "def other"),
                              ("调用方 → 收藏处理函数 → 响应。提交和读取没有共享状态。", ""),
                              ("```python", "```text")):
            with self.subTest(before=before):
                self.run_cli("--draft", "-", data=dict(draft, design=draft["design"].replace(before, after)), error=True)
        self.source.rename(self.root / "acceptance.py")
        self.assertIn("缺少", self.run_cli())
        self.assertFalse((self.work / "syntax.json").exists())
        self.assertFalse((self.root / "docs").exists())

    def test_native_entry_and_non_python_test_files(self):
        self.source.unlink()
        for name, declaration, accepted in (
            ("main.c", "int twice(int x) { return x + x; }", True),
            ("main.cpp", "int twice(int x) { return x + x; }", True),
            ("math_test.go", "func TestTwice(t *testing.T) {}", False),
            ("x.spec.js", "function testTwice() {}", False),
            ("x.test.ts", "function testTwice() {}", False),
        ):
            with self.subTest(name=name):
                path = self.root / name
                path.write_text(declaration)
                pin = json.loads(self.run_cli("context", "--stage", "design", "--no-save", tool=MAP))["project_context"]
                text = TWICE.replace("main.go:2", name + ":1").replace("```go", "```c")
                text = text.replace('func twice(x int) int { panic("待实现") }', "int twice(int x);")
                text = text.replace("func TestDoubled(t *testing.T) { if twice(3) != 6 { t.Fail() } } // doubled",
                                    "void doubled(void) { assert(twice(3) == 6); }")
                draft = dict(project_context=pin, design=text)
                self.run_cli("--no-save", "--draft", "-", data=draft, error=not accepted)
                path.unlink()
        self.assertFalse((self.root / "docs").exists())

    def test_checkpoint_must_be_writable_before_publication(self):
        self.home.write_text("occupied")
        self.run_cli("--draft", "-", data=self.reviewed_input(), error=True)
        self.assertFalse((self.root / "docs").exists())

    def test_keeps_existing_design_revision_without_init_marker(self):
        path = self.root / "docs/design/55c97233-4985-4611-ad70-c6ea32d2d7ec-r4.md"
        path.parent.mkdir(parents=True)
        path.write_text("人工修订")
        self.assertIn(path.name, self.run_cli())
        self.assertEqual(path.read_text(), "人工修订")
        self.assertEqual(list(path.parent.iterdir()), [path])
        extra = "docs/design/收藏.md"
        self.assertIn("需求分析", self.run_cli("--output", extra, "--no-save"))
        self.run_cli("--output", extra, "--draft", "-", data=self.reviewed_input())
        self.assertIn(extra, self.run_cli("--output", extra))
        self.assertEqual(path.read_text(), "人工修订")
        self.assertEqual(set(path.parent.iterdir()), {path, self.root / extra})

    def test_reject_outside_or_linked_destination(self):
        self.run_cli("--output", "docs/other.md", error=True)
        self.run_cli("--output", "docs/design/plan.pdf", error=True)
        self.assertFalse((self.root / "docs/design/plan.pdf").exists())
        self.run_cli("--output", "docs/design/../../file.md", error=True)
        (self.root / "docs").symlink_to(self.work, target_is_directory=True)
        self.run_cli(error=True)
        self.assertFalse((self.work / "design").exists())
        self.assertFalse((self.work / "syntax.json").exists())

    def test_codex_can_supply_real_behavior_for_an_unindexed_language(self):
        self.source.unlink()
        source = self.root / "main.go"
        source.write_text('package main\nfunc twice(x int) int { return x + x }\n')
        pin = json.loads(self.run_cli("context", "--stage", "design", "--no-save", tool=MAP))["project_context"]
        text = TWICE
        draft = dict(project_context=pin, design=text)
        self.assertIn("twice(3)", self.run_cli("--no-save", "--draft", "-", data=draft))
        for before, after in (("main.go:2", "main.go:20"), ("D001", "D002"), ("doubled:", "doubled"),
                               ("R001 ·", "R003 ·"), ("assert result == 6", "assert True")):
            self.run_cli("--draft", "-", data=dict(draft, design=text.replace(before, after)), error=True)
        source.write_text("package main")
        self.run_cli("--draft", "-", data=draft, error=True)
        self.assertFalse((self.root / "docs").exists())
        self.assertFalse((self.work / "syntax.json").exists())
