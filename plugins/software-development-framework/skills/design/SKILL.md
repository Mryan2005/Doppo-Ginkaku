---
name: design
description: "Doppo-Ginkaku /design 分析与设计。分析已选需求、系统边界和影响，建立对象与状态模型，细化接口、伪代码、骨架和验收。支持对标、边聊边设计和只读评审。"
---

# 分析与设计

`/design`、`$design` 先建模，再做详细设计。按[产品定义](../product/SKILL.md)核对系统职责与外部交接，按 ID 沿用[需求分析与初步设计](../wish/SKILL.md)。可直接依据本轮明确要求和项目契约进入。已有模型只复核变化。核对项目、分支、差异和指令。仅问预估只读。仅评审时直接进入下方评审步骤，不执行起草、建档或写入。先存稿再开发交[快速开发](../quick-dev/SKILL.md)。

上传页面思维导图、设计各页显示什么和跳到哪里、或回传导图修改时，按[页面导图](../page-flow/SKILL.md)同步本轮设计。用户上传的导图转设计时默认将原图层级转成 Markdown，与跳转规则一起收入本稿，按下方流程双审保存。讨论、`no-save` 和评审仍只读。

直接对标或沿用需求中的对照时，先[展示差距并让用户选](../software-development-framework/references/reference-comparison.md)。复核已选项，无需重选。说明借鉴哪部分、改哪里、代价与验收。讨论可比较候选，正式设计只落实选定范围。

## 边聊边设计

对话中沿用同一草案，不建档、不写文件、不改代码。

1. 查入口、上下文与既有设计。按[本轮指向](../software-development-framework/references/lifecycle.md#把更正落到具体操作)从实际起点推到结果，不让用户重选已有对象。分歧大先展示关键流程、状态或草图，目标不清才问。
2. 沿用需求 ID、原话、例外、数值和参考对象。更正只替换对应决定，撤回恢复仍有效的选择，新目标另编号。未选中的方案不并入草案。只借鉴指定部分，保留排除项。
3. 每轮展示变化与影响，核对关联页面、接口、数据、验收和最易误改的相邻路径。缺依据先回查。完整稿合并全部有效决定，建议与未决项单列。换项目不沿用。
4. 「可以」「继续」只承接讨论，不视为批准或实施授权。「整理一下」在回复给全稿。「保存设计」走起草、双审和回读。「开始实现」带最新需求和未决项转[开发](../dev/SKILL.md)。`no-save` 未解除仍只读。

## 起草

从业务规则和已选需求分析系统须承担的职责、边界与约束，找出需要变更的协作点。保留业务流程编号与证据，按需求 ID 对应到模型、设计小节与可判错的用例。仅梳理人员分工和业务流转走[业务建模](../business-model/SKILL.md)，仅定位现有缺陷走[软件体检](../analyze/SKILL.md)。

只要模型时止于建模。按[概念稿](../software-development-framework/references/planning.md#设计小节)在对话给出模型和可验证场景，不建档、升版、覆盖 `design.md` 或补写实现。

先按[索引](../software-development-framework/references/requirement-drafts.md)查需求目录，读命中的 `wish.md`、`design.md` 和必要的关联小节。沿用原 ID 就地修订，只有需要独立展开的新设计才另建需求目录。仅设计变化时在送审前用 `revise-design TASK REV` 推进一次修订，只读和预览跳过。

核对项目根、任务 UUID、[清单](../software-development-framework/references/intake.md)与修订，旧稿缺号先问。可信上版仍在才用 `show TASK --since REV` 和 `impact TASK --since REV`。沿原句追到状态、小节、旧调用方与断言。保留独立决定，缺证仅暂停关联项。按[用量](../software-development-framework/references/project-context.md#任务-token-预估)分节，交付前核齐整单依赖与共享契约。

1. [地图](../software-development-framework/references/project-context.md) `context --stage design --task` 复核版本、入口与测试。可保存加 `--index`，只读加 `--no-save`。按符号读源码，缺口手查。每轮[检索](../software-development-framework/references/design-experience.md#训练提示) `recall design` 查案例和说法找反例，只读加 `--cases-only`。当前契约优先。
2. **建模**　按场景写参与者、用例、对象关系、交互顺序、状态归属与转换。推演成功和失败，标出不变量。初步方案与项目契约冲突时说明分歧，涉及用户取舍就回到对应需求。
3. **详细设计**　按真实调用方[比较复用与分设](../software-development-framework/references/quality.md#方案取舍)，明确接口输入输出、异常、副作用和改动顺序。有争议用同一反例比较备选，说明改选条件。Bug 用同一输入对照实证与目标，假设单列。按[设计小节](../software-development-framework/references/planning.md#设计小节)串起确认 ID、生产入口、[行为伪代码](../software-development-framework/references/design-pseudocode.md)、目标语言骨架和[用例](../software-development-framework/references/design-acceptance.md)。测试骨架沿用用例 ID。可达风险用 `counterexamples` 配对反例与正常对照，断言最终状态。双向核对需求、例外、禁止副作用和旧调用方。候审包附 `project_context` 与契约依据。

文稿限 Markdown 纯文本，流程图用 Mermaid。按需读文本 UML、SQL、P/V、界面和主题语法。仅目标产品含智能体设计时核对[模型输入与截断](../software-development-framework/references/design-ai-agent.md)。

界面按[修改边界](../software-development-framework/references/design-ui.md#界面修改边界)写明页面、控件、外观、可见状态与跳转依据。做[任务查重](../software-development-framework/references/design-ui.md#页面职责查重)，明确要求优化才做[取舍](../software-development-framework/references/design-ui.md#界面取舍)。保留未要求改变的入口、彩蛋、跨页状态与返回路径。按 ID 传 App、页面、借鉴与排除项，不另查图或据未核实细节验收。

[反推](../init/references/as-built.md)在对应需求的详细设计里记录实际入口、分支、类、表和测试。缺陷写现状与影响，改进另列。

## 评审与保存

评审时按角色和数据流执行[隐私与安全检查](../software-development-framework/references/privacy-security.md)，核对设计、骨架和验收条件。保存前由独立逻辑审查员给出两项结论。

`/design review` 只查当期候审材料，不读写经验。从原句核对初步方案与模型，再对照详细设计、骨架和断言，用反例查边界、恢复、共享流程与复用，按 ID、语句和影响报告。

- `no-save` 在回复展示所需内容。概念讨论只给方案，详细稿附清单、草稿与骨架。按[审查](../software-development-framework/references/syntax-review.md)从标准输入静态检查，详细稿用 `review_design_logic.py --check-coverage --require-behavior --require-tests -`。静态检查不代替双审。
- 保存前独立运行 `review_design_syntax.py` 和 `review_design_logic.py` 审同一修订，均通过且 `verify_design_receipts.py` 核验成功才写入并回读每条需求目录下的 `design.md`，同步索引。骨架进指定原型目录，未指定随稿展示。修改重审，受阻保留旧稿。仅获实施授权才按[批准范围](../software-development-framework/references/lifecycle.md#分节批准与交接)[封存交接](../software-development-framework/references/handoff.md)给独立开发者。
