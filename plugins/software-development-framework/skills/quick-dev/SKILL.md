---
name: quick-dev
description: "Doppo-Ginkaku 快速开发。用户说「快速开发」、/quick-dev，或明确要求把需求写入设计文稿后直接实现时使用。保存并回读设计后自动进入开发和验收。"
---

# 快速开发

先复用或澄清[产品用途、使用者和边界](../product/SKILL.md)，无需另建产品稿。小改沿用一个可验收小节和已有调用方依据。按[分节批准与交接](../software-development-framework/references/lifecycle.md#分节批准与交接)缩小设计篇幅时仍须获准保存、实现和验证。分节未包含必要前置或保护项时先补齐，不以窄测放行。

需求与设计文档只用 [Markdown 纯文本](../software-development-framework/references/planning.md#文档格式)（`.md`），不生成 PDF。流程图使用 Mermaid 代码块。

`/quick-dev <需求>`、`$quick-dev <需求>` 和「快速开发，……」授权按本次要求连续完成 **提要求 → 写入设计文稿 → 开发 → 验收**。需求明确时直接做完，不要求用户逐步输入 `/wish`、`/design`、`/approve` 或 `/dev`。

## 先判断范围

- 按[任务 Token 预估](../software-development-framework/references/project-context.md#任务-token-预估)合计文稿、审查、开发和验收，复用同一次估算。仅询问用量时按只读预估处理，不建档、不写入、不启动开发。
- 只问用法、引用命令或练习题时不执行。只有命令且当前没有明确任务时，只问希望实现什么。仅要求起草、评审或要求先给用户确认的，按[设计](../design/SKILL.md)停在指定位置。
- `no-save` 只在对话中给出需求、设计文稿和拟验证项。按设计的只读规则通过标准输入检查，不建档、不写入、不启动开发。
- `/dev quick` 仍用于局部小改。快速开发沿用[开发选档](../dev/SKILL.md#确定本次模式)，按实际风险选择 Quick、Standard 或 Rigorous。即使执行阶段选到 Quick，本流程也必须先保存设计。不要因为用户说“快”而降低检查等级。

## 1. 接收要求

核对目标项目、分支、项目指令和用户已有改动。按[需求清单](../software-development-framework/references/intake.md)读取现有任务或创建一次任务，保留原话、修订、已选项、例外和排除项。用[项目地图](../software-development-framework/references/project-context.md)只查相关入口、已有实现、调用方和回归范围。能从代码确认的直接核实。只追问会改变行为、权限、数据或验收的关键缺口。不要把推断写成已确认条件。 已有[业务模型](../business-model/SKILL.md)时复用相关流程，按[愿望初稿](../software-development-framework/references/intake.md#愿望初稿)先提取需求，再简述总体流程与分工，不额外开一轮确认。

## 2. 先写入设计文稿

设计者按[建模与详细设计](../design/SKILL.md)先说明对象关系和状态变化，只细化本次涉及的小节。小需求可写一个小节。已有设计沿用有效约束，在对应需求目录修订原稿。每节给出需求 ID 和原意、可观察结果、复用位置、修改边界、行为伪代码、目标语言与测试骨架、失败行为和验收用例。固定当前项目版本，按[独立审查](../software-development-framework/references/syntax-review.md)核对同一候审包的覆盖、语法与逻辑。

协调者按[保存与交接](../software-development-framework/references/handoff.md#快速开发先保存文稿)使用 `seal --quick-dev --save-design` 保存核验过的 Markdown，回读一致后报告文稿路径和修订。按[需求目录](../software-development-framework/references/requirement-drafts.md)分别回读分析和设计，核对索引。未通过审查、落盘失败或回读不符时不得开发。独立审查失败按诊断修订再审，缺少条件时保留旧版、交付草稿并指出缺口。

## 3. 紧接着开发和验收

- 只按已保存的修订和获准小节实施，先核对[改动范围](../software-development-framework/references/dev-evidence.md#改动范围)。GUI 未指定区域及其他模块保持原样。跨出文稿范围先说明影响并询问，不能自行扩写文稿为额外实现补依据。
- 同一请求已授权的范围直接继续。若项目另有强制人工批准或用户要求等待，按[批准范围](../approve/SKILL.md)核对。只交接本轮有效材料、文稿位置和核验标识。开发者与设计者、审查员、验收者使用不同会话。
- 开发者先用 `verify` 加 `--quick-dev` 核验交接。只有带 `design_file` 和 `design_revision` 的结果为 `ready` 才可编辑实现和测试。按[开发](../dev/SKILL.md)中已选模式和小节实施，跳过重复起草，沿用复用决策、批准的断言与回归范围。高风险任务在实现前固定隐藏测试。不得自行改验收标准。
- 若需求、项目契约或文稿发生变化，先核对差异，受影响内容重新审查、保存和交接。恢复任务时复用有效修订，未变更不重复写稿。开发失败保留文稿，说明已做的改动和阻塞。
- 沿用开发中的[测试](../test/SKILL.md)结果，按[独立验收](../verify/SKILL.md)逐条验证。交付文稿链接、任务修订、实现位置、测试结果及未覆盖项。分别说明文稿是否已保存、代码是否已实现和验收是否通过。此命令不自动提交、推送、合并、发布或部署。

协调者复用[开发收尾](../dev/SKILL.md#开发收尾)索引已核实的重要结论，同一次交付只记一次。
