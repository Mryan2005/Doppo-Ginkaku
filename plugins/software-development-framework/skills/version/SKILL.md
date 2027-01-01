---
name: version
description: "Doppo-Ginkaku · /version 查询项目版本，/version plan 规划范围，/version goal 定义可验证的目标。"
---

# 版本规划与查询

沿用[当前交付范围](../software-development-framework/references/lifecycle.md)。按需求 ID 区分计划、已实现、已独立验证、已合并、已发布和已部署。分节验证不代表整版完成。

采用[项目版本约定](../software-development-framework/references/project.md#规划版本)。核对用户指定的版本、包清单、变更记录、标签和发行记录，区分工作区版本、已提交版本与已发布版本。多个组件独立发版时标明组件。

| 意图 | 操作与输出 |
| --- | --- |
| `/version` | 只读回答当前版本、依据及不一致项。发布记录只证明发版，上线情况按[部署](../deploy/SKILL.md)只读核实目标环境。 |
| `/version goal` | 从用户目标和约束提炼可观察结果，附适用范围、成功条件和排除项。 |
| `/version plan` | 将目标映射到需求与验收，按依赖和风险安排必要项、可延期项及复评条件。 |

咨询、拟议方案和 `no-save` 只在回复中展示。用户要求保存计划或改版本号时，沿用已有位置和版本规则，核对关联清单、锁文件及引用。回读差异并说明未同步的内容。规划不自动改号、打标签或发布。明确要求交付版本时交给[发布](../release/SKILL.md)。
