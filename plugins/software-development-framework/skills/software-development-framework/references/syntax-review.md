# 独立审查与保存

从项目根目录调用 Python 3.10+。`SCRIPTS` 为[共用脚本目录](../scripts)的绝对路径。SQL 检查另需 `python3 -m pip install -r "$SCRIPTS/requirements-sql.txt"`。独立审查需要可用的 Codex CLI 和文件登录或已有的 `OPENAI_API_KEY`。

审查前按[模型与分工](engineering-team.md#按预计用量安排-agent)固定本次模型和强度。短材料直接传 JSON。转义开销较大的长文本以首行 JSON 和随后完整原文传给模型，字段标明字节数及 SHA-256。两位审查员独立读取证据，原始输入、验收条件、回执指纹和保存门槛不变。

## 独立逻辑审查与需求覆盖

语法与逻辑送审前均核对材料。逻辑回执必须包含[隐私与安全检查](privacy-security.md)的两项依据。旧回执缺项应重审，不能手填补齐。

将候审 Markdown 全文、清单条目、覆盖映射和必要的项目证据组成 UTF-8 JSON。每项证据含 `source` 和 `text`。有影响的未决项标 `pending`。概念稿可用对应小节内的 `verification` 代替用例，并将 `tests` 留空。建档稿将清单的 `task` 和 `intake_revision` 一起写入包顶层，取值为任务 UUID 和清单的整数 `revision`。保存核验、交接及带清单验收用同一项目和 `--task`。无任务草稿和旧格式可同时省略两项。

```json
{
  "design": "## checkout.submit R001\n```pseudocode\n提交失败时保留表单内容。\ntest failed_submit_preserves_form:\n    when:\n        submit_invalid_form()\n    then:\n        验证用户填写的表单内容保持原值。\n```",
  "requirements": [{"id":"R001","source":"提交失败要保留输入","text":"提交失败时保留用户已填写的字段","status":"confirmed"}],
  "coverage": {"R001":{"section":"checkout.submit","tests":["failed_submit_preserves_form"]}},
  "evidence": []
}
```

详细稿只为 `confirmed` 项建立生效映射。每个确认项要有用例，每个 `pseudocode` 测试也要回指至少一个确认项。跨节共享时引用同一个用例 ID，无需复制定义。检查漏项时先按诊断里的 ID 和行号核对，不能通过删除反例来消除报错。结构一致仍需业务逻辑审查。

详细 `no-save` 设计将该 JSON 经 stdin 交给 `python3 -B "$SCRIPTS/review_design_logic.py" --check-coverage --require-behavior --require-tests -`。该命令核对语法、需求和验收链接，`coverage-only` 仅供草稿反馈。`no-save` 概念稿省略后两项开关，另将原始 Markdown 传给 `python3 -B "$SCRIPTS/check_design_syntax.py" --format markdown -` 检查语法。`no-save` 只在回复展示，跳过落盘流程。

## 保存前核对回执

在项目外的临时区准备同一份候审 Markdown（`DESIGN`）、JSON（`PACKET`）和回执。收到页面导图时，先将[导图层级和跳转规则合入正文](../../page-flow/format.md#合入设计文稿)，用合稿全文生成 `PACKET.design`，再送两项独立审查。两份回执都须返回 `verdict: pass`。

以下命令用于已允许保存的完整详细稿。将当前任务 UUID 和修订号写入候审包的 `task` 和 `intake_revision`。`--save-design` 放在候审文件参数（此处为标准输入 `-`）之后。

```sh
python3 "$SCRIPTS/review_design_syntax.py" --format markdown --require-behavior --require-tests - < "$DESIGN" > "$SYNTAX" &&
python3 "$SCRIPTS/review_design_logic.py" --require-tests - < "$PACKET" > "$LOGIC" &&
python3 "$SCRIPTS/verify_design_receipts.py" "$PACKET" "$LOGIC" "$SYNTAX" - \
  --project "$PWD" --task "$TASK" --format markdown --require-behavior --require-tests --save-design < "$DESIGN"
```

- 核验后按[需求目录](requirement-drafts.md)逐份回读，通过 `design_file` 和 `design_revision` 定位首份稿和修订。多稿另有 `design_files`，绑定全部路径和内容指纹。明确指定 `--save-design "设计/词典搜索.md"` 时额外导出完整候审稿，已有不同内容不覆盖。导图随所属需求保存。此步不封存交接或启动开发。
- 省略 `--save-design` 时只核验。概念稿、`--scope section`、`--artifact` 和 `--no-save` 均不能搭配保存选项。用户要求 `no-save` 时只做上文的静态检查。
- 概念稿按实际范围省略行为和验收参数。用 `check_design_syntax.py --help` 查看[支持的格式及选项](../scripts/syntax_options.py)。独立的 `sql` 或 `sql-like` 文件可加 `--dialect <方言>`。Markdown 在 SQL 代码围栏首行写明方言，如 `sql sqlite`。
- `theme` 以设计中的实际配置参与审查。独立评审不接收历史方案、分数或本地状态。
- 完整交付核对最新任务的全部条目。独立小节用 `--scope section` 核对所引条目，另按[分节批准与交接](lifecycle.md#分节批准与交接)处理。回执核对候审包、设计及待写入字节的[指纹](handoff.md#开发验收与评审)。
- 逐步核对退出码，只有保存命令成功且返回路径和修订才报告已保存。独立审查拒绝（退出码 1）时按诊断修稿，内容或依据改变后重审。缺解析器、未登录、超时或结果不可核验（退出码 2）时保留原版本，展示草稿、已做检查、阻塞原因、修复命令与[反馈入口](feedback.md)，继续不受影响的小节。

### 独立源码骨架

在 `PACKET.artifacts` 中按原型标识存放源码全文。已批准的可运行测试和夹具另加[路径映射](design-acceptance.md#保留已批准的可执行验收)。Python 与 SQL 使用相应格式的独立语法审查。其他语言运行 `check_native_skeleton.py <候审文件> -- <项目语法检查命令> {source}`，工具替换绝对路径并核对检查前后的指纹。

核验 Markdown 时追加 `--artifact-receipts <JSON>`，为每个原型标识提供完整回执。单独保存某个骨架时改用 `--artifact <标识>`，将该骨架的回执作为语法回执并经 stdin 传入骨架原文。按该文件的检查选项核验，原生检查使用 `--format native`。

## 会话与记忆隔离

[语法审查员](../agents/syntax-compliance-reviewer.toml)只接收候审内容、检查参数和机器结果。机器检查失败时直接返回诊断。[逻辑审查员](../agents/logic-compliance-reviewer.toml)单独核对通过覆盖检查的候审包。起草、修订和保存由主流程负责。

所有独立审查只接收当前材料。不要把历史经验、评分或摘要混入文本。评审运行器和交接工具会拒绝结构化经验记录、检索结果与排名。评审环境设置 `SDF_ISOLATED_REVIEW=1`，禁止项目偏好和经验工具读写。隐藏测试及配对评分命令也会使用空白的临时 `CODEX_HOME` 与同一标记。仍需用隔离测试环境限制对宿主文件的访问。使用宿主直接启动评审时同样关闭经验、记忆和会话继承。

所有评审角色使用[同一份隔离设置](../agents/isolation.toml)，每次由运行器组装独立配置，启动全新的 `codex exec --ephemeral`。临时 `CODEX_HOME` 和空工作区不继承作者会话、项目规则、历史、记忆或评语。禁用工具、连接器、插件和子 Agent，拒绝包含工具调用的记录。只在需要时以 0600 权限临时复制登录文件，结束后清理。本地隔离不改变服务端帐号与组织设置。[非交互模式](https://developers.openai.com/codex/noninteractive) · [配置参考](https://developers.openai.com/codex/config-reference)
