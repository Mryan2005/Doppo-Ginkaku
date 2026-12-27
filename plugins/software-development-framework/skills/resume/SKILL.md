---
name: resume
description: "Doppo-Ginkaku · /resume 恢复上次任务、修订和验证状态。单独恢复只读，有明确后续任务才继续。"
---

# 恢复开发上下文

按[恢复任务](../software-development-framework/references/progress.md)核实分支、修订与每项证据。沿用未受影响的事实。不能自动恢复已失效的批准。先完成不依赖缺口且已获授权的步骤。

`/resume` 按[状态与恢复](../software-development-framework/references/project.md#状态与恢复)定位项目、分支、任务 UUID 和最后有效的交付。多个任务都可能匹配时，列出简短任务名和范围供选择，无需用户记住 UUID。

「接着做」目标和授权都明确时，核对变化后直接接续，不先复述整份历史。只问「之前在做什么」转到[进度](../status/SKILL.md)。

1. 读取[需求清单](../software-development-framework/references/intake.md)最新修订和用户后续更正，保留所有独立条目、否定条件、例外、待定项和选择。未保存时以用户提供的清单与当前对话为准。无法核实的部分单列。
2. 对照工作树、提交、[纠正所指的版本](../software-development-framework/references/lifecycle.md#把更正落到具体操作)及各行为和环境的检查结果。核对上次停止位置、开发模式、仍有效的批准及失效的证据。先补影响交付的失败和缺测，遇到新改动不回退、不套用旧交接包。
3. 单独恢复或 `no-save` 仅交付恢复摘要、缺口和可执行的下一步。用户同时要求继续工作时，把原始范围、当前修订和授权传给对应阶段，仅继续尚未完成的步骤。不能因恢复重新发布、提交 PR 或重复记录反馈。
