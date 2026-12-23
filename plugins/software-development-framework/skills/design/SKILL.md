---
name: design
description: "Doppo-Ginkaku 的 /design 建模、详细设计和 /design review。从需求分析建立用例、领域对象、交互和状态模型，细化接口、行为、源码骨架和验收。"
---

# 建模、详细设计与评审

需求与设计文档只用 [Markdown 纯文本](../software-development-framework/references/planning.md#文档格式)（`.md`），不生成 PDF。流程图使用 Mermaid 代码块。

从 [`/wish` 的需求分析](../wish/SKILL.md)和需求 ID 出发，先建立系统边界和模型，再细化实现。按需求选择用例、领域对象及关系、对象生命周期、状态转换、调用顺序与数据流。用文本列清职责、约束和失败后的状态。涉及角色和用例时使用[文本 UML](../software-development-framework/references/design-uml.md)，不强制画图。

`/design`、`$design` 按[设计流程](../software-development-framework/references/planning.md)起草或修订方案。先核对仓库、分支、已有改动和项目指令。每轮沿用[愿望](../wish/SKILL.md)的项目根目录与任务 UUID，读取最新[需求清单](../software-development-framework/references/intake.md)。接手已有需求文档时按[旧稿需求编号](../software-development-framework/references/intake.md#旧稿需求编号)核对，缺号先问处理方式。直接进入设计时从当前请求整理清单。按 ID 修正，新增要求另列，保留全部选择、限制与例外。推断单列，依据不足只暂停受影响的小节。

仅问预估时只读，不建档或起草。仅评审时直接进入下方评审步骤，不执行起草、建档或写入。

用户同时要求把设计写入文稿并直接开发时，由[快速开发](../quick-dev/SKILL.md)协调。设计者交付候审文稿、清单和证据，协调者核验、保存并交接。仅设计或评审时不自动进入开发。

## 边聊边设计

用户直接描述想法或沿用上轮方案时，无需命令。默认在对话中维护同一份草案，沿用只读约束，不建档、不写文件、不改代码。用户明确要求的完整设计、评审或开发仍按各自流程处理。

1. 从用户最具体的一句话开始。目标不清时按[需求分析](../wish/SKILL.md)梳理谁要做什么、怎样算完成。已有场景就先给一段可讨论的流程、状态变化或页面草图，不要求先填完整需求。只问本轮最影响方案的一个问题，信息够用就直接推进。
2. 区分用户已定、建议和待定。沿用需求 ID、原话、例外、数值、参考对象和未变条件。更正替换对应决定，撤回时恢复此前仍有效的选择，新增目标另编 ID。同步更新相关页面、接口、数据和验收预期。选项比较只说明影响，未选中的方案不并入草案。
3. 每轮直接展示改后的相关片段和影响，避免重发全文。用户要「看看现在的完整方案」时合并全部有效决定，列出未决项。上下文缺失时先核对可用记录，不能凭空补齐。换项目不继承草案。
4. 「可以」「继续」只承接当前讨论，不视为批准或实施授权。「整理一下」默认在回复中给完整稿。「保存设计」按下文起草、双审和回读，不自动开发。「开始实现」携最新需求和未决项交给[开发](../dev/SKILL.md)，明确先存稿再做时走[快速开发](../quick-dev/SKILL.md)。原有 `no-save` 限制未解除时仍只读。

## 起草

从 [`/init` 反推设计](../init/references/as-built.md)进入时，在需求分析下继续写同一份设计稿。把实际入口、已存在的类和方法、表与测试映射到模型，按真实分支还原行为伪代码和骨架。已知缺陷写明实际行为与影响，未确认的改进单列，不能把理想行为写成现状。

按[任务 Token 预估](../software-development-framework/references/project-context.md#任务-token-预估)计入用户要求的伪代码、骨架及评审。More Token 按小节展开，汇总时核对共享契约和全部需求。

1. 按[项目地图](../software-development-framework/references/project-context.md)复核愿望版本，用 `context --stage design --task` 定位入口、调用方、状态、副作用和回归测试，允许保存时加 `--index`。回读源码，缺地图时手查。每次起草和修订时，设计者按[通用案例与项目提示](../software-development-framework/references/design-experience.md#训练提示)用 `recall design` 查取舍。遇到惯用表达时在同次检索中核对[项目说法](../software-development-framework/references/design-experience.md#项目说法)，用户明确纠正的可复用含义按该节处理。将相关 `case_prompts` 转为状态、边界和失败路径检查，以本轮契约为准。按[方案取舍](../software-development-framework/references/quality.md#方案取舍)比较复用、抽取和分开实现。推演有依据的规则变更会改哪些位置，减少联动修改。对容易出错的路径写出触发条件、保护措施和可判错的验收用例。
   涉及界面时先做[页面职责查重](../software-development-framework/references/design-ui.md#页面职责查重)，跨小节核对已有与拟建页面。按[界面取舍](../software-development-framework/references/design-ui.md#界面取舍)保留彩蛋及其隐藏入口，从草案剔除多余控件、菜单层级与步骤，修正易误操作的交互。在候审材料中保留入口、主流程及复用或分设的依据。
   有界面参考要求时，按需求 ID 把参考对象、页面、借鉴点和排除项写入对应设计小节，交给 `/dev`。直接进入设计时从用户原话提取。此阶段不搜索或打开浏览器查图，不把未核实的界面细节写成验收条件。
   仅当本次设计稿涉及目标产品中 AI 智能体的设计时，起草和评审才按[智能体输入设计](../software-development-framework/references/design-ai-agent.md)核对发给模型的内容、必留提示词和截断规则。其他设计跳过，不加占位章节。
2. 概念讨论或小修可简述。详细设计用唯一小节标识关联确认需求 ID、生产入口和改动位置。写[行为伪代码](../software-development-framework/references/design-pseudocode.md)、目标语言骨架和[验收用例](../software-development-framework/references/design-acceptance.md)，测试骨架沿用用例标识。覆盖成功、拒绝、异常恢复及旧调用方。按需补[界面](../software-development-framework/references/design-ui.md)与[主题](../software-development-framework/references/design-theme.md)、[文本 UML](../software-development-framework/references/design-uml.md)、[SQL](../software-development-framework/references/design-sql.md)或[P/V 与并发](../software-development-framework/references/design-semaphore.md)。项目指定原型目录时在审查通过后写入骨架，否则在设计稿内展示。`no-save` 只在回复中展示两份产物。将地图的 `project_context` 和核实的契约摘录放入候审包。

## 评审与保存

`/design review` 只看本轮候审材料，不读写经验，不擅改原稿。界面评审按用户任务跨页面核对重复流程和分设理由。按最新清单逐项检查覆盖、复用、骨架与断言，沿失败和重试路径找反例，按需求 ID 和语句报告影响。

按[独立审查](../software-development-framework/references/syntax-review.md)使用[共用脚本](../software-development-framework/scripts)。`no-save` 不落盘，地图用 `--no-save`，仅经标准输入静态检查语法与覆盖，在回复中给出清单和草稿。详细稿使用 `review_design_logic.py --check-coverage --require-behavior --require-tests -`。

保存前由两位独立审查员分别用 `review_design_syntax.py` 和 `review_design_logic.py` 审查同一修订，均通过且 `verify_design_receipts.py` 核验成功才写入并回读。修改后重审，受阻保留旧版并列出缺口。设计通过不代表行为验收通过。仅获实施授权时由协调者按[交接流程](../software-development-framework/references/handoff.md)封存并交给独立[开发者](../dev/SKILL.md)。
