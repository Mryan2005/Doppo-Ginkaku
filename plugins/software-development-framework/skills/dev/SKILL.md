---
name: dev
description: "Doppo-Ginkaku 的 /dev、/agile 开发与 Bug 修复。用户明确要求动手时，从需求或已审设计实现功能，复现故障、定位根因、修复并验证。支持自动选档和 Quick、Standard、Rigorous。"
---

# 开发与交付

中途更正先查[影响范围](../software-development-framework/references/intake.md#影响范围)。把风险、复杂度和用量分别判断。执行[分节交接](../software-development-framework/references/lifecycle.md#分节批准与交接)时只实现获准范围，受影响的其他调用方仍须检查。仅同一开发者的等价可选自测可按[复用条件](../software-development-framework/references/progress.md)省去重复执行。

`/dev`、`$dev` 和明确修改请求沿用最近对象、原句、纠正及限制。先定位，仍有歧义才问。咨询、许愿、设计或训练示例不授权实现。[讨论中](../design/SKILL.md#边聊边设计)只改草案。`no-save` 只给定位、拟改内容与验证计划，不建档、不运行项目。未经授权不提交、推送、合并或发布。

- 新报症状、只问原因或「先别改」走[只读分析](../analyze/SKILL.md)。明确修复或同一修复未完成，按[故障修复](../software-development-framework/references/bug-repair.md)复现、定位、复验。要求提速按[性能实测](../software-development-framework/references/performance.md)。
- 快速开发、`/quick-dev` 或先存稿再做走[快速开发](../quick-dev/SKILL.md)。已有交接先[核验修订](../software-development-framework/references/handoff.md)，按封存模式接手，不重复建档。文稿限 Markdown 纯文本。
- 「用满血版开发」等同 `/dev rigorous`，即使任务很小也执行完整流程，仅提及、否定或询问满血版不切档。

## 日常小改

核对项目指令、差异、入口和调用方。授权明确、依赖清楚、风险低的小修复、文案和简单调整默认 Quick。只问、讨论或 `no-save` 不进入修改循环。指定其他档、先存稿、已有正式交接、显式 `/verify` 或正式验收走相应流程。

1. 沿用下文 `recall dev --brief` 和定位。缺线索才查地图 `context --stage dev --brief --limit 2 --query <符号或路径>`。无需建任务、设计稿、全库统计或验收包。
2. 按下文实施原则修根因，保护兼容性、用户改动和必检项。沿原场景和相邻对照验证，失败按反例修正。跨模块、共享契约或风险不明时重判，自动选档遇高风险自动走 Rigorous。
3. 另开不继承记忆和对话的会话，按原句独立复核差异并重跑针对性检查，不传实现思路或自测结论。简报修改、验证和缺口，缺独立证据只报自测。按开发收尾结束。

## 敏捷开发

`/agile <需求>` 或直接做，需求清楚就直接开发，默认不另写设计稿。裸命令沿用唯一明确待办，否则只问要做什么。咨询、引用、示例与 `/agile no-save` 均只读。小改沿用上述循环，自动选档时高风险改动仍走 Rigorous。先保存设计再开发走快速开发。

- 先查源码、契约和已答内容。行为、权限、数据去留或范围需用户决定时，在发现时立即提问，说明影响和选项。同批异步问清已知疑点。等待答复期间继续独立的实现和测试。沉默和预选不算同意。全受阻则报告进度和阻塞点。
- 更正按 ID 更新相关实现与测试。[迟到答复](../software-development-framework/references/intake.md#更正对象与答复)先核对提问时的修订，保留其余确认项，直接续办，无需用户再发 `/dev`。风险或已批契约改变时补审。按全部生效答复独立验收，未决项不得报为完成。

## 开发中检索知识库

协调者开工或续办按[阶段检索](../software-development-framework/references/design-experience.md#训练提示)查一次 `recall dev`，Quick 加 `--brief`。同查相关项目说法。`--seen 编号@修订` 跳过仍可见的有效摘要。`knowledge` 找复用点，`case_prompts` 提醒边界，核实源码和契约。

换模块或新遇故障、瓶颈，缺线索才[增量查](../software-development-framework/references/knowledge.md#开发中增量检索)路径、符号、`recall debug`、`recall test` 或 `recall performance`。`no-save` 或禁读历史用 `recall dev --cases-only`。禁用全部经验、咨询或仅预估跳过。独立开发、隐藏测试、评审、验收、评测不读写历史，只交当前事实、契约和公开用例。

## 确定本次模式

核对仓库、项目指令、分支、基线及已有改动。[地图](../software-development-framework/references/project-context.md) `context --stage dev --task` 查调用链，核实源码与断言，失败手查。允许保存加 `--index`，只读用 `--no-save`。按[预估分工](../software-development-framework/references/engineering-team.md#按预计用量安排-agent)，仅问预估时只读。

- Quick 限上述小改，保留交接、针对性检查和独立复核。
- [Standard](../software-development-framework/references/delivery.md) 处理普通功能和影响未明的任务。简述需求、复用、失败和验收。开发、独立需求审查、最终验收各用不同会话。
- [Rigorous](../software-development-framework/references/rigorous.md) 用于核心业务、权限、数据库、并发、大规模重构和高耦合联动。完整设计独立语法与逻辑双审后封存，开发前固定隐藏测试。公开与隐藏测试用同一快照，再独立审查需求和源码并另行验收。

`/dev quick`、`/dev standard`、`/dev rigorous` 首参数按完整单词匹配，忽略大小写。显式命令或自然语言指定仅本次生效。引用、示例和文件名不切档。范围扩大时自动升档补前置，手动档保留并说明和验证额外风险。各档保留用户指定与项目必检项。

## 实施与核验

多入口或跨产物变更先核对[实际操作与保留项](../software-development-framework/references/lifecycle.md#把更正落到具体操作)。优先打通一条可操作的完整路径，验证关键结果、失败恢复和相邻入口，再扩到其余已授权路径。对同一命令覆盖多项的开发自测可[按断言分项记录](../software-development-framework/references/progress.md)。仅演示、模拟或单环境成功时明确证据边界。

1. 旧稿先查[需求编号](../software-development-framework/references/intake.md#旧稿需求编号)。按有效 ID 和小节定位真实入口、旧调用方和断言。与已批契约冲突时只退回相关小节重审交接。分批说明余项。
2. 按[方案取舍](../software-development-framework/references/quality.md#方案取舍)复用实现，减少状态和重复工作。界面按[职责查重](../software-development-framework/references/design-ui.md#页面职责查重)和[取舍](../software-development-framework/references/design-ui.md#界面取舍)保护共享流程、彩蛋和必要入口。仅实际开发且明确借鉴 App 时按[参考规则](../software-development-framework/references/design-ui.md#开发时参考现有应用)查图。
3. [按影响自测](../software-development-framework/references/dev-evidence.md#按影响筛选自测)，先必检与直接变化，再测受影响调用方。用例 ID 关联实测结果，保留获批断言。失败或范围不明就扩大检查。
4. 只读所需小节。仅同任务、同权限、材料与依赖未变时复用证据，冲突或缺失补读。长输出先看计数、失败和警告。允许保存且已有 JUnit 验收时用 [`--brief-dir`](../software-development-framework/references/dev-evidence.md#可执行验收)，原证据交脚本。节省 Token 不降档、不减功能、检索或验收。
5. 据真实差异和[本轮证据](../software-development-framework/references/dev-evidence.md)交[独立验收](../verify/SKILL.md)。报告实现与复用位置、质量变化、通过数、失败与未跑原因。构建不代替行为验证，缺独立证据只报自测。

## 开发收尾

各档验证后，协调者按[项目知识库](../software-development-framework/references/knowledge.md)索引重要且已核实的新结论，复用已有编号，不等提交。只读、`no-save`、禁用记忆或无新证据时跳过。
