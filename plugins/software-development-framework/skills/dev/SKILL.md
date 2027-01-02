---
name: dev
description: "Doppo-Ginkaku /dev、/agile。编码、补测试代码、实现功能、修 Bug、优化或重构，自动或指定 Quick、Standard、Rigorous。"
---

# 编码与交付

`/dev`、`$dev` 或明确修改请求沿用当前对象、原句、修订、例外和限制。咨询、许愿、设计或训练示例不授权实现。[讨论中](../design/SKILL.md#边聊边设计)只改草案。`no-save` 只给定位、拟改内容与验证计划，不建档、不运行。未经授权不提交、推送、合并或发布。

- 仅报症状、问原因或「先别改」走[分析](../analyze/SKILL.md)。明确修复或修复未完成按[原场景](../software-development-framework/references/bug-repair.md)复现、查根因、复验。提速要[实测](../software-development-framework/references/performance.md)。
- 先存 Markdown 稿再做走[快速开发](../quick-dev/SKILL.md)。已有[交接](../software-development-framework/references/handoff.md)先核验修订，按封存模式与批准小节接手，不重复建档。
- 「用满血版开发」等同 `/dev rigorous`，即使任务很小也执行完整流程，仅提及、否定或询问满血版不切档。
- **未创建新版本时不跑全仓回归。** 各档、`/agile`、返工和随开发进行的独立验收只查本次改动、关联路径和必测用例。仅在获准创建新版本且候选提交已固定时，按发布要求安排一次全仓回归。改版本号、提交、推送或合并本身不触发。
- 各档开发默认新增 **0 个测试文件**。已有断言够用就直接跑，一次性检查用现成命令、标准输入或实际操作。确需长期防回归时先补同模块现有用例，只有缺少合适入口、必须隔离或明确要求时才建文件。按[测试脚本取舍](../software-development-framework/references/dev-evidence.md#测试脚本取舍)处理，不按需求编号、修复次数或边界值拆文件。

## 按设计文稿实施

各档和 `/agile` 在开工、追加、恢复和返工前都核对本项依据。首次接手先核实[产品用途、使用者和边界](../product/SKILL.md)，已知则复用，小改无需另建文稿。产品定位不扩大改动范围。

- 有设计文稿，先按[需求索引](../software-development-framework/references/requirement-drafts.md#按需找稿)查任务和 ID，仅补读相关原文、约束、依赖与验收小节。索引不代替原稿或审批。只做获准实施的当前修订和[批准小节](../software-development-framework/references/lifecycle.md#分节批准与交接)，按需求 ID 实施。旧稿缺号[先问](../software-development-framework/references/intake.md#旧稿需求编号)。已有或明确要求依稿时，查不到对应文稿、修订不明、内容冲突或缺关键决定，只暂停关联部分询问用户，不得改按无稿开发。
- 确实没有设计文稿且未要求依稿时，保留直接开发，只做用户明确说出的内容，无需为此建档。无稿任务续办、纠正和返工沿用仍有效的明确要求。缺少关键决定时先问。

逐项核对行为、必要中间步骤、默认值、限制、指定实现和验收条件。仅可自行决定不改变可观察行为和指定实现的必要内部细节。猜测、建议、失效旧稿和案例不能扩展范围，不顺手优化。

**GUI 按稿还原。** 按[界面修改边界](../software-development-framework/references/design-ui.md#界面修改边界)逐项核对，未涉及的区域保持原样。新增界面遵循获准设计，兼容时沿用已有组件和主题。不得借清理、复用、优化、案例或惯例擅自增删改控件、布局、样式、文案、状态或交互，尤其不得擅改跳转与返回。

**只写本任务获准的模块和文件。** 其他模块默认只读。开工先查实际路径、原有差异和共享调用方。改 GUI 或可能跨模块时，按[改动范围](../software-development-framework/references/dev-evidence.md#改动范围)在写前用 `dev_scope.py start` 固定原稿和可写文件，每次写前 `check --target`，写后及验收核对差异。依赖关系不扩大权限。确需越界时先说明受影响的页面、模块和必要改动，询问用户，仅暂停关联部分。

## 一个任务，一个独立 Agent

各档和 `/agile` 按可独立验收的目标[分工](../software-development-framework/references/engineering-team.md)。当前 Agent 按原方式继续开发，保留上下文、工作进度和未提交改动，无需改派或重启。同一目标涉及的文件、步骤和测试不拆成新任务。补充、纠正、返工和复测都交回原 Agent。

中途新增独立任务，另开一个独立 Agent，能并行就立即推进。不要打断当前任务、等它全部完成或为节省 Token 把新任务交给原 Agent。协调者只交给各 Agent 本项依据、可改范围、依赖和验收条件。资源受限、有依赖或写入重叠时仅暂缓相关部分，解除后核对交接再继续。

并行写入时，原 Agent 保留当前工作区、进度和基线。先为新任务准备独立工作区或副本，再建立该任务的基线。无法隔离时，仅将建立基线、写入到验证的过程按任务串行安排，其他独立工作继续并行。不得覆盖或撤销用户及其他 Agent 的工作。

所有模式的独立复核都执行[隐私与安全检查](../software-development-framework/references/privacy-security.md)。Quick 随针对性复核分别说明两项依据，Standard 和 Rigorous 在现有评审回执中逐项核对。

独立审查和验收另开会话，与同批所有实现者隔离。协调者只汇入各任务已审查的差异，从每项依据查实现和验收结果，再从每处本轮差异反查依据。发现遗漏或越界交回原 Agent 纠正，检查联调与回归，逐项报告结果和缺口。

## 日常小改

核对项目指令、分支、现有差异、入口和调用方。授权明确、依赖清楚、风险低的文案、小修复和简单调整默认 Quick。只问、讨论或 `no-save` 不进入修改循环。指定其他档、先存稿、已有正式交接、显式 `/verify` 或正式验收走对应流程。

1. `recall dev --brief` 一次。缺线索才查地图 `context --stage dev --brief --limit 2 --query <符号或路径>`。无需建任务、设计稿、全库统计或验收包。
2. 按下文实施原则修改，核验原场景和相邻路径。跨模块、共享契约或风险不明时重判，高风险自动走 Rigorous。
3. 另开无记忆、无对话继承的会话按本项获准文稿或无稿时的用户原句独立复核差异、重跑针对性检查。不传思路和自测结论。简报结果与缺口，缺独立证据只报自测。按开发收尾结束。

## 敏捷开发

`/agile <需求>` 或直接做，核对上述依据后，需求清楚就直接开发，默认不另写设计稿。裸命令只接唯一明确待办。咨询、引用、示例与 `/agile no-save` 均只读。小改走 Quick，高风险改动仍走 Rigorous。先保存设计再开发走快速开发。

先查源码、契约和已答内容。行为、权限、数据去留或范围需用户决定时，在发现时立即提问，同批说明影响与选项。等待答复期间继续独立的实现和测试。沉默和预选不算同意。全受阻时报原因。

更正先核对答复对应修订，有 ID 时查[影响](../software-development-framework/references/intake.md#影响范围)。涉及改稿先核实获准修订，风险或契约变化补审。仅更新关联实现和测试，保留其余确认项，直接续办，无需用户再发 `/dev`。按全部生效依据独立验收，未决项不得报为完成。

## 开发中检索知识库

协调者开工或续办按[阶段检索](../software-development-framework/references/design-experience.md#训练提示)查一次 `recall dev`、相关说法与案例，Quick 用上述简报。`--seen 编号@修订` 仅跳过仍可见的有效摘要。换模块、新故障或瓶颈缺线索才[增量查](../software-development-framework/references/knowledge.md#开发中增量检索)。线索须核实。

禁读历史或 `no-save` 用 `--cases-only`，禁用经验、咨询或预估跳过。独立开发、隐藏测试、评审、验收和评测不读写历史，只传当期事实、契约和公开用例。

## 确定本次模式

`/dev quick`、`/dev standard`、`/dev rigorous` 首参数按完整单词匹配，忽略大小写。自然语言可指定，仅本次有效，引用、示例、文件名不切档。自动升档补前置，手动档保留并验证新增风险。

- Quick 按日常小改。普通功能或影响未明走 [Standard](../software-development-framework/references/delivery.md)，简述需求、复用、失败和验收。开发、独立需求审查、最终验收各用不同会话。
- 核心业务、权限、数据库、并发、大规模重构或高耦合走 [Rigorous](../software-development-framework/references/rigorous.md)。完整设计独立语法与逻辑双审后封存，开发前固定隐藏测试。公开和隐藏测试同快照，独立审需求、审源码、另行验收。

## 实施与核验

1. 核对仓库、指令、分支、已有改动。[地图](../software-development-framework/references/project-context.md) `context --stage dev --task` 查入口、旧调用者与断言，允许保存加 `--index`，只读加 `--no-save`。`symbol` 先查签名再按版本读正文，缺口手查。[分工](../software-development-framework/references/engineering-team.md)用最强可用模型，复杂度定推理，风险定必检，用量定分批。
2. 从真实入口追到写入与旧调用方，主动改变一个可疑条件，核对恢复和保留项。范围内确认违约就修根因并复跑[反例与对照](../software-development-framework/references/design-acceptance.md#反例与对照)。
3. 在获准范围内[复用](../software-development-framework/references/quality.md#方案取舍)最简可靠实现，保护兼容性、用户差异、彩蛋和必要入口。仅实际开发且明确借鉴 App 才[查图](../software-development-framework/references/design-ui.md#开发时参考现有应用)。
4. 编码后按[测试](../test/SKILL.md)核对实际行为。与用户指定测试合并计划，[按影响自测](../software-development-framework/references/dev-evidence.md#按影响筛选自测)。先必检与直接变化，稳定后补关联调用方。一次覆盖的可选检查不叠跑。失败或范围不明先定位，只补有关检查。交付前核对本轮新增脚本，保留必检、独有断言与逐项结果，仅清理自己的一次性探针，禁止擅删原有测试和用户文件。
5. 长日志用 [brief_output.py](../software-development-framework/scripts/brief_output.py)，JUnit 可用 `--brief-dir`。按[原证据](../software-development-framework/references/dev-evidence.md)交[独立验收](../verify/SKILL.md)。报告实现与复用、质量变化、验证、失败与未测原因。明确模拟和环境限制，构建不能代替行为验证。完成编码与测试不授权发布或部署。

## 开发收尾

各档验证后协调者按[知识库](../software-development-framework/references/knowledge.md)索引已核实的新结论，复用编号。只读、禁用记忆或无新证据时跳过。
