---
name: wish
description: "Doppo-Ginkaku 的 /wish 需求分析。把想法、故障反馈或多轮纠正整理成可核对的场景与需求初稿，保留原话、例外和待定项。"
---

# 需求分析

`/wish`、`$wish` 只整理需求，不改生产代码。先核对项目、分支、已有改动和指令。按[用量](../software-development-framework/references/project-context.md#任务-token-预估)分组核对，保留全部原话。仅问预估时只读，练习题走[训练](../train/SKILL.md)。从[边聊边设计](../design/SKILL.md#边聊边设计)进入时沿用对话草案，明确要求保存前不另建档。

## 逐轮核对

1. 从真实操作还原「谁在什么条件下做什么，现在哪里不合意，完成后能看到什么」。把能独立改变或验收的结果分开，保留明确的性能目标和资源上限。区分新增行为、必须保持的行为和本次不做的范围。「失败不能清空草稿」是要验证的限制，别归入排除项。遇到 Bug，分开记录触发步骤、实际现象与期望，原因猜测单列。
2. 同项目沿用[需求清单](../software-development-framework/references/intake.md)与 UUID。接手旧稿[缺号先问](../software-development-framework/references/intake.md#旧稿需求编号)。允许保存时用[清单脚本](../software-development-framework/scripts/design_intake.py)新建一次或读取最新版。按预期修订 `update`，已掌握上版时用 `--delta` 回读。更正沿用原 ID，补充另编 ID。把未改的选择、例外、否定、数值、单位和指定做法带入生效含义。冲突时重读再合并。
3. 用[地图](../software-development-framework/references/project-context.md)的 `context --stage wish --task` 查已有入口与约束，已有清单可加 `--requirements`。允许保存时加 `--index`，只读用 `--no-save`。记录源码位置和版本，变化时重查，扫描不可用时手查。每轮按[阶段检索](../software-development-framework/references/design-experience.md#训练提示)用操作词 `recall wish`，遇到惯用表达同时核对项目说法。只读加 `--cases-only`，禁用经验时尊重设置。
4. 用实际例子检查正常操作和最容易误解的例外。`case_prompts` 只提示漏项。推断和预选项不计入确认需求或验收条件。先查已答内容和项目约定，合并询问仍会改变结果、范围或数据去留的疑点，标为 `pending`。答复后按原句更新。

## 交付

先给一两个用户可观察的场景，列出变化、保留项、边界和待定问题。对照完整清单，建档后附任务、修订和本轮变化。`no-save` 不建档、不写经验，每轮仅在回复给出完整 ID、原句、含义、状态和修订。文稿只用 [Markdown 纯文本](../software-development-framework/references/planning.md#文档格式)，流程图用 Mermaid。

- 涉及界面时区分任务与入口，核对[已有页面](../software-development-framework/references/design-ui.md#页面职责查重)，只读[主题](../software-development-framework/references/design-theme.md)。借鉴 App 时按需求 ID 记录对象、页面、借鉴点和保留项，未指定品牌不代选，不查图。
- 从 [`/init` 反推](../init/references/as-built.md#反推与检查需求)进入时，核对实际入口、外部事件、失败与测试依据。区分现状和推断目的，问题与需求放在同一稿前半，保留人工稿和原任务。
- 仅按需附界面、[文本 UML](../software-development-framework/references/design-uml.md)或简短草案。保存设计片段和骨架也须[审查](../software-development-framework/references/syntax-review.md)。明确要求细化时携最新清单转[设计](../design/SKILL.md)，接口、类和算法留到该阶段。
