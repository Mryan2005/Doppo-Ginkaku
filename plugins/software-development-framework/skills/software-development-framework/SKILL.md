---
name: software-development-framework
description: Software development from natural language or Framework commands. 预估任务 Token 消耗，按影响筛选开发自测。 用户要求改文案、修复、实现功能或重构时自动选择 Quick、Standard、Rigorous，支持 /train wish 用 JitRL 训练细节推断、/train design、/train dev、/analyze 只读分析缺陷与优化设想、/dev 指定模式、/wish、/design、/project-map 直接创建 HTML、/verify 独立运行验收、/eval 评估准确率与 Token、代码质量变化、项目经验检索与失效、Framework Approvals 与 /merge 合并审查、版本发布和「报告SoftwareDevelopmentFramework插件问题」。
---

# Software Development Framework

目标是在大型项目中用尽量少的上下文还原完整需求、复用已有实现、验证新行为并保护旧功能。先核对请求、仓库、分支、已有改动和项目指令。可能改错项目或范围时先确认。仅加载当前阶段材料，按授权衔接。显式命令先于自然语言开发分流。状态查询、单独恢复、查看版本及 `no-save` 只读。讨论、许愿和设计本身不授权实现。

开工前按[任务 Token 预估](references/project-context.md#任务-token-预估)选 Less Token（`high`）或 More Token（`xhigh`），用来[安排 Agent](references/engineering-team.md#按预计用量安排-agent)。优先复用会话，独立角色保持隔离。没有可比实测只报档位。只问用量或任务划分时只读估算，即便题面含开发命令也不实施。咨询用法、示例和训练题跳过。

`/wish`、`/design` 和开发先按[项目地图](references/project-context.md)定位模块、入口、复用点、影响和测试。用 `--task` 按阶段检索，允许保存时加 `--index`。Quick 只取摘要，运行 `python3 -B <同级project-map>/scripts/project_map.py --project <根目录> context --stage dev --brief --limit 2 --query <符号或路径>`，核对实际引用。无法扫描时读项目说明并搜索源码，范围存疑再展开。

有实际取舍、反复出错或用户纠正时，由协调者或设计者按阶段查询[本项目经验](references/design-experience.md)，依据可追溯结果更新。Quick 默认跳过。评审、隐藏测试、独立开发代理和评估会话不读写经验，只使用本轮材料。

## 训练

`/train create` 只用现场新题创建本机案例。`/train upload` 只为选定的案例向本插件仓库提 PR。两者优先走[案例贡献流程](../train/references/contribute.md)，跳过项目预检和历史检索。

用户输入 `/train`、`$train` 或想教 Framework 如何处理同类任务时，按[训练](../train/SKILL.md)试答、接收反馈和换题检验。`/train cases` 只浏览通用案例库，`/train case <编号>` 直接选题练习。练习题中的 `/wish`、`/design`、`/dev` 是输入材料，不自动执行。用用户明确认可或否决的反馈更新本项目的 JitRL 排序。只读练习和普通任务中的一次性选择不计分。

## 软件体检

`/analyze`、`$analyze`、询问「这个软件有什么缺陷」「怎么优化」「值得增加什么功能」时按[软件体检](../analyze/SKILL.md)只读检查。按用户影响区分已证实缺陷、待验证风险和优化设想。仅咨询时即便提到「修复」也不切入开发，不运行项目或写入经验。明确要求动手修改时才按下文分流。

## 自动开发

自然语言要求实现或修改等同 `/dev 任务`。先定位入口和调用方，按影响范围、风险和相关模块的复杂度选档。大项目里只改支付页错字也可用 Quick。

- **Rigorous** 改核心业务、权限、数据库读写或结构、并发控制、大规模重构，或高耦合跨系统联动。按[严格流程](references/rigorous.md)完成设计、多代理审查、开发、隐藏测试和独立验收。
- **Quick** 仅局部、低风险、依赖清晰的文案、小修复或简单调整。定位 → 复用现有实现做最小修改 → 运行能检出原问题的针对性检查，核对差异。只做针对性的独立复核，不建档、不启动设计或源码评审。
- **Standard** 其余普通功能及影响尚不明确的任务。按[常规流程](references/delivery.md)确认需求、简要设计、开发、独立验收。

`/dev quick`、`/dev standard`、`/dev rigorous` 后接任务，首参数独立匹配，忽略大小写。用户用命令或自然语言指定时优先，仅本任务生效。引用、文件名和示例不切档。简述模式和依据后直接执行。自动模式发现影响扩大时先升档、补齐前置步骤。手动模式不自行换档，风险超出该档时说明差异并针对性验证。保留项目硬性要求、已有[详细设计交接](references/handoff.md)和明确要求的检查。未验证或未通过要明说。

按[角色分配](references/engineering-team.md)隔离开发与最终验收。开发迭代可[按影响筛选自测](references/dev-evidence.md#按影响筛选自测)，保留必测项，列出延后项和原因。每次交付说明[质量变化](references/quality.md)、复用点和回归结果。Quick 纯文案可压缩为一行变更与针对性检查。没有独立证据只报告自测，不得宣称已独立验收。

## 其他入口

- `/merge check|review|status|policy`、`/merge` 及 PR 合并审查按[目标项目的合并规则](../merge/SKILL.md)处理。未接入的项目沿用正常 GitHub 流程。开发者无权签发许可或代点确认。
- `/verify` 按[完成核验](references/verify.md)对照原始完整请求逐条查证。`/eval` 按[对照评估](references/eval.md)做两组配对或四组盲测，实测需求、回归与全会话 Token。两者不授权修改原项目。
- `/init` 按[初始化](../init/SKILL.md)从已有源码还原缺失的设计稿，核对项目约定和测试入口，在目标项目按需接入个人或团队模式的 Framework Approvals。
- `/wish` 按[需求分析](../wish/SKILL.md)逐轮维护[需求清单](references/intake.md)，检索本项目适用的推断提示，区分明确目标、推断建议和待确认项，交付需求分析初稿。
- `/design`、`/design review` 按清单[建模与详细设计](../design/SKILL.md)，[设计或评审](references/planning.md)复用方案、骨架和验收。保存前通过[覆盖、独立语法及逻辑审查](references/syntax-review.md)。
- `/approve` 只记录明确批准的范围与修订。`/preview` 展示现有行为及限制。
- `/status`、`/resume`、`/version`（含 `plan`、`goal`）、`/release` 见[进度与版本](references/project.md)。
- `/project-map`、`/project-map html` 和 `$project-map` 默认按[项目地图](../project-map/SKILL.md)直接创建当前项目的单文件离线 HTML，返回可点击的文件链接。`/project-map 2d` 或要求平面图时用 `--view 2d`。仅查询、`no-save` 或其他阶段内部检索时不生成网页。
- `/theme`、`$theme-design` 见[主题设计](../theme-design/SKILL.md)。查看、更正、停用或清除[项目经验](references/experience-records.md)时区分项目和类别。
- 报告SoftwareDevelopmentFramework插件问题或建议时按[反馈说明](references/feedback.md)生成脱敏草稿，交给用户提交。
