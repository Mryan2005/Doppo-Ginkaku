# 多轮需求记录

`/wish` 与 `/design` 在同一项目根目录沿用任务 UUID。每轮先读当前清单，再按可独立修改和验收的结果拆分原话。一句话可对应多个 ID。

- `source` 保留本轮关键原句，`text` 写完整生效含义，`status` 标状态。更正沿用原 ID，补充另编 ID。「只把超时改成 45 秒」只改时限。保留其他选择、补充、范围、数值、单位、否定和例外。
- 「失败不能丢草稿」是 `confirmed` 的保护要求。「本次不做同步」是 `excluded`，「下版再同步」是 `deferred`。都保留依据。未决项为 `pending`，预选和建议未经采纳不能算确认。
- 每轮回报任务、修订和变化。会话压缩、恢复或转阶段时读最新版。缺失的原话或选择标为待确认，只暂停相关小节。
- `no-save` 不调用记录命令，每轮在回复中保留完整 ID、原句、含义、状态和修订。新清单从 `R001` 编号，不虚构 UUID。

## 旧稿需求编号

先按文件、小节和原意核对现有编号与引用。沿用稳定的自定义 ID。缺号、混用或重号影响追踪时，列出位置和候选映射，主动问「要在原文补号、保留原文另建对照表，还是暂不处理？也可以指定编号规则」。同号异义先澄清，已有答复不重问。

只读、评审和等待答复时只预览，继续无关工作。暂缓时以原文位置追踪，不把临时编号当成确认项。获准后保留原文和有效 ID，避开已用和停用编号，按选定方式实际补写并同步范围内的设计、实现和验收引用，回读检查冲突、遗漏和断链。改写受保护的原稿须另获授权。报告改动和遗留项。

## 愿望初稿

按[需求分析](../../wish/SKILL.md)用一两个操作场景说明目标、限制、排除项和可衡量的非功能要求。用[地图](project-context.md)核实已有入口与冲突，区分项目现状、用户要求和待验证的推断，附项目修订与缺口。

每轮按[训练提示](design-experience.md#训练提示)用 `recall wish` 查一两个操作词。即便没有命中，也可基于场景提出有理由的建议。已回答或明确排除的内容不重问。合并询问影响行为、范围、数据去留或验收的疑点。建议单列，采纳后才记入确认原话，不抄训练文本或编号。一般纠正更新清单，可将已证实的遗漏记入[项目经验](design-experience.md)。明确要求学习通用规则时交[训练](../../train/SKILL.md)，练习题不建档。

界面只读[主题](design-theme.md)，保留风格、页面和例外。方向未定可给建议，不改默认值。按需附[界面](design-ui.md)、[文本 UML](design-uml.md)、[伪代码](design-pseudocode.md)或空骨架。保存片段也须[审查](planning.md#保存前检查)，详细建模留给 `/design`。

## 本地记录入口

Python 3.10+。`INTAKE` 指向[清单脚本](../scripts/design_intake.py)。`new` 只运行一次，`TASK` 用返回的 `task`，首次更新的预期修订号是 `0`。

```sh
python3 "$INTAKE" --project "$ROOT" new
python3 "$INTAKE" --project "$ROOT" show "$TASK"
python3 "$INTAKE" --project "$ROOT" update "$TASK" 0 <<'JSON'
[
  {"source":"30 秒超时，且保留已填内容","text":"提交时限为 30 秒","status":"confirmed"},
  {"source":"30 秒超时，且保留已填内容","text":"超时后保留已填内容","status":"confirmed"}
]
JSON
```

`update` 只传改动。修改已有项带 `id`，省略即新增。可加 `--context "$WISH_CONTEXT"` 传入 `context --stage wish` 的 JSON，只记录地图版本和额外文件路径，后续默认保留。脚本在 Codex 本地 `software-development-framework/intake/` 保存并回读。修订冲突先重读再合并。

## 只读取本轮变化

持有可信上版时用 `update "$TASK" "$REV" --delta`，续办用 `show "$TASK" --since "$REV"`。缺基线时用普通 `show`。`no-save` 只在对话中比对。

`changes` 按当前顺序列出完整 `before` 和 `after`，新增项的 `before` 为 `null`。`context_changed` 为真时重查项目依据。同 ID 原样重提且地图未变不升号。只比较两端的生效值，`from_revision` 与 `revision` 不同即须重核交接，即使改回原文让 `changes` 为空。

## 交付前核对

逐节加载必要内容，交付前对照完整清单核对边界、例外、未决项和[逐项验收](planning.md#设计小节)。独立逻辑审查员只接收候审范围的条目和必要依据。
