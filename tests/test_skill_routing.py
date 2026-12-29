"""Check the installed skill layout and the command table used by the Framework."""
import json
from pathlib import Path
import re
import subprocess
import sys
import unittest

import yaml


ROOT = Path(__file__).resolve().parents[1]
PLUGIN = ROOT / "plugins/software-development-framework"
SKILLS = PLUGIN / "skills"
ROUTER = PLUGIN.name
COMMANDS = {
    "init": ["/init"],
    "wish": ["/wish"],
    "design": ["/design", "/design review"],
    "approve": ["/approve"],
    "quick-dev": ["/quick-dev"],
    "dev": ["/agile", "/dev", "/dev quick", "/dev standard", "/dev rigorous"],
    "preview": ["/preview"],
    "test-data": ["/test-cases", "/dataset", "/test-data"],
    "graduation-docs": ["/graduation-docs"],
    "verify": ["/verify"],
    "eval": ["/eval"],
    "analyze": ["/analyze"],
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
            "train": ("不要为练习创建需求清单、启动开发、保存设计、改源码或签发验收结论。",
                      "先预览并获得明确确认，再向本插件仓库提 PR"),
            "wish": ("只整理需求，不改生产代码", "推断和预选项不计入确认需求或验收条件"),
            "design": ("仅评审时直接进入下方评审步骤，不执行起草、建档或写入",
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
        readme = (ROOT / "README.md").read_text(encoding="utf-8")
        linked = set(re.findall(r"\(plugins/software-development-framework/skills/([a-z-]+)/SKILL\.md\)", readme))
        self.assertEqual(linked, {ROUTER, *COMMANDS})
