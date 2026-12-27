---
name: design
description: "Doppo-Ginkaku 的 /design 建模与详细设计。按需求推演状态和交互，细化接口、伪代码、源码骨架和验收。支持边聊边设计及只读 /design review。"
---

# 建模、详细设计与评审

更改已有决定时按[影响范围](../software-development-framework/references/intake.md#影响范围)从原需求追到状态、设计小节、调用方和断言，保留独立决定。需要分节交接时遵循[分节批准与交接](../software-development-framework/references/lifecycle.md#分节批准与交接)，整单交付仍核对完整依赖。

`/design`、`$design` 沿用[需求分析](../wish/SKILL.md)或从本轮请求提取需求，无需重走 `/wish`。核对项目、分支、已有改动和指令。仅问预估时只读。仅评审时直接进入下方评审步骤，不执行起草、建档或写入。要求先存稿再开发时交给[快速开发](../quick-dev/SKILL.md)协调。

## 边聊边设计

默认在对话中维护同一份草案，不建档、不写文件、不改代码。完整设计、评审或开发按用户指定的阶段处理。

1. 先看当前入口、上下文和既有设计。沿[本轮指向](../software-development-framework/references/lifecycle.md#把更正落到具体操作)从用户实际起点走到结果。已有对象能直接带入时省去重复选择。分歧较大先展示最有判别力的一段流程、状态或草图，目标不清才问关键决定。
2. 沿用需求 ID、原话、例外、数值和参考对象。更正只替换对应决定，撤回时恢复仍有效的选择，新增目标另编 ID。未选中的方案不并入草案。同步核对受影响的页面、接口、数据和验收。
3. 每轮展示改后的片段与影响，核对一条最容易误改的相邻路径。只借鉴参考图中被指定的部分，保留已排除项。要完整方案时合并全部有效决定，分列建议和未决项。依据缺失先回查。换项目不沿用草案。
4. 「可以」「继续」只承接讨论，不视为批准或实施授权。「整理一下」在回复中给完整稿。「保存设计」走起草、双审和回读。「开始实现」携最新需求和未决项转[开发](../dev/SKILL.md)。原有 `no-save` 未解除时仍只读。

## 起草

沿用项目根与任务 UUID 的最新[需求清单](../software-development-framework/references/intake.md)，旧稿缺号先问。有可信上版用 `show TASK --since REV` 查改动，按 ID 核实旧规则、调用方和断言。原文相同仍核对修订。缺证只暂停相关决定。按[用量](../software-development-framework/references/project-context.md#任务-token-预估)分节，交付前核对完整清单与共享契约。

1. 用[地图](../software-development-framework/references/project-context.md) `context --stage design --task` 复核入口和测试，允许保存加 `--index`，只读用 `--no-save`。回读源码，缺地图手查。每轮按[阶段检索](../software-development-framework/references/design-experience.md#训练提示)用 `recall design` 查案例和项目说法，只读加 `--cases-only`。从线索找反例，以当前契约为准。
2. 明确系统边界、角色、对象关系、生命周期与状态归属。沿入口推演判断、写入、失败保留、重试防重及最终结果。Bug 用同一输入对照现状和目标，区分实证与假设。难逆转或有分歧时，用同一反例比较最简可行方案与替代方案，说明改选条件。沿真实调用方[比较复用与分设](../software-development-framework/references/quality.md#方案取舍)，优先让同一规则只改一处。
3. 概念稿可简述。详细稿按[设计小节](../software-development-framework/references/planning.md#设计小节)把确认 ID、生产入口、行为伪代码、目标语言骨架和[验收用例](../software-development-framework/references/design-acceptance.md)连起来。测试骨架沿用用例 ID。双向核对需求和用例，覆盖例外、禁止副作用和旧调用方。候审包附 `project_context` 和契约依据。

文稿只用 [Markdown 纯文本](../software-development-framework/references/planning.md#文档格式)，流程图用 Mermaid。按需读[行为伪代码](../software-development-framework/references/design-pseudocode.md)及设计小节中对应的文本 UML、SQL、P/V、界面和主题语法。涉及界面时[按任务查重](../software-development-framework/references/design-ui.md#页面职责查重)，按[界面取舍](../software-development-framework/references/design-ui.md#界面取舍)保留彩蛋和必要入口，核对跨页状态、风格和返回路径。按 ID 传递 App 参考对象、页面、借鉴点和排除项，不查图，不以未核实细节验收。仅设计目标产品里的智能体时核对[模型输入与截断](../software-development-framework/references/design-ai-agent.md)。

从 [`/init` 反推](../init/references/as-built.md)时在同一稿继续写实际入口、分支、类、表和测试。已知缺陷写现状与影响，改进另列。

## 评审与保存

`/design review` 只看当期候审材料，不读写经验。沿原句、设计、骨架和断言查差异，用反例检查边界、恢复、共享流程和复用，按 ID、语句及影响报告。

- `no-save` 仅在回复展示清单、草稿和骨架。按[独立审查](../software-development-framework/references/syntax-review.md)经标准输入静态检查，详细稿用 `review_design_logic.py --check-coverage --require-behavior --require-tests -`。静态检查不代替双审。
- 保存前两位独立审查员分别用 `review_design_syntax.py` 和 `review_design_logic.py` 审同一修订，均通过且 `verify_design_receipts.py` 核验成功才写入并回读。骨架写到项目指定原型目录，未指定时随稿展示。修改重审，受阻保留旧稿。仅获实施授权时由协调者[封存交接](../software-development-framework/references/handoff.md)给独立开发者。
