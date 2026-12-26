---
name: design
description: "Doppo-Ginkaku 的 /design 建模与详细设计。按需求推演状态和交互，细化接口、伪代码、源码骨架和验收。支持边聊边设计及只读 /design review。"
---

# 建模、详细设计与评审

`/design`、`$design` 从[需求分析](../wish/SKILL.md)进入。直接提出设计时从本轮请求提取需求，不要求重走 `/wish`。核对项目、分支、已有改动和指令。仅问预估时只读。仅评审时直接进入下方评审步骤，不执行起草、建档或写入。要求先存稿再开发时交给[快速开发](../quick-dev/SKILL.md)协调。

## 边聊边设计

默认在对话中维护同一份草案，不建档、不写文件、不改代码。完整设计、评审或开发按用户指定的阶段处理。

1. 从最具体的场景给出可讨论的流程、状态变化或页面草图。目标不清才追问最影响结果的决定，无需填表。
2. 沿用需求 ID、原话、例外、数值和参考对象。更正只替换对应决定，撤回时恢复仍有效的选择，新增目标另编 ID。未选中的方案不并入草案。同步核对受影响的页面、接口、数据和验收。
3. 每轮展示改后的片段与影响。要完整方案时合并全部有效决定，分列建议和未决项。依据缺失先回查，不凭空补齐。换项目不沿用草案。
4. 「可以」「继续」只承接讨论，不视为批准或实施授权。「整理一下」在回复中给完整稿。「保存设计」走起草、双审和回读。「开始实现」携最新需求和未决项转[开发](../dev/SKILL.md)。原有 `no-save` 未解除时仍只读。

## 起草

沿用项目根与任务 UUID 的最新[需求清单](../software-development-framework/references/intake.md)，旧稿缺号先问。已有可信上版可用 `show TASK --since REV` 找改动，按原 ID 追查旧规则、共享调用方和断言。新旧原文相同也要核对修订。缺少依据时只暂停相关决定。按[用量](../software-development-framework/references/project-context.md#任务-token-预估)分节，交付前核对完整清单与共享契约。

1. 用[地图](../software-development-framework/references/project-context.md) `context --stage design --task` 复核入口和测试，允许保存加 `--index`，只读用 `--no-save`。回读源码，缺地图手查。每轮按[阶段检索](../software-development-framework/references/design-experience.md#训练提示)用 `recall design` 查案例和项目说法，只读加 `--cases-only`。从线索找反例，以当前契约为准。
2. 先按场景划定系统边界，明确角色、对象关系、生命周期和谁维护状态。从入口推到可观察结果，说明在哪一步判断、何时写入、失败保留什么、重试会不会重复。修 Bug 时用同一输入对照现状和目标，区分已核实的分歧与假设。沿真实调用方[比较复用与分设](../software-development-framework/references/quality.md#方案取舍)，优先让同一规则只改一处。
3. 概念稿可简述。详细稿按[设计小节](../software-development-framework/references/planning.md#设计小节)把确认 ID、生产入口、行为伪代码、目标语言骨架和[验收用例](../software-development-framework/references/design-acceptance.md)连起来。测试骨架沿用用例 ID。正向检查每个需求能验，反向核对每个用例都有需求，尤其是例外、禁止副作用和旧调用方。候审包附 `project_context` 和契约依据。

文稿只用 [Markdown 纯文本](../software-development-framework/references/planning.md#文档格式)，流程图用 Mermaid。按需读[行为伪代码](../software-development-framework/references/design-pseudocode.md)及设计小节中对应的文本 UML、SQL、P/V、界面和主题语法。涉及界面时[按任务查重](../software-development-framework/references/design-ui.md#页面职责查重)，按[界面取舍](../software-development-framework/references/design-ui.md#界面取舍)保留彩蛋和必要入口，核对跨页状态、风格和返回路径。按 ID 传递 App 参考对象、页面、借鉴点和排除项，不查图，不以未核实细节验收。仅设计目标产品里的智能体时核对[模型输入与截断](../software-development-framework/references/design-ai-agent.md)。

从 [`/init` 反推](../init/references/as-built.md)时在同一稿继续写实际入口、分支、类、表和测试。已知缺陷写现状与影响，改进另列。

## 评审与保存

`/design review` 只看当期候审材料，不读写经验。沿原句、设计、骨架和断言查差异，用反例检查边界、恢复、共享流程和复用，按 ID、语句及影响报告。

- `no-save` 仅在回复展示清单、草稿和骨架。按[独立审查](../software-development-framework/references/syntax-review.md)经标准输入静态检查，详细稿用 `review_design_logic.py --check-coverage --require-behavior --require-tests -`。静态检查不代替双审。
- 保存前两位独立审查员分别用 `review_design_syntax.py` 和 `review_design_logic.py` 审同一修订，均通过且 `verify_design_receipts.py` 核验成功才写入并回读。骨架写到项目指定原型目录，未指定时随稿展示。修改重审，受阻保留旧稿。仅获实施授权时由协调者[封存交接](../software-development-framework/references/handoff.md)给独立开发者。
