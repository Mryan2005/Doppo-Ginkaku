---
name: dev
description: "Doppo-Ginkaku 的 /dev、/agile 开发与 Bug 修复。用户明确要求动手时，从需求或已审设计实现功能，复现故障、定位根因、修复并验证。支持自动选档和 Quick、Standard、Rigorous。"
---

# 开发与交付

`/dev`、`$dev` 和自然语言修改请求沿用最近明确的对象、原句、纠正及限制。先核实指代位置，仍有多个可改目标时只问要改哪处。咨询、许愿、设计或训练示例不授权实现。[讨论中的改动](../design/SKILL.md#边聊边设计)只更新草案。`no-save` 只读，给定位、拟改内容和验证计划，不建档、不运行项目。未经授权不提交、推送、合并或发布。

- 新报症状、只问原因或说「先别改」转[只读分析](../analyze/SKILL.md)。明确要求修复或同一修复尚未完成时沿用原场景，按[故障修复](../software-development-framework/references/bug-repair.md)从真实入口复现、定位第一次出错的位置，再用相同输入验证。用户限定某种情况时，先选最相近但不在范围内的输入，对照改前和改后的结果与副作用。各档都适用。
- 要求「快速开发」、`/quick-dev` 或先写文稿再做时走[快速开发](../quick-dev/SKILL.md)。已有正式交接先[核验修订](../software-development-framework/references/handoff.md)，按封存模式接手，不重复建档。设计文稿只用 Markdown 纯文本。
- 明确「用满血版开发」等同 `/dev rigorous`，即使任务很小也执行完整流程，仅提及、否定或询问满血版不切档。

## 日常小改

先看项目指令、现有差异、入口和调用方。明确授权、依赖清楚、风险低的文案、小修复和简单调整默认 Quick。只问、讨论或 `no-save` 不进入修改循环。指定其他档位、先存稿、已有正式交接、显式 `/verify` 或要求正式验收时跳到对应流程。

1. 复用下文 `recall dev --brief` 与已有定位，缺线索才查地图 `context --stage dev --brief --limit 2 --query <符号或路径>`。无需建任务、写设计稿、跑全库统计或制作验收包。
2. 保持兼容、用户改动与必检项。依下文实施原则改根因，针对原问题验证，失败沿反例修正。跨模块、共享契约变化或风险不明时重新判级，自动选档遇核心业务、权限、数据库、并发或大型重构自动走 Rigorous，手动档按下文处理。
3. 另开不继承记忆和对话的会话，按原请求独立复核差异和重跑针对性检查，不传实现思路或自测结论。简报修改、验证和缺口，缺独立证据只报自测。按开发收尾处理后结束。

## 敏捷开发

`/agile <需求>` 和明确要求直接实现时，需求清楚就直接开发，默认不另写设计稿。仅说命令时沿用唯一明确待办，否则只问要实现什么。用法咨询、引用、示例与 `/agile no-save` 均只读。小改走上述循环，高风险改动仍走 Rigorous。要求先保存设计再开发时走快速开发。

- 技术问题先查源码、契约和已有答复。行为、权限、数据去留或范围需要用户决定时，在发现时立即提问，说明影响和可选做法。合并已知疑点，优先异步询问。
- 等待答复期间继续独立的实现和测试。沉默或预选不算确认。全部受阻则保留进度说明阻塞点。
- 收到纠正后按需求 ID 找受影响的实现和测试，保留其余已确认条件，直接续办，无需用户再发 `/dev`。风险或已批契约改变时补齐检查。按全部有效答复独立验收，未决项不得报为完成。

## 开发中检索知识库

开工或续办时，协调者先按[阶段检索](../software-development-framework/references/design-experience.md#训练提示)查一次 `recall dev`，Quick 加 `--brief`。按需同查项目说法，用 `--seen 编号@修订` 跳过仍可见的同任务有效摘要。用 `knowledge` 定位复用点，`case_prompts` 提醒易漏边界，以当前源码和约定为准。

换模块、遇新故障或瓶颈时，缺线索再[增量查](../software-development-framework/references/knowledge.md#开发中增量检索)路径、符号、`recall debug`、`recall test` 或 `recall performance`，不逐次编辑重查。`no-save` 或禁读历史只用 `recall dev --cases-only`。禁用全部经验、咨询和仅预估跳过。独立开发、隐藏测试、评审、验收、评测均不读写历史，只交当前事实、契约和公开用例。

## 确定本次模式

核对仓库、项目指令、分支、基线及已有改动。用[项目地图](../software-development-framework/references/project-context.md) `context --stage dev --task` 定位调用链，核实相关源码和断言，失败手查。允许保存加 `--index`，只读用 `--no-save`。按任务[预估用量和分工](../software-development-framework/references/engineering-team.md#按预计用量安排-agent)，仅问预估时只读。

- **Quick** 限局部低风险、依赖明确的任务，针对性检查与独立复核，保留已有交接。
- **[Standard](../software-development-framework/references/delivery.md)** 用于其余普通功能或影响尚不明确的任务。简述需求、复用、失败行为与验收。开发、独立需求审查、最终验收各用不同会话。
- **[Rigorous](../software-development-framework/references/rigorous.md)** 用于核心业务、权限、数据库、并发控制、大规模重构和高耦合联动。完整设计经独立语法和逻辑双审封存，开发前固定隐藏测试。公开与隐藏测试使用同一快照，再独立审查需求和源码并另行验收。

`/dev quick`、`/dev standard`、`/dev rigorous` 的首参数按完整单词匹配，忽略大小写。命令或自然语言显式指定只对本任务生效。引用、文件名和示例不切档。自动模式影响扩大先升档补齐前置步骤。手动选档保留，说明额外风险并验证。各档保留项目硬性要求和用户指定检查。

## 实施与核验

1. 接手旧稿先核对[需求编号](../software-development-framework/references/intake.md#旧稿需求编号)。按当前确认项和小节找到真实入口、旧调用方与对应断言。仅实现有效范围。已批契约冲突退回相关小节，重新审查和交接。分批交付时明确剩余项。
2. 按[方案取舍](../software-development-framework/references/quality.md#方案取舍)复用现有实现，简化控制流与状态，减少重复查询、计算和分配。性能敏感路径先测基线，核对输出与副作用后同条件复测。界面按[页面职责查重](../software-development-framework/references/design-ui.md#页面职责查重)和[界面取舍](../software-development-framework/references/design-ui.md#界面取舍)保护共享流程、彩蛋与必要入口。仅实际开发且明确要求借鉴 App 时按[参考规则](../software-development-framework/references/design-ui.md#开发时参考现有应用)查图。
3. 按[影响筛选自测](../software-development-framework/references/dev-evidence.md#按影响筛选自测)，先测必检项和直接变化，再补受影响调用方。用例 ID 对应实际测试和观察，保留获批断言。失败或影响不明扩大检查。复用仅限同任务、同权限、材料与依赖未变的证据。缺失或冲突时补读。
4. 只加载当前步骤需要的小节。长输出先看计数、失败和警告，按需展开原文。允许保存且已有 JUnit 验收时用 [`--brief-dir`](../software-development-framework/references/dev-evidence.md#可执行验收)，原始证据直接交脚本。节省 Token 不降档，不减功能、检索或验收。
5. 对照真实差异和[本轮证据](../software-development-framework/references/dev-evidence.md)交[独立验收](../verify/SKILL.md)。报告实现位置、复用、质量变化、通过数、失败和未跑项及原因。构建成功不能替代行为验证，缺独立证据只报自测。

## 开发收尾

各档验证结束后，协调者按[项目知识库](../software-development-framework/references/knowledge.md)索引重要且已核实的新结论，复用已有编号，不等提交。只读、`no-save`、禁用记忆或无新证据时跳过。
