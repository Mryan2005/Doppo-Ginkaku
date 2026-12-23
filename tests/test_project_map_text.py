"""Round trips through the CLI, with and without existing map knowledge."""
from hashlib import sha256
import json
from pathlib import Path

if __package__:
    from .map_fixture import MapCase
else:
    from map_fixture import MapCase

FILES = ("系统架构图.md", "模块职责.md", "接口契约.md")


class TextMap(MapCase):
    def setUp(self):
        super().setUp("词典 project", "codex")
        self.out = self.work / "三份文档"
        self.save("storage.py", """class History:
    def remove(self, key: int) -> None:
        self.last_removed = key

    def _internal(self):
        pass
""")
        self.save("main.py", """from storage import History
raise RuntimeError("the scanner must not import me")

@app.delete("/history/{key}", status_code=204)
def forget(key: int):
    History().remove(key)

@app.post("/history")
def create():
    values = request.get_json()
    if 'word' not in values:
        return {'error': 'private-value'}, 400
    request.args.get("language")
    request.headers.get('X-Locale')
    return {'created': True}, 201
""")
        self.save("README.md",
            "本地词典\nDELETE /history/{key} → HTTP 200\nPOST /history HTTP 201\n"
            "POST /history 业务码 410，token=never-publish\n")
        self.design = self.save("docs/设计.md", "保留历史\nDELETE /history/{key} HTTP 405")
        self.project = json.loads(self.run_cli("scan"))
        self.stamp = self.project["architecture"]["stamp"]

    def run_cli(self, *args, notes=None, fail=False):
        flags = ("--notes", "-") if notes is not None else ()
        result = self.invoke(*flags, *args, cwd=self.work, input=json.dumps(notes))
        self.assertNotIn("Traceback", result.stderr)
        if fail:
            self.assertNotEqual(result.returncode, 0)
            self.assertFalse(result.stdout)
            return result.stderr
        self.assertEqual(result.returncode, 0, result.stderr)
        return result.stdout

    def test_three_standalone_files_and_source_evidence(self):
        args = "text", "--output", self.out
        expected = [self.out / name for name in FILES]
        self.assertEqual(self.run_cli(*args).splitlines(), list(map(str, expected)))
        self.assertEqual(set(self.out.iterdir()), set(expected))
        text = [f.read_text() for f in expected]
        for f, doc in zip(expected, text):
            self.assertTrue(doc.startswith("# " + f.stem + "\n"))
            self.assertIn(self.stamp, doc)
            for hidden in ("<html", "mermaid", "![", str(self.root), "never-publish", "private-value"):
                self.assertNotIn(hidden, doc)
        arch, modules, contracts = text
        self.assertIn("→", arch)
        self.assertIn("DELETE /history/{key}", arch)
        self.assertIn("History", modules)
        self.assertIn("storage.py", modules)
        for fact in ("forget", "key", "204", "无响应体", "History.remove", "main.py:5",
                     "word", "language", "X-Locale", "created", "400", "201"):
            self.assertIn(fact, contracts)
        self.assertNotIn("_internal", contracts)
        self.assertIn("差异待核对", contracts)
        self.assertIn("README.md:2", contracts)
        self.assertIn("HTTP 200", contracts)
        self.assertIn("HTTP 204", contracts)
        self.assertNotIn("README.md:4", contracts)
        self.assertNotIn("405", contracts.replace(self.stamp, ""))

    def test_mermaid_views_preserve_labels_loops_outcomes_and_source(self):
        def step(line, title, **extra):
            return dict(file="main.py", line=line, text=title, **extra)

        steps = [step(4, "进入"), step(5, "有效？", next=[dict(to=3, label="是"), dict(to=5, label="否")]),
                 step(6, '写入 "编号"'), step(6, "完成", next=[], outcome="success"),
                 step(5, "重试？", next=[dict(to=2, label="继续"), dict(to=6, label="取消")]),
                 step(6, "``` <script> |", outcome="failure")]
        notes = dict(architecture=self.stamp, business=[dict(name="清理", room="历史", summary="删除", steps=steps)])
        text = self.run_cli("text", "--no-save", notes=notes)
        self.assertEqual(text.count("```mermaid"), 2)
        overview, detail = [chunk.split("```")[0] for chunk in text.split("```mermaid")[1:]]
        self.assertIn('N4 -->|"继续"| N2', overview)
        self.assertIn('N5 -->|"继续"| N2', detail)
        for diagram in (overview, detail):
            self.assertIn("成功", diagram)
            self.assertIn("失败", diagram)
            self.assertNotIn("<script>", diagram)
            self.assertIn("#34;", diagram)
        self.assertIn("main.py:6", text)

    def test_notes_and_confirmed_design_with_discrepancy(self):
        nodes = {n["id"]: n for n in self.project["nodes"]}
        api = next(k for k in nodes if nodes[k]["name"].startswith("DELETE "))
        doc = dict(kind="design", scope="modules", file="docs/设计.md", line=1, confirmed=True,
                   sha256=sha256(self.design.read_bytes()).hexdigest(), text="历史模块允许恢复",
                   difference=dict(file="storage.py", line=3, text="只记录删除的编号"))
        notes = dict(architecture=self.stamp, knowledge=[doc],
                     notes=[dict(id="local:storage", stamp=nodes["local:storage"]["stamp"],
                                 what="维护查询记录", role="处理历史变更")],
                     business=[dict(name="清理历史", room="阅读", summary="删除一条查询",
                                    steps=[dict(file="main.py", line=6, text="传递编号", links=[api])])])
        content = self.run_cli("text", "--no-save", notes=notes)
        for fact in ("清理历史", "已确认设计", "历史模块允许恢复", "只记录删除的编号", "storage.py:3",
                     "维护查询记录", "docs/设计.md:1"):
            self.assertIn(fact, content)
        self.assertNotIn("历史模块允许恢复", content.split("# 接口契约")[1])
        self.assertFalse(self.home.exists())
        doc["confirmed"] = False
        self.assertIn("confirmed", self.run_cli("text", "--output", self.out, notes=notes, fail=True))
        doc["confirmed"] = True
        self.design.write_text("撤回")
        self.assertIn("changed", self.run_cli("text", "--output", self.out, notes=notes, fail=True))
        self.assertFalse(self.out.exists())

    def test_legacy_graph_prose_uses_order_and_rejects_broken_transitions(self):
        graph = self.work / "legacy.json"
        steps = [dict(file="main.py", line=i, role=title) for i, title in [(5, "请求"), (6, "删除")]]
        self.project["nodes"].append(dict(id="flow:0", kind="flow", name="清理", evidence=steps))
        graph.write_text(json.dumps(self.project))
        args = "text", "--graph", graph, "--no-save"
        doc = self.run_cli(*args)
        self.assertIn("N1 --> N2", doc)
        self.assertEqual(doc.count("```mermaid"), 1)
        steps[0]["next"] = [{"to": 99}]
        graph.write_text(json.dumps(self.project))
        self.assertIn("targets", self.run_cli(*args, fail=True))

    def test_graph_source_match_no_save_and_stale_notes(self):
        f = self.work / "project.json"
        f.write_text(json.dumps(self.project))
        before = list(self.root.rglob("*"))
        args = "text", "--graph", f, "--no-save"
        self.assertEqual(self.run_cli(*args), self.run_cli("text", "--no-save"))
        self.assertEqual(before, list(self.root.rglob("*")))
        self.assertFalse(self.home.exists())
        self.save("storage.py", "def changed(): pass\n")
        self.assertIn("revision", self.run_cli(*args, fail=True))
        self.assertIn("source changed", self.run_cli("text", "--no-save",
                      notes={"architecture": self.stamp, "knowledge": [{}]}, fail=True))
        self.run_cli("text", "--output", self.out, "--no-save", fail=True)
        self.assertFalse(self.out.exists())

    def test_preserve_edits_and_reject_link_before_writing_any_file(self):
        paths = list(map(Path, self.run_cli("text").splitlines()))
        self.assertTrue(all(p.is_relative_to(self.home) for p in paths))
        self.assertEqual(self.run_cli("text").splitlines(), list(map(str, paths)))
        self.out.mkdir()
        last = self.out / FILES[-1]
        last.write_text("手工修改")
        self.run_cli("text", "--output", self.out, fail=True)
        self.assertEqual(last.read_text(), "手工修改")
        last.unlink()
        last.symlink_to(paths[-1])
        self.run_cli("text", "--output", self.out, fail=True)
        self.assertEqual(list(self.out.iterdir()), [last])

    def test_non_http_interfaces_and_unknown_coverage(self):
        for f in self.root.glob("*.py"):
            f.unlink()
        result = self.run_cli("text", "--no-save")
        self.assertNotIn("DELETE /history", result)
        self.assertIn("尚未识别", result)
        self.save("receiver.py", """def WndProc(hwnd, uMsg, wp, lp):
    if uMsg == 0x4A:
        return receive()
def load(term: str, flag='plaintext-secret') -> str:
    return term
""")
        result = self.run_cli("text", "--no-save").split("# 接口契约")[1]
        for fact in ("WndProc", "WM_COPYDATA", "load(", "term", "str"):
            self.assertIn(fact, result)
        self.assertNotIn("plaintext-secret", result)

    def test_doc_reference_must_stay_in_project(self):
        outside = self.work / "private.md"
        outside.write_text("outside")
        link = self.root / "docs/link.md"
        link.symlink_to(outside)
        for path in ("../private.md", "docs/link.md", str(outside), "docs/设计.md"):
            entry = dict(scope="architecture", kind="document", file=path, line=9, text="source",
                         sha256=sha256(self.design.read_bytes()).hexdigest())
            self.run_cli("text", "--output", self.out, fail=True,
                         notes=dict(architecture=self.stamp, knowledge=[entry]))
        self.assertFalse(self.out.exists())

    def test_relative_output_and_document_ambiguity(self):
        self.save("docs/routes.md",
            "POST /history 返回 HTTP 202。\nDELETE /history/{key} HTTP 201 或 HTTP 403\n"
            "GET /other 和 POST /history HTTP 401\n")
        actual = [Path(p) for p in self.run_cli("text", "--output", "docs/模型").splitlines()]
        self.assertEqual(actual, [self.root / "docs/模型" / name for name in FILES])
        text = actual[2].read_text()
        self.assertIn("docs/routes.md:1", text)
        self.assertNotIn("docs/routes.md:2", text)
        self.assertNotIn("docs/routes.md:3", text)
        self.assertIn("HTTP 202", text)
        self.assertIn("HTTP 201、HTTP 400", text)
        self.assertTrue(self.run_cli("text", "--no-save").endswith(text))

    def test_foreign_evidence_and_stale_explanation(self):
        path = self.work / "graph.json"
        node = next(n for n in self.project["nodes"] if n["kind"] == "api")
        node["evidence"][0]["line"] = 100000
        path.write_text(json.dumps(self.project))
        self.assertIn("outside", self.run_cli("text", "--graph", path, fail=True))
        notes = [dict(id=node["id"], stamp="old", what="过时的模块职责", role="过时")]
        text = self.run_cli("text", "--no-save", notes=notes)
        self.assertNotIn("过时的模块职责", text)
        self.assertIn("已停用旧的 AI 解释", text)
