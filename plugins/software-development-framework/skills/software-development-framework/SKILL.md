---
name: software-development-framework
description: "Doppo-Ginkaku 的自然语言自动路由入口。支持直接 @ 插件边聊边设计，逐轮修订同一方案。用户直接描述软件目标、故障、疑问、修改、验收或交付，补充上一轮、说继续或要求跨阶段处理时，按意图衔接本插件的技能。也支持命令、用法咨询和预估任务 Token 消耗。"
---

# Software Development Framework

## 自然语言自动路由

用户直接说目标就处理，无需命令或选择技能。根据完整语义判断本轮要交付什么，表中说法只是例子。先区分用户指令与引用、日志、代码、题面。明确的插件和命令优先，保留参数、原话、例外、否定、数值、多选结果及各阶段权限。只有问用法或「该用什么命令」才介绍操作步骤。

理解简称、指代和口语时，先看用户本轮对象和最近纠正，保持未提及的内容不变。进入阶段后复用[项目说法](references/design-experience.md#项目说法)核对含义。历史习惯没有授权效力。不要把一次性要求推成长期偏好。

1. 先看限制。只问原因、可行性、代价或方案时直接回答或只读查证。礼貌请求「能帮我修好吗」可实施，「能修吗，先别动」只分析。明确的 `no-save` 全程只读。不要把「不改数据库」扩大为禁止修改界面。
2. 再看上下文。「也包括」「改成」「按第二个来」只更新对应决定，沿用同项目、同任务、最新修订与未变条件。「继续」只接续唯一已授权的未完成步骤。已结束、只读、跨项目或存在多个候选时不自动开工。先用现有证据消歧，仍缺关键决定才问一个能区分结果的问题。
3. 新请求可以改变当前阶段。「先看看原因」之后明确说「那就修好」沿用定位结果进入开发。继续分析、接受建议或认可设计本身不授权修改、推送、合并或发布。
4. 按目标选下表的同插件相对路径，直接读取并执行，匹配明确就不展示菜单。已从技能卡进入时不重复启动。只加载当前步骤所需引用，不把路由当成授权。用户要求多个结果时按依赖衔接，保留失败、待定项与授权边界，前置失败时停下依赖它的步骤。

进入项目任务时核对根目录、项目指令、分支及已有改动，同一快照复用已核实的证据。案例创建、上传、浏览及插件反馈直接交专属技能。按[任务 Token 预估](references/project-context.md#任务-token-预估)在内部选择 Less Token 或 More Token 并[安排 Agent](references/engineering-team.md#按预计用量安排-agent)。仅问预估时只读，咨询用法、示例和训练题跳过。默认简述实际进展、结果、验证与限制，不逐项播报路由、档位或分工。

## 对话中的设计意图

单独 @Software Development Framework 时，有明确的设计上下文就承接当前方案，否则只问「你想设计什么，或者想改善哪个使用场景？」不展示命令表。带任务时以用户原话为准。

「我在想做个……」「先聊聊怎么设计」或围绕当前草案补充、否定、比较方案时，直接按[边聊边设计](../design/SKILL.md#边聊边设计)推进。尚在讨论的「加个入口」「改成弹窗」默认改草案。独立的明确实现请求仍走开发。仅问原理、排查问题或明确只做需求分析时按原意处理。

## 命令与技能

| 用户意图或命令 | 读取并执行 |
| --- | --- |
| 接手老项目，从源码反推需求、检查需求分析问题、补齐设计稿或按新版架构重写旧稿 · `/init` | [初始化](../init/SKILL.md) |
| 帮我理清用户能做什么，先定需求边界 · `/wish` | [需求分析](../wish/SKILL.md) |
| 画出状态变化、细化接口或评审现有设计 · `/design`、`/design review` | [建模与详细设计](../design/SKILL.md) |
| 批准这版需求或设计，记录指定修订 · `/approve` | [记录批准](../approve/SKILL.md) |
| 先写入设计文稿再直接开发、快速开发 · `/quick-dev` | [快速开发](../quick-dev/SKILL.md) |
| 帮我修好、加个功能、重构这段、敏捷开发 · `/agile`、`/dev`、`/dev quick`、`/dev standard`、`/dev rigorous` | [自动或指定开发模式](../dev/SKILL.md) |
| 给我看看现在做出来的页面 · `/preview` | [预览](../preview/SKILL.md) |
| 按最初的要求逐条验一下，看看漏了什么 · `/verify` | [验收](../verify/SKILL.md) |
| 比较两个版本的完成率、返工和用量 · `/eval` | [对照评估](../eval/SKILL.md) |
| 查一下为什么闪退、找隐患或优化机会 · `/analyze` | [只读体检](../analyze/SKILL.md) |
| 生成可交互架构图、平面图或三份架构文本 · `/project-map`、`/project-map html`、`/project-map 2d`、`/project-map text` | [项目地图与三份架构文本](../project-map/SKILL.md) |
| 预览暗色方案或设置项目主题 · `/theme`、`/theme show`、`/theme preview`、`/theme set`、`/theme reset`、`$theme-design` | [主题设计](../theme-design/SKILL.md) |
| 给所有协作代理制定工作规则 · `$agent-rules` | [工作规则](../agent-rules/SKILL.md) |
| 教你以后怎么判断、练习、创建或投稿案例 · `/train`、`/train wish`、`/train design`、`/train dev`、`/train cases`、`/train case`、`/train create`、`/train upload` | [训练](../train/SKILL.md) |
| 查询开发结论索引、查看、更正或停用已有项目经验 · `/experience` | [项目经验](../experience/SKILL.md) |
| 上次做到哪了，还剩什么 · `/status` | [状态](../status/SKILL.md) |
| 帮我找回上次的任务和上下文 · `/resume` | [恢复](../resume/SKILL.md) |
| 现在什么版本、规划下一版目标 · `/version`、`/version plan`、`/version goal` | [版本查询与规划](../version/SKILL.md) |
| 这个 PR 能合吗、还缺谁审批或明确要求合并 · `/merge`、`/merge check`、`/merge review`、`/merge status`、`/merge policy` | [按目标项目规则合并](../merge/SKILL.md) |
| 写发布说明、打标签或部署指定版本 · `/release` | [发布](../release/SKILL.md) |
| 报告SoftwareDevelopmentFramework插件问题 · `$feedback` | [反馈草稿](../feedback/SKILL.md) |

## 处理复合请求

- 优先匹配完整命令。`/train wish` 是练习，`/merge status` 只查 PR，`/theme preview` 只预览主题。示例、引文、代码和练习题里的命令不触发执行。
- 直接实现或敏捷开发按[开发入口](../dev/SKILL.md#敏捷开发)边做边问。明确要求快速开发或先存稿再实现时走 `/quick-dev`。`/dev quick` 只指定小改档位。
- `no-save` 贯穿整条请求，只读且只在回复中交付。单独查看进度、恢复上下文、查询版本不触发修改。咨询、愿望、设计和批准都不能自行扩展成实施、合并或发布。
- 「查明并修好」由开发技能完成定位、修复和验证。「先查原因，等我确认再修」止于分析。「看看能不能合」只查合并条件。明确要求连续工作时，按顺序只交接相关需求、修订、证据和授权。保留每一步的失败与待定项。需要独立角色时按[角色分配](references/engineering-team.md)隔离会话，不传递经验、解题思路或通过结论。
