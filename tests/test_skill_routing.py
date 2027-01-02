"""Check the installed skill layout and the command table used by the Framework."""
import json
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
import zipfile

import yaml


ROOT = Path(__file__).resolve().parents[1]
PLUGIN = ROOT / "plugins/software-development-framework"
SKILLS = PLUGIN / "skills"
ROUTER = PLUGIN.name
COMMANDS = {
    "init": ["/init", "/init check product", "/init check business", "/init check wish"],
    "product": ["/product"],
    "business-model": ["/business-model"],
    "test": ["/test", "/test run", "/test save", "/test list", "/test show"],
    "deploy": ["/deploy"],
    "wish": ["/wish"],
    "design": ["/design", "/design review"],
    "page-flow": ["/page-flow"],
    "approve": ["/approve"],
    "quick-dev": ["/quick-dev"],
    "dev": ["/agile", "/dev", "/dev quick", "/dev standard", "/dev rigorous"],
    "preview": ["/preview"],
    "test-data": ["/test-cases", "/dataset", "/test-data"],
    "graduation-docs": ["/graduation-docs"],
    "verify": ["/verify"],
    "eval": ["/eval"],
    "analyze": ["/analyze", "/review"],
    "project-map": ["/project-map", "/project-map html", "/project-map 2d", "/project-map text"],
    "theme-design": ["/theme", "/theme show", "/theme set", "/theme preview", "/theme reset", "$theme-design"],
    "agent-rules": ["$agent-rules"],
    "train": ["/train", "/train wish", "/train design", "/train dev", "/train cases",
              "/train case", "/train create", "/train upload"],
    "experience": ["/experience"],
    "status": ["/status", "/status kanban"],
    "resume": ["/resume"],
    "version": ["/version", "/version goal", "/version plan"],
    "merge": ["/merge", "/merge check", "/merge status", "/merge review", "/merge policy"],
    "release": ["/release"],
    "feedback": ["$feedback"],
}


class SkillRoutingTests(unittest.TestCase):
    def test_marketplace_skill_discovery_and_cards(self):
        marketplace = json.loads((ROOT / ".agents/plugins/marketplace.json").read_text(encoding="utf-8"))
        item = next(p for p in marketplace["plugins"] if p["name"] == ROUTER)
        self.assertEqual((ROOT / item["source"]["path"]).resolve(), PLUGIN)
        manifest = json.loads((PLUGIN / "plugin.json").read_text(encoding="utf-8"))
        self.assertEqual(manifest["name"], ROUTER)
        found = {p.parent.name for p in SKILLS.glob("*/SKILL.md")}
        self.assertEqual(found, {ROUTER, *COMMANDS})
        titles = set()
        for name in sorted(found):
            with self.subTest(skill=name):
                folder = SKILLS / name
                start, header, body = (folder / "SKILL.md").read_text(encoding="utf-8").split("---\n", 2)
                self.assertEqual(start, "")
                meta = yaml.safe_load(header)
                self.assertEqual(meta["name"], name)
                self.assertTrue(meta["description"].strip())
                self.assertIn("no-save", body)
                card = yaml.safe_load((folder / "agents/openai.yaml").read_text(encoding="utf-8"))["interface"]
                self.assertTrue(card["display_name"].strip())
                self.assertNotIn(card["display_name"], titles)
                titles.add(card["display_name"])
                self.assertTrue(card["short_description"].strip())
                self.assertEqual(re.findall(r"\$([a-z-]+)", card["default_prompt"]), [name])

    def test_each_command_and_subcommand_has_one_owner(self):
        router = (SKILLS / ROUTER / "SKILL.md").read_text(encoding="utf-8")
        rows = re.findall(r"^\| ([^|]+) \| \[.+?\]\(\.\./([a-z-]+)/SKILL\.md\) \|$", router, re.M)
        self.assertCountEqual([name for _, name in rows], COMMANDS.keys())
        actual = [(cmd, name) for text, name in rows for cmd in re.findall(r"`([^`]+)`", text)]
        self.assertCountEqual(actual, [(cmd, name) for name, cmds in COMMANDS.items() for cmd in cmds])
        self.assertIn("报告SoftwareDevelopmentFramework插件问题", dict((n, t) for t, n in rows)["feedback"])

    def test_natural_language_entry_and_followups(self):
        entry = SKILLS / ROUTER
        router = (entry / "SKILL.md").read_text(encoding="utf-8")
        card = yaml.safe_load((entry / "agents/openai.yaml").read_text(encoding="utf-8"))["interface"]
        self.assertIn("自然语言自动路由", router.split("---\n")[1])
        self.assertNotIn("该用什么命令", card["default_prompt"])
        # Every destination needs a readable intent before its first command.
        intents = re.findall(r"^\| ([^|`]+) · `[^|]+\| \[[^]]+\]\(\.\./([a-z-]+)/SKILL.md\)", router, re.M)
        self.assertCountEqual([name for _, name in intents], COMMANDS)
        self.assertEqual(len(set(text for text, _ in intents)), len(COMMANDS))
        phases = (("product", "产品定义"), ("business-model", "业务建模"), ("wish", "需求分析"),
                  ("design", "分析与设计"),
                  ("dev", "编码"), ("test", "测试"), ("deploy", "部署"))
        self.assertEqual([name for _, name in intents[:len(phases)]], [name for name, _ in phases])
        routes = {name: intent for intent, name in intents}
        for name, stage in phases:
            self.assertIn(stage, routes[name])
        self.assertIn("这个程序是什么", router)
        for name in ("business-model", "init", "wish", "design", "dev", "quick-dev", "test", "deploy"):
            self.assertIn("../product/SKILL.md", (SKILLS / name / "SKILL.md").read_text())
        self.assertIn("自定义用例", routes["test"])
        self.assertIn("生成测试用例", routes["test-data"])
        self.assertIn("初步设计", routes["wish"])
        self.assertIn("建模、详细设计", routes["design"])
        for clause in ("只接续唯一已授权的未完成步骤", "那就修好", "先别动",
                       "不授权修改、推送、合并或发布", "只查合并条件"):
            self.assertIn(clause, router)

    def test_conversational_design_preserves_stage_and_handoff(self):
        def skill(name):
            return (SKILLS / name / "SKILL.md").read_text(encoding="utf-8")

        route = "../design/SKILL.md#边聊边设计"
        for name in (ROUTER, "wish", "dev"):
            with self.subTest(name=name):
                self.assertIn(route, skill(name))
        self.assertIn("单独 @Software Development Framework", skill(ROUTER))
        self.assertIn("默认改草案", skill(ROUTER))
        dialogue = skill("design").split("## 边聊边设计")[1].split("## 起草")[0]
        for rule in ("不建档、不写文件、不改代码", "沿用需求 ID", "未选中的方案不并入草案",
                     "不视为批准或实施授权", "双审和回读", "最新需求和未决项", "仍只读"):
            self.assertIn(rule, dialogue)

    def test_reviews_route_to_privacy_and_security_without_automatic_publication(self):
        for name in (ROUTER, "analyze", "wish", "design", "dev", "verify", "merge"):
            body = (SKILLS / name / "SKILL.md").read_text()
            self.assertIn("references/privacy-security.md", body, name)
        review = (SKILLS / "analyze/SKILL.md").read_text().split("## 只读代码审查")[1].split("## ")[0]
        self.assertIn("不修改、不上报", review)

    def test_relative_skill_links_are_packaged(self):
        for path in SKILLS.glob("*/SKILL.md"):
            for link in re.findall(r"\]\(([^)]+)\)", path.read_text(encoding="utf-8")):
                if link.startswith("https://"):
                    continue
                with self.subTest(source=path.parent.name, link=link):
                    dest, _, anchor = link.partition("#")
                    target = (path.parent / dest).resolve() if dest else path
                    self.assertFalse(Path(dest).is_absolute())
                    self.assertTrue(target.is_relative_to(PLUGIN))
                    self.assertTrue(target.exists())
                    if anchor:
                        titles = re.findall(r"^#+ (.+)$", target.read_text(encoding="utf-8"), re.M)
                        self.assertIn(anchor, [title.lower().replace(" ", "-") for title in titles])

    def test_direct_skills_keep_critical_limits_without_router(self):
        # These short clauses are policy, including their negation. Review changes
        # to them explicitly. This checks the shipped instructions, not model output.
        limits = {
            "product": ("用途", "使用者", "边界", "不建档、不运行项目", "不产生需求编号"),
            "business-model": ("多条需求可引用同一流程", "不建档、不写文件、不执行项目"),
            "test": ("默认临时运行", "同名先让用户选编号", "不自动发布或部署"),
            "deploy": ("不默认生产", "不重复触发", "不授权创建版本、合并代码或调整审批规则"),
            "train": ("不要为练习创建需求清单、启动开发、保存设计、改源码或签发验收结论。",
                      "先预览并获得明确确认，再向本插件仓库提 PR"),
            "wish": ("先做需求分析，再做初步设计，不改生产代码", "只要需求分析就止于分析", "推断和预选项不计入确认需求或验收条件"),
            "design": ("先建模，再做详细设计", "只要模型时止于建模",
                       "仅评审时直接进入下方评审步骤，不执行起草、建档或写入",
                       "均通过且 `verify_design_receipts.py` 核验成功才写入"),
            "dev": ("咨询、许愿、设计或训练示例不授权实现", "开发、独立需求审查、最终验收各用不同会话"),
            "quick-dev": ("不建档、不写入、不启动开发", "未通过审查、落盘失败或回读不符时不得开发",
                          "只有带 `design_file` 和 `design_revision` 的结果为 `ready` 才可编辑"),
            "verify": ("不改源码、断言或真实数据，不自动修复", "不读写项目经验"),
            "merge": ("开发代理不能签发许可", "不发评论、不启动复审、不合并"),
        }
        for name, clauses in limits.items():
            body = (SKILLS / name / "SKILL.md").read_text(encoding="utf-8").split("---\n", 2)[2]
            for clause in clauses:
                with self.subTest(skill=name, clause=clause):
                    self.assertIn(clause, body)

    def test_approval_registration_is_separate_from_development_and_publication(self):
        router = (SKILLS / ROUTER / "SKILL.md").read_text(encoding="utf-8")
        self.assertIn("明确批准需求或设计时按指定修订登记并回读", router)
        self.assertIn("认可方案本身不授权修改、推送、合并或发布", router)
        self.assertIn("单独恢复", router)

    def test_agile_direct_delivery_and_saved_design_remain_distinct(self):
        dev = (SKILLS / "dev/SKILL.md").read_text(encoding="utf-8")
        agile = dev.split("## 敏捷开发")[1].split("## 确定本次模式")[0]
        for clause in ("/agile <需求>", "需求清楚就直接开发", "默认不另写设计稿", "高风险改动仍走 Rigorous",
                       "/agile no-save", "均只读", "独立验收", "先保存设计再开发",
                       "在发现时立即提问", "等待答复期间继续独立的实现和测试", "无需用户再发 `/dev`",
                       "未决项不得报为完成"):
            self.assertIn(clause, agile)
        self.assertIn("写入设计文稿 → 开发", (SKILLS / "quick-dev/SKILL.md").read_text(encoding="utf-8"))

    def test_daily_edits_preserve_explicit_full_workflow(self):
        dev = (SKILLS / "dev/SKILL.md").read_text(encoding="utf-8")
        entry, rest = dev.split("## 日常小改", 1)
        self.assertIn("「用满血版开发」等同 `/dev rigorous`", entry)
        self.assertIn("即使任务很小也执行完整流程", entry)
        self.assertIn("仅提及、否定或询问满血版不切档", entry)
        daily = rest.split("## 敏捷开发", 1)[0]
        for clause in ("风险低", "简单调整", "已有正式交接", "无需建任务", "独立复核", "自动走 Rigorous",
                       "`no-save` 不进入修改循环"):
            self.assertIn(clause, daily)
        self.assertIn("开发前固定隐藏测试", rest)
        for source in (SKILLS / "dev/SKILL.md", SKILLS / "verify/SKILL.md",
                       SKILLS / ROUTER / "agents/implementation.toml", SKILLS / ROUTER / "agents/acceptance.toml"):
            with self.subTest(source=source):
                self.assertIn("未创建新版本时不跑全仓回归", source.read_text(encoding="utf-8"))

    def test_packaged_design_examples_parse(self):
        scripts = SKILLS / ROUTER / "scripts"
        examples = ("acceptance", "example", "pseudocode", "semaphore", "sql", "theme", "ui", "uml")
        for name in examples:
            path = scripts.parent / "references" / f"design-{name}.md"
            with self.subTest(path=path):
                result = subprocess.run([sys.executable, "-B", scripts / "check_design_syntax.py", path],
                                        capture_output=True, text=True)
                self.assertEqual(result.returncode, 0, result.stderr)

    def test_readme_lists_each_skill(self):
        for name in ("README.md", "README.zh.md"):
            with self.subTest(name=name):
                readme = (ROOT / name).read_text(encoding="utf-8")
                linked = set(re.findall(r"\(plugins/software-development-framework/skills/([a-z-]+)/SKILL\.md\)", readme))
                self.assertEqual(linked, {ROUTER, *COMMANDS})


class PageFlowTests(unittest.TestCase):
    scripts = SKILLS / "page-flow/scripts"

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.project = Path(tmp.name) / "app"
        self.project.mkdir()
        self.search = dict(id="search", name="查词", show=["搜索框"], actions=[
            dict(on="点词条", to="entry", back="保留查询", source="图一 / 点击进入详情"), dict(on="点星标", effect="切换收藏"),
            dict(on="点更多", ask="打开哪一页？")])
        self.saved = dict(id="saved", name="收藏夹", actions=[dict(on="点词条", to="entry", back="原分组")])
        self.pages = [self.search, self.saved, dict(id="entry", name="详情")]

    def invoke(self, *args, error=None, **kwargs):
        if not shutil.which("node"):
            self.skipTest("Node.js is required for interactive page maps")
        result = subprocess.run(["node", self.scripts / "page_flow.mjs", *args], cwd=self.project,
                                input=json.dumps({"pages": self.pages, **kwargs}), text=True, capture_output=True)
        if error:
            self.assertNotEqual(result.returncode, 0)
            self.assertIn(error, result.stderr)
            self.assertEqual(result.stdout, "")
        else:
            self.assertEqual(result.returncode, 0, result.stderr)
        return result.stdout

    def test_attachment_hierarchy_and_transitions_share_one_design(self):
        child = dict(id="g", title="列表分组", notes="检索结果")
        sheet = dict(id="s1", title="词典", rootTopic=dict(id="q", title="查词", children={"attached": [child]}),
                     relationships=[dict(id="ref", title="参考", end1Id="q", end2Id="g")])
        with zipfile.ZipFile(self.project / "map.xmind", "w") as archive:
            archive.writestr("content.json", json.dumps([sheet]))
        doc = self.project / "design.md"
        doc.write_bytes("# 原有说明\r\n".encode())
        args = ("--section", "R001", "--document", doc)
        draft = self.invoke(*args, "--map", "map.xmind")
        self.assertEqual(draft, self.invoke(*args, "--no-save", sheets=[sheet]))
        self.assertTrue(draft.startswith("# 原有说明\n"))
        self.assertIn("## 思维导图", draft)
        self.assertIn("列表分组", draft)
        self.assertIn("检索结果", draft)
        self.assertIn("参考", draft)
        self.assertEqual(draft.count("-->|"), 2)
        self.assertIn("切换收藏", draft)
        self.assertIn("打开哪一页？", draft)
        self.assertEqual(doc.read_bytes(), "# 原有说明\r\n".encode())
        doc.write_text(draft + "\n## 尾注\n", encoding="utf-8")
        self.assertEqual(self.invoke(*args), doc.read_text(encoding="utf-8"))
        changed = dict(self.search, show=["例句"], actions=[dict(self.search["actions"][0], to="saved", back="新位置")])
        edits = [dict(before=self.search, after=changed)]
        updated = self.invoke(*args, edits=edits)
        self.assertIn('P_search -->|"点词条"| P_saved', updated)
        self.assertNotIn("保留查询", updated)
        for text in ("本轮编辑", "新位置", "原分组", "列表分组", "例句", "## 尾注"):
            self.assertIn(text, updated)
        self.assertNotIn("依据 `图一 / 点击进入详情`", updated)
        self.invoke("--section", "R002", "--document", doc, edits=edits, error="编号")
        preview = json.loads(self.invoke("--json", edits=edits))["pages"]
        self.invoke(*args, pages=preview, error="旧稿")
        doc.write_text(updated, encoding="utf-8")
        self.assertEqual(self.invoke(*args, pages=preview), updated)
        self.invoke(*args, edits=edits, error="旧稿")
        doc.write_text(updated.replace("原分组", "人工修订"), encoding="utf-8")
        self.invoke(*args, error="人工修改")
        self.assertEqual(sorted(p.name for p in self.project.iterdir()), ["design.md", "map.xmind"])

    def test_atomic_changes_inline_payload_and_read_only_mode(self):
        self.invoke("--no-save", edits=[dict(before=self.pages[-1], after=None)], error="不存在")
        self.invoke("--json", edits=[dict(before=dict(self.saved, name="旧名称"), after=None)], error="基线冲突")
        self.invoke("--inline-dir", self.project, error="项目外")
        directory = self.project.parent / "visual"
        self.invoke("--no-save", "--inline-dir", directory, error="--no-save")
        self.assertFalse(directory.exists())
        self.pages[-1]["name"] = '</script><script>throw 42</script>'
        result = json.loads(self.invoke("--inline-dir", directory))
        path = Path(result["inline"]["path"])
        self.assertEqual(path.parent, directory)
        html = path.read_text(encoding="utf-8")
        self.assertNotIn("<script>throw", html)
        payload = json.loads(re.search(r'<script [^>]*type="application/json">(.+)</script>', html)[1])
        self.assertEqual(payload, json.loads(self.invoke("--json"))["pages"])
        self.assertFalse(list(self.project.iterdir()))
