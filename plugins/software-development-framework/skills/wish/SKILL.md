---
name: wish
description: "Doppo-Ginkaku /wish 需求分析与初步设计。梳理场景和范围，对标指定对象找差距，提出总体流程、模块分工和方案取舍。"
---

# 需求分析与初步设计

`/wish`、`$wish` 先做需求分析，再做初步设计，不改生产代码。只要需求分析就止于分析。只要初步设计时复用已有需求，缺关键决定只问受影响项。预估只读，练习走[训练](../train/SKILL.md)。从[边聊边设计](../design/SKILL.md#边聊边设计)沿用草案，明确要求保存前不另建档。

用户要对标时，先在回复中[展示差距并让用户选](../software-development-framework/references/reference-comparison.md)。按编号说清哪里不同、各家哪些做法值得借鉴、为什么以及哪些不动。明确的选择直接沿用，其余按用户取舍定需求和优先级。

## 需求分析

先沿用[产品定义](../product/SKILL.md)核对谁受益、哪些责任属于当前产品。定位变化时先澄清受影响的边界。已有[业务模型](../business-model/SKILL.md)时，沿流程编号核对参与者、触发、约束与例外，确定哪些步骤由系统支持、哪些仍在系统外。沿用同一任务，在需求的 `business_flows` 引用已登记的流程编号，不复制全文。当前做法、推测目的与用户要求分开。没有模型时可直接从原句开始，只有业务边界不清才补查。

1. 说明谁在何条件下做什么、现状和预期。按可独立验收的结果分项，区分新增、保留和排除。Bug 分开触发步骤、实际、预期和假设。从原话找最易被破坏的约束，改变一个真实条件核对成败。「失败不能清空草稿」是必验限制。
2. 核对项目、指令、分支和改动。先[检索需求目录](../software-development-framework/references/requirement-drafts.md#按需找稿)，按[清单](../software-development-framework/references/intake.md)沿用任务 UUID。旧稿缺号先问。允许保存时用 `design_intake.py` 读取或创建一次。更正先查[对象与版本](../software-development-framework/references/intake.md#更正对象与答复)。补充和更正同一目标沿用原 ID。保留原话、前置、选项、例外、否定、数值、单位、性能与资源上限和指定做法。
3. 可信上版仍可见才按预期修订 `update --delta`，按[影响](../software-development-framework/references/intake.md#影响范围)补读受影响项。冲突、换版或上下文缺失先读全再合并。[按量分批](../software-development-framework/references/project-context.md#任务-token-预估)，不截断原话。
4. [地图](../software-development-framework/references/project-context.md) `context --stage wish --task` 查入口和约束，有清单可加 `--requirements`。可保存加 `--index`，只读加 `--no-save`。留存版本和位置，变化重查，缺口手查。每轮按[阶段检索](../software-development-framework/references/design-experience.md#训练提示)用操作词 `recall wish` 查案例与说法，只读加 `--cases-only`，禁用经验则跳过。
5. 案例仅提示漏项，推断和预选项不计入确认需求或验收条件。未采纳建议单列，不阻塞工作。先查已答与约定，合并询问仍影响结果、范围或数据去留的疑点，标 `pending`。按答复原句更新。

## 初步设计

只展开明确的范围。沿主场景写总体流程、失败或返回路径，说明模块和页面分工、跨系统数据去向与复用点。有取舍时说明理由、先后顺序和风险。小改可各写一句。

同一 ID 用 [`preliminary`](../software-development-framework/references/intake.md#愿望初稿) 单列方案。待定、暂缓、排除项不展开。用户指定的实现限制照录，类、字段、接口签名、算法和骨架留给[建模与详细设计](../design/SKILL.md)。

## 交付

评审需求时执行[隐私与安全检查](../software-development-framework/references/privacy-security.md)，从目的、对象、数据去向和角色权限找缺口，未确认的约束留待确认。

交付前在允许保存时执行 [`save-wish TASK REV`](../software-development-framework/references/requirement-drafts.md)，按需求写入 `wish.md` 并回读，更新索引。普通纠正修订原稿，只有需要独立展开的新目标才另建需求目录。

核对完整清单。用一两个可观察场景说明变化、边界、保留与待定项。建档附任务、修订和变化。`no-save` 不建档、不写经验，对话保留 ID、原句、含义、状态和修订。可信基线可只展示变化，交接、恢复、用户索取或基线不明时核对全稿。文稿限 Markdown 纯文本，流程图用 Mermaid。

- 界面按 ID 记目标模块、页面、入口、控件和[修改边界](../software-development-framework/references/design-ui.md#界面修改边界)。分清 App、截图或草图的借鉴点、保留项与明确要求的行为。[查重](../software-development-framework/references/design-ui.md#页面职责查重)并只读[主题](../software-development-framework/references/design-theme.md)，不代选品牌或另查图。
- [反推](../init/references/as-built.md#反推与检查需求)核对入口、外部事件、失败与测试，分清现状和推断。问题随对应需求保存在分析稿，保留人工稿和原任务。
- 按需附界面草图、总体流程图或[文本用例](../software-development-framework/references/design-uml.md)。明确要求的设计片段或骨架按对应阶段处理，保存仍须[审查](../software-development-framework/references/syntax-review.md)。
