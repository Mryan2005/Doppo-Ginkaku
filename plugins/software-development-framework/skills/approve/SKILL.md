---
name: approve
description: "Doppo-Ginkaku · /approve 记录用户明确批准的需求或设计修订。GitHub PR 审批由 /merge 处理。"
---

# 批准需求与设计

明确只同意部分内容时按[分节批准与交接](../software-development-framework/references/lifecycle.md#分节批准与交接)核实依赖、保护项、修订及允许动作。单节保存、设计认可、允许开发、允许验证和外部交付分别记录。

`/approve` 处理需求与设计的批准记录。用户只问能否批准、要求预览、未明确同意或指定 `no-save`，只展示候选范围和差异。

1. 根据[需求清单](../software-development-framework/references/intake.md)核对项目、任务、当前修订、需求 ID 和设计小节。比较用户看到的修订与当前版本。对象或版本不清时只询问会改变批准范围的疑点。
2. 保留用户批准原句、限定条件和允许的后续动作。部分同意就只覆盖对应条目，单列尚未确认、排除、延期和变更项。预选项、沉默和自动检查通过都不能作为同意。
3. 在项目约定的记录位置登记并回读。没有可用位置时在回复中给出完整记录，说明未落盘。沿用旧批准的范围和版本，修改过的条款需重新核对。
4. 交付批准范围、未覆盖项和实际记录位置。批准本身不替代[设计检查](../software-development-framework/references/syntax-review.md)，不自动修改代码、批准 PR 或发布。用户已明确授权开发时，按[交接流程](../software-development-framework/references/handoff.md)传递原授权。
