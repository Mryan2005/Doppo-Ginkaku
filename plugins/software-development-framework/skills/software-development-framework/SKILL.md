---
name: software-development-framework
description: Software development from natural language or Framework commands. 用户要求改文案、修复、实现功能或重构时自动选择 Quick、Standard、Rigorous，支持 /dev 指定模式、/wish、/design、/project-map、/verify 逐条核验需求、/eval 对照评估插件准确率、项目经验检索与失效、Framework Approvals 与 /merge 合并审查、版本发布和「报告SoftwareDevelopmentFramework插件问题」。
---

# Software Development Framework

先核对请求、仓库、分支、已有改动和项目指令。可能改错项目或范围时先确认。仅加载当前阶段材料，按授权衔接。显式命令先于自然语言开发分流。状态查询、单独恢复、查看版本及 `no-save` 只读。讨论、许愿和设计本身不授权实现。

`/wish`、`/design` 和开发先按[项目地图](references/project-context.md)定位模块、入口、复用点、影响和测试。Quick 只取摘要，运行 `python3 -B <同级project-map>/scripts/project_map.py --project <根目录> context --stage dev --brief --limit 2 --query <符号或路径>`，核对实际引用。无法扫描时读项目说明并搜索源码，范围存疑再展开。

有实际取舍、反复出错或用户纠正时，由协调者或设计者按阶段查询[本项目经验](references/design-experience.md)，依据可追溯结果更新。Quick 默认跳过。评审、隐藏测试、独立开发代理和评估会话不读写经验，只使用本轮材料。

## 自动开发

自然语言要求实现或修改等同 `/dev 任务`。先定位入口和调用方，按影响范围、风险和相关模块的复杂度选档。大项目里只改支付页错字也可用 Quick。

- **Rigorous** 改核心业务、权限、数据库读写或结构、并发控制、大规模重构，或高耦合跨系统联动。按[严格流程](references/rigorous.md)完成设计、多代理审查、开发、隐藏测试和独立验收。
- **Quick** 仅局部、低风险、依赖清晰的文案、小修复或简单调整。定位 → 复用现有实现做最小修改 → 运行能检出原问题的针对性检查，核对差异。到此交付，默认不读后续流程、不建档、不启动评审。
- **Standard** 其余普通功能及影响尚不明确的任务。按[常规流程](references/delivery.md)确认需求、简要设计、开发、独立验收。

`/dev quick`、`/dev standard`、`/dev rigorous` 后接任务，首参数独立匹配，忽略大小写。用户用命令或自然语言指定时优先，仅本任务生效。引用、文件名和示例不切档。简述模式和依据后直接执行。自动模式发现影响扩大时先升档、补齐前置步骤。手动模式不自行换档，风险超出该档时说明差异并针对性验证。保留项目硬性要求、已有[详细设计交接](references/handoff.md)和明确要求的检查。未验证或未通过要明说。

## 其他入口

- `/merge check|review|status|policy`、`/merge` 及 PR 合并审查按 [Framework Approvals](references/merge.md)。本地结果不能代替 GitHub App 的检查。开发者无权签发许可或代点确认。
- `/verify` 按[完成核验](references/verify.md)对照原始完整请求逐条查证。`/eval` 按[配对评估](references/eval.md)实测启用插件前后的准确率。两者不授权修改原项目。
- `/init` 核对项目指令、运行测试、需求及发布规则，只补缺项。
- `/wish` 逐轮维护[需求清单](references/intake.md)，交付愿望初稿。
- `/design`、`/design review` 按清单[设计或评审](references/planning.md)复用方案、骨架和验收。保存前通过[覆盖、独立语法及逻辑审查](references/syntax-review.md)。
- `/approve` 只记录明确批准的范围与修订。`/preview` 展示现有行为及限制。
- `/status`、`/resume`、`/version`（含 `plan`、`goal`）、`/release` 见[进度与版本](references/project.md)。
- `/project-map`、`$project-map` 见[项目地图](../project-map/SKILL.md)。`/theme`、`$theme-design` 见[主题设计](../theme-design/SKILL.md)。查看、更正、停用或清除[项目经验](references/experience-records.md)时区分项目和类别。
- 报告SoftwareDevelopmentFramework插件问题或建议时按[反馈说明](references/feedback.md)生成脱敏草稿，交给用户提交。
