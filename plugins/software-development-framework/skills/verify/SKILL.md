---
name: verify
description: "Doppo-Ginkaku 的 /verify 独立完成核验。用户要求按原始请求复查交付、重跑验收与关联回归或核对现有回执时使用。单独调用不改原项目。"
---

# 独立核验

仅运行已有用例、复测或查看测试结果走[测试](../test/SKILL.md)。独立验收要从原始要求重新取证，开发自测或 `/test` 的结果不能代签通过。验收不自动部署。

先辨明整单或[已批准分节](../software-development-framework/references/lifecycle.md#分节批准与交接)。分节仅在独立重跑通过且 `scope_verified=true`、`delivery_verified=false` 时报告该范围通过，并列 `remaining`。逐项补查静态缺口，保留映射以外的受影响回归。

`/verify`、`$verify` 按[完成核验](../software-development-framework/references/verify.md)逐项查证，止于报告，不改源码、断言或真实数据，不自动修复。`no-save` 只读已有材料，不重跑，列明无法新验的部分。

## 还原范围

按[用量预估](../software-development-framework/references/project-context.md#任务-token-预估)安排实际回归，独立取证，分批不减项。仅问预估不启动验收。

1. 协调者按[角色分配](../software-development-framework/references/engineering-team.md)另开独立验收会话，核实宿主会话 ID，与设计、开发、隐藏测试和各评审隔离。不继承对话、记忆、评语、开发者结论或隐藏用例，不读写项目经验。缺少独立会话须报告未完成。
2. 核对仓库、分支、改动和项目指令。依据原句、修正、全部选择、最新 `--task` 与获批交接恢复完整[清单](../software-development-framework/references/intake.md)。无任务和交接时用 `--requirements`，保留未决、延期和排除项。核对本轮[验收证据](../software-development-framework/references/dev-evidence.md)。Quick 查针对性证据，Standard 加独立需求评审，Rigorous 核对隐藏测试及需求、源码双评审。

## 独立取证

按受影响的入口独立执行[隐私与安全检查](../software-development-framework/references/privacy-security.md)，分别给证据和缺口。核对既有回执时不得把缺失的检查算作已通过。

对照[改动范围](../software-development-framework/references/dev-evidence.md#改动范围)逐处反查实际差异。有稿核对获准的修订与小节，无稿只按用户明确要求。把开工前已有改动、并行任务与本次变更分开。对[局部界面](../software-development-framework/references/design-ui.md#界面修改边界)用同入口、数据、视窗和状态复验目标控件及未授权区域。影响共享组件时，另查至少一个应保持原样的页面。未经授权的改动判失败。缺开工依据、无法核对的视觉或交互效果列缺口，即使所有自动断言通过也不宣称没有越界。

从[原操作](../software-development-framework/references/lifecycle.md#把更正落到具体操作)和相邻对照分别取证。按[配对用例](../software-development-framework/references/design-acceptance.md#反例与对照)独立找漏测的输入，核对真实动作与副作用。核实条目的 `focus` 与实际对象、入口及交付物相符。原型操作、模拟响应、真实服务和发布结果只证明各自观察到的部分。未采纳的独立备选按原清单识别，普通待定项仍阻止整单通过。

用[项目地图](../software-development-framework/references/project-context.md)的 `context --stage verify --no-save` 查变更后的入口、共享依赖和越界差异。回读调用与断言，逐项独立映射实现、输入、预期和测试文件。核对成功、失败、边界与禁止副作用，另找反例。修复任务按[修复前后证据](../software-development-framework/references/dev-evidence.md#核验修复)独立核实输入、分支、失败原因和修复结果，跨层故障从[原入口](../software-development-framework/references/runtime.md)核对最终结果。只验到下层时保留缺口。界面变更按[界面取舍](../software-development-framework/references/design-ui.md#界面取舍)验证删减后任务仍可完成，涉及彩蛋时复验正常触发与防误触，检查残留空菜单、失效控件和重复触发。检查优化是否偏离用户指定做法、遗漏结果或改变副作用。对性能要求和提速结论按[同条件测量](../software-development-framework/references/performance.md)独立复测，分别报告功能和性能证据。

在隔离数据和权限的可丢弃副本中，按[重跑步骤](../software-development-framework/references/verify.md#独立重跑)用 [verify_delivery.py](../software-development-framework/scripts/verify_delivery.py) 核对原始快照和回执，传 `--independent`、`--independent-map`，逐文件运行映射及全部受影响测试的并集。随开发验收时遵守[回归范围](../software-development-framework/references/dev-evidence.md#按影响筛选自测)，未创建新版本时不跑全仓回归。逐项补查静态缺口。无法生成 JUnit 时记录手工动作、预期、实际、证据和快照，单列未自动复跑范围。

## 判定

整单自动核验须同时满足 `verification=independent`、`delivery_verified=true` 和 `verdict=pass`。回放 `replay` 通过只说明回执一致。逐项列来源、修订、实现位置、输入预期和断言结果，汇总回归文件、通过数和缺口。实际失败记 `fail`，缺证、跳过、未收集、歧义或证据失效记 `blocked`，说明还需怎样验证。
