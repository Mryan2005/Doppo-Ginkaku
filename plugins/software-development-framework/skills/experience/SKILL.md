---
name: experience
description: "Doppo-Ginkaku · /experience 管理项目知识库、按索引查开发结论与 JitRL 经验。教学与通用练习使用 /train。"
---

# 管理项目经验

按[复盘边界](../software-development-framework/references/lifecycle.md)区分目标演进与执行偏差。用户改变目标不计作错误。只有原先已有明确约束且证实遗漏时，才按遗漏复盘。可复用结论写明适用范围、证据位置和失效条件，避免把一次纠正自动推广到其他任务。

`/experience` 服务当前项目的协调者或设计者。独立开发、评审、隐藏测试、验收及评测会话禁止读写经验。要求练习推断时用[训练](../train/SKILL.md)，修改当前需求直接更新该任务。

1. 核对项目根目录和类别。按[项目经验](../software-development-framework/references/design-experience.md)用[共用脚本](../software-development-framework/scripts/design_experience.py)的 `recall` 查当前阶段，`list` 查指定类别，`rank` 比较候选。按问题筛选，说明来源、适用条件、结果和失效状态。看不到记录就如实报告。
2. 先核对当前代码和用户原话。已有经验只提供线索。按[记录与失效](../software-development-framework/references/experience-records.md)分别维护需求、设计、主题、架构、编码、调试、测试、性能和 Token。反馈须有可追溯的实际结果。性能与 Token 必须有同条件前后数据和质量对照。
3. 查询和 `no-save` 禁止写入。更正同一观察用原 ID 和最新修订，停用用 `invalidate` 并记录原因。仅按明确指定的范围执行 `forget` 或 `clear`。修订冲突先重读。回读后报告类别、编号、修订及影响，不泄露源码或对话。

用户询问、纠正或要求忘记本项目的说法习惯时，按[记录说法](../software-development-framework/references/experience-records.md#记录说法)管理 `wording`，只处理指定范围。

查询过往开发结论或按编号查依据时，按[项目知识库](../software-development-framework/references/knowledge.md)使用 `search` 和 `show`，不加载整库。
