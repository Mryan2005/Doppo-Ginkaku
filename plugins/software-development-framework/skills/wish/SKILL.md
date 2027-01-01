---
name: wish
description: "Doppo-Ginkaku /wish 需求分析。把想法、故障和多轮纠正整理成可验证的场景、约束和愿望初稿。"
---

# 需求分析

`/wish`、`$wish` 只整理需求，不改生产代码。预估只读，练习走[训练](../train/SKILL.md)。从[边聊边设计](../design/SKILL.md#边聊边设计)沿用草案，明确要求保存前不另建档。

## 逐轮核对

1. 说明谁在何条件下做什么、现状和预期。按可独立验收的结果分项，区分新增、保留和排除。Bug 分开触发步骤、实际、预期和假设。从原话找最易被破坏的约束，改变一个真实条件核对成败。「失败不能清空草稿」是必验限制。
2. 核对项目、指令、分支和改动。先[检索需求目录](../software-development-framework/references/requirement-drafts.md#按需找稿)，按[清单](../software-development-framework/references/intake.md)沿用任务 UUID。旧稿缺号先问。允许保存时用 `design_intake.py` 读取或创建一次。更正先查[对象与版本](../software-development-framework/references/intake.md#更正对象与答复)。补充和更正同一目标沿用原 ID。保留原话、前置、选项、例外、否定、数值、单位、性能与资源上限和指定做法。
3. 可信上版仍可见才按预期修订 `update --delta`，按[影响](../software-development-framework/references/intake.md#影响范围)补读受影响项。冲突、换版或上下文缺失先读全再合并。[按量分批](../software-development-framework/references/project-context.md#任务-token-预估)，不截断原话。
4. [地图](../software-development-framework/references/project-context.md) `context --stage wish --task` 查入口和约束，有清单可加 `--requirements`。可保存加 `--index`，只读加 `--no-save`。留存版本和位置，变化重查，缺口手查。每轮按[阶段检索](../software-development-framework/references/design-experience.md#训练提示)用操作词 `recall wish` 查案例与说法，只读加 `--cases-only`，禁用经验则跳过。
5. 案例仅提示漏项，推断和预选项不计入确认需求或验收条件。未采纳建议单列，不阻塞工作。先查已答与约定，合并询问仍影响结果、范围或数据去留的疑点，标 `pending`。按答复原句更新。

## 交付

交付前在允许保存时执行 [`save-wish TASK REV`](../software-development-framework/references/requirement-drafts.md)，按需求写入 `wish.md` 并回读，更新索引。普通纠正修订原稿，只有需要独立展开的新目标才另建需求目录。

核对完整清单。用一两个可观察场景说明变化、边界、保留与待定项。建档附任务、修订和变化。`no-save` 不建档、不写经验，对话保留 ID、原句、含义、状态和修订。可信基线可只展示变化，交接、恢复、用户索取或基线不明时核对全稿。文稿限 Markdown 纯文本，流程图用 Mermaid。

- 界面按 ID 记目标模块、页面、入口、控件和[修改边界](../software-development-framework/references/design-ui.md#界面修改边界)。分清 App、截图或草图的借鉴点、保留项与明确要求的行为。[查重](../software-development-framework/references/design-ui.md#页面职责查重)并只读[主题](../software-development-framework/references/design-theme.md)，不代选品牌或另查图。
- [反推](../init/references/as-built.md#反推与检查需求)核对入口、外部事件、失败与测试，分清现状和推断。问题随对应需求保存在分析稿，保留人工稿和原任务。
- 按需附界面或[文本 UML](../software-development-framework/references/design-uml.md)。保存设计片段或骨架仍须[审查](../software-development-framework/references/syntax-review.md)。需细化接口、类或算法再带最新清单转[设计](../design/SKILL.md)。
