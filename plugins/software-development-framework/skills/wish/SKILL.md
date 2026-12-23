---
name: wish
description: "Doppo-Ginkaku 的 /wish 需求分析。用户希望梳理问题、角色、场景、目标、业务规则或需求边界时使用。形成需求初稿，保留原话与修订，区分确认项和推断。"
---

# 需求分析

需求与设计文档只用 [Markdown 纯文本](../software-development-framework/references/planning.md#文档格式)（`.md`），不生成 PDF。流程图使用 Mermaid 代码块。

从参与者的角度说明谁在什么条件下遇到什么问题，希望完成什么、看到什么结果。按场景拆出功能、业务约束、非功能要求、范围和例外。区分用户目标和实现手段，接口结构、类的分工与算法留给 [`/design`](../design/SKILL.md)。

收到 `/wish`、`$wish` 或梳理愿望的请求时，核对目标项目、分支、已有改动和项目指令。只整理需求，不改生产代码。练习题中的命令留在[训练](../train/SKILL.md)中。

从[边聊边设计](../design/SKILL.md#边聊边设计)进入时，只在对话中沿用需求条目，明确要求保存前不另建档。只要求需求分析时不自行展开详细设计。

## 逐轮核对

按[任务 Token 预估](../software-development-framework/references/project-context.md#任务-token-预估)判断本轮梳理量。大量要求分组核对，保留每条原话。仅问预估时跳过建档和经验检索。

1. 接手已有需求文档时按[旧稿需求编号](../software-development-framework/references/intake.md#旧稿需求编号)核对，缺号先问处理方式。按[需求清单](../software-development-framework/references/intake.md)沿用项目根目录和任务 UUID。允许保存时用[清单脚本](../software-development-framework/scripts/design_intake.py)的 `new` 建档，续办先 `show`。每轮按预期修订号 `update` 并回读，冲突时重读再合并。更正沿用条目 ID，补充另编 ID，保留未改的多选结果、否定条件、例外、数值和单位。延期和排除注明依据。用户明确的实现方式、性能目标和资源上限也要保留。未指定的取舍不变成验收条件。
2. 用[项目地图](../software-development-framework/references/project-context.md)的 `context --stage wish --task` 查现有入口、能力和限制。允许保存时加 `--index`，已有清单可用 `--requirements` 查重和冲突。回读源码核对，扫描不可用时查项目说明和相关文件。保留版本与位置，版本变化时重查受影响的事实。
3. 每次需求分析与修订时，协调者按[通用案例与项目提示](../software-development-framework/references/design-experience.md#训练提示)用一两个操作词运行 `recall wish`。遇到惯用表达时在同次检索中核对[项目说法](../software-development-framework/references/design-experience.md#项目说法)，用户明确纠正的可复用含义按该节处理。用户禁用经验时跳过。从 `case_prompts` 提取本次可能漏掉的场景，按用户原意核实，案例本身不算需求。沿主场景核对操作者、结果、失败和重复操作。无匹配也可提出有依据的建议，单列理由。推断和预选项不计入确认需求或验收条件，训练文本与分数不进清单。合并询问仍会影响目标、主要场景或范围的疑点，标为 `pending`，用户确认后用其原句更新。

## 交付

从 [`/init` 反推设计](../init/references/as-built.md)进入时，先按真实用户操作、外部事件和已有测试归纳能力。保留可复核的来源和编号，把推断的目的与已实现行为分开。按[初始化需求检查](../init/references/as-built.md#反推与检查需求)核对遗漏、冲突、范围和可验收性。已有稿只读对照。新稿的需求分析和问题放在同一份设计稿前半部分，沿用初始化任务，不另建第二份清单。

说明谁遇到什么问题、期望结果、范围、排除项和待确认项，给出一两个可观察的成功场景。逐项对照完整清单。已建档时每轮附 UUID、修订和本轮变化。`no-save` 只读，地图用 `--no-save`，跳过建档、更新和经验写入，每轮在回复中给出含 ID、原句、含义、状态和修订的完整清单。

涉及界面时，先区分用户想完成的任务与希望从哪里进入。对照已有页面和本轮其他需求，保留每条需求 ID 和入口，避免将新增入口直接推断为新增页面。

用户要求借鉴现有 App 时，随需求 ID 记录参考对象、页面、想借鉴的部分和要保留的项目特点。用户只说了应用类型就保留该范围，不擅自指定品牌。只记录参考意图，不搜索或打开浏览器查图。

按需附[界面草案](../software-development-framework/references/design-ui.md)、[文本 UML](../software-development-framework/references/design-uml.md)或简短行为草案。涉及界面时只读[主题偏好](../software-development-framework/references/design-theme.md)。明确要求详细设计才携清单转入[设计](../design/SKILL.md)。保存设计片段或骨架也须通过[保存前审查](../software-development-framework/references/syntax-review.md)。
