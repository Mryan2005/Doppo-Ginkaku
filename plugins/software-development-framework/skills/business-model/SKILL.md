---
name: business-model
description: "Doppo-Ginkaku /business-model 业务建模。按业务目标梳理参与者、职责交接、业务对象、规则和例外。从项目反推现状，或梳理拟议流程。"
---

# 业务建模

`/business-model`、`$business-model` 回答谁为谁办什么事、按什么规则流转、怎样结束。以业务结果划分流程，跨页面、部门或系统仍可属于同一流程。只问某个角色或环节就聚焦该处。

1. 先沿用或补清[产品定义](../product/SKILL.md)中的用途、使用者与边界，再区分实际流程和拟议目标。外部交接要保留，不能把对方职责算成本系统功能。按[索引](../software-development-framework/references/requirement-drafts.md#按需找稿)查已有流程，沿用业务术语与编号。新项目从用户场景起步，缺少实现不虚构现状。反推已有项目用[静态取证](../init/references/as-built.md#反推业务建模)，只读关联源码、文档、已确认设计、地图标注与测试。
2. 从触发事件追到可观察结果。写出参与者及责任、业务对象与归属、关键状态前后变化、交接条件、规则和例外。遇到撤回、失败或重复操作，核实结果以及哪些状态必须保留。每条关键判断标明可定位依据，冲突并列。分清已见事实、拟议目标和待确认项。
3. 按流程给出[Markdown](../software-development-framework/references/planning.md#文档格式)，需要图示用 Mermaid。一个流程一个稳定编号，如 `B001`，多条需求可引用同一流程。只列已有的关联需求。按事实标注范围缺口，禁止用函数列表代替业务过程，也不把猜测转成确认需求。

默认在对话交付。`no-save`、仅检查时不建档、不写文件、不执行项目。只做建模不启动配置、需求确认、详细设计或实现。初始化反推由 [`/init`](../init/SKILL.md) 统一送审、保存和索引。

明确要求单独保存时，沿用项目的业务文档约定，保护人工内容。没有约定就沿用当前任务，确无任务才[创建一次空清单](../software-development-framework/references/intake.md#本地记录入口)。每条流程单独保存到 `docs/requirements/<任务UUID>/B001/business.md` 这样的路径，按[保存与修订](../software-development-framework/references/requirement-drafts.md#保存与修订)更新索引并回读。未分析需求时不预编 R 编号。

用户要求继续做[需求分析](../wish/SKILL.md)时，按所选流程交接编号、来源、规则与待定项。目标变化只复查受影响的流程与关联需求。要系统对象、状态机、接口或代码骨架走[分析与设计](../design/SKILL.md)。
