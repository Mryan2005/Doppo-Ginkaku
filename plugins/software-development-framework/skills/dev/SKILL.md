---
name: dev
description: "Doppo-Ginkaku 的 /dev 和 /agile 敏捷开发入口。直接提需求、直接开发并验证。用户明确要求改文案、修复、实现功能或重构时使用。支持自动选档及 /dev quick、/dev standard、/dev rigorous 手动指定。"
---

# 开发与交付

`/dev`、`$dev` 和自然语言修改请求沿用用户的最新原话、修正、范围与验收条件。咨询、许愿、设计或训练示例不授权实现。[边聊边设计](../design/SKILL.md#边聊边设计)中针对草案的增删改仍是设计修订，明确要求实现才接手。`no-save` 只读，给出定位、拟改内容和检查计划，不修改或建档。

用户说「快速开发」、`/quick-dev` 或要求先写设计文稿再实现时，按[快速开发](../quick-dev/SKILL.md)先保存设计。收到该流程已核验的交接后，直接按封存模式实施，不重复建档或起草。下文 Quick 的免建档规则仅针对单独的小改请求。

「就改这里」「照刚才说的修」沿用最近明确的目标和限制，先确认位置仍有效。多个候选会导致不同改动时，只问要改哪处。

仅报告症状或问原因时转到[只读分析](../analyze/SKILL.md)。明确要求查明并修好时直接定位、修复和验证。仅在同一已授权任务内续办，短答不扩大权限。

设计文档只用 [Markdown 纯文本](../software-development-framework/references/planning.md#文档格式)。节省 Token 仅去重，不降档、不缩减功能、检索或验收。仅同权限、同任务且内容与依赖未变时复用仍可见的原文，缺失或冲突就补读。脚本直传完整数据，长日志保留原件，先读计数、失败和警告，按需展开。

所有模式含敏捷开发都先按用户原意、指定做法和验收条件筛选方案。按[方案取舍](../software-development-framework/references/quality.md#方案取舍)简化控制流和状态，减少重复计算、查询与分配。性能敏感路径先取基线再改，验证结果一致后比较耗时和资源开销。

## 敏捷开发

`/agile <需求>`、「敏捷开发，……」和明确要求直接实现时，沿用当前项目与最新有效需求。仅说命令时，已有唯一明确的待办就继续，否则只问要实现什么。用法咨询、引用、示例和 `/agile no-save` 均只读。

- 需求清楚就直接开发。按下文选档，默认不另写设计稿。高风险改动仍走 Rigorous。要求先保存设计再开发时按快速开发处理。
- 先查源码、契约和已有答复。技术问题自行解决。涉及用户决策的行为、权限、数据去留或范围冲突，在发现时立即提问，说明具体影响和可选做法。优先异步提问，合并已知疑点。
- 等待答复期间继续独立的实现和测试。沉默和预选项不代表同意。全部受阻时保留进度，说明阻塞点。
- 收到答复后沿用原需求和未变条件，调整已有代码与测试，直接续做，无需用户再发 `/dev`。新问题同样处理。风险或已批契约变化时补齐检查。按最新需求和全部答复进行独立验收，未决项不得报为完成。

## 开发中检索知识库

每次开工或续办，协调者核对项目、任务和权限后，在扩大源码阅读范围前按[阶段检索](../software-development-framework/references/design-experience.md#训练提示)运行一次 `recall dev`。遇到惯用表达时在同次检索中核对[项目说法](../software-development-framework/references/design-experience.md#项目说法)，用户明确纠正的可复用含义按该节处理。Quick 加 `--brief`。同一任务衔接设计或续办时，对当前上下文里仍有效的摘要传 `--seen 编号@修订`。先用 `knowledge` 摘要定位复用点和已知问题，结合 `case_prompts` 核对回归边界，只读相关源码验证。自然语言修改、敏捷开发和已交接的任务均适用。

切换到新模块、遇到新报错、测试失败或性能瓶颈时，先复用有效结论。缺线索再按[增量检索](../software-development-framework/references/knowledge.md#开发中增量检索)查询新路径、符号或症状，已读项用 `--seen 编号@修订` 跳过。不要每次编辑、重试或运行测试都重新查询。复用须有当前代码依据，不减少必要的验证。

`no-save` 或禁止读取项目历史时，入口只用 `recall dev --cases-only`，跳过后续知识查询。明确禁用全部训练与记忆、仅咨询或仅估算时跳过。独立开发、隐藏测试、审查、验收和评测角色不读写知识库。协调者只交给开发者当前源码和契约支持的事实与公开用例。

## 确定本次模式

核对项目指令、仓库、分支、基线和已有改动。用 [project_map.py](../project-map/scripts/project_map.py) 定位入口与调用方，核实源码、复用点和测试，扫描失败则手查。按影响、风险和相关模块复杂度选开发模式，另按[任务 Token 预估](../software-development-framework/references/project-context.md#任务-token-预估)确定推理强度和[Agent 分工](../software-development-framework/references/engineering-team.md#按预计用量安排-agent)。默认在内部完成选档与分工，用户问起时再解释。仅问预估时只读。

- **Quick** 仅限局部、低风险、依赖清楚的文案、小修复或简单调整。用 `context --stage dev --brief --limit 2 --query <符号或路径>` 取摘要。在局部解决根因，运行能检出原问题的检查并核对差异。另由验收者针对性独立复核，不建档、不启动设计或源码评审。
- **[Standard](../software-development-framework/references/delivery.md)** 用于其余普通功能及影响尚不明确的任务。确认需求，简述入口、复用、失败行为和用例。开发、独立需求审查、最终验收各用不同会话。
- **[Rigorous](../software-development-framework/references/rigorous.md)** 用于核心业务、权限、数据库读写或结构、并发控制、大规模重构及高耦合跨系统联动。隔离各角色，完整设计经独立语法和逻辑审查后封存。开发前固定隐藏测试，公开验证后对同一快照运行隐藏测试，再独立审查需求和源码，最后另行验收。

`/dev quick`、`/dev standard`、`/dev rigorous` 后接任务，首参数按独立单词匹配，忽略大小写。命令或自然语言明确指定优先，仅本任务有效。引用、文件名、示例不切档。自动模式影响扩大先升档补齐前置步骤。手动模式不自行换档，说明额外风险并针对性验证。各档保留项目硬性要求、用户指定检查和[详细设计交接](../software-development-framework/references/handoff.md)，编辑前核验修订，契约冲突退回设计。

## 实施与核验

接手已有需求文档时按[旧稿需求编号](../software-development-framework/references/intake.md#旧稿需求编号)核对，缺号先问处理方式。按[角色分配](../software-development-framework/references/engineering-team.md)隔离会话。非 Quick 用 `context --stage dev --task <任务>`，允许保存时加 `--index`。各档只读时用 `--no-save`。仅据可复现的公开证据或明确纠正更新经验。独立开发、隐藏测试、评审和验收不读写经验。

涉及界面时按[页面职责查重](../software-development-framework/references/design-ui.md#页面职责查重)核对路由和共享操作，按[界面取舍](../software-development-framework/references/design-ui.md#界面取舍)先核对并保留彩蛋及其触发链，再清理本轮冗余按钮、菜单、步骤和无用绑定，修复失效操作。从保留入口验证功能、权限与状态。若已批准设计存在职责冲突，退回对应小节，不擅自删改入口。

仅在 `/dev` 实际实现界面且用户明确要求借鉴现有 App 时，才按需查找参考。需求分析、设计、主题配置、只读预览和评审均不触发此检索。

- 按需求 ID 读取需求清单和设计小节中的参考对象、页面、借鉴点和排除项，沿用用户最新要求，无需重复询问。直接开发时从当前请求提取。
- 优先使用用户给出的截图、版本和链接。材料不足时，可在 [UI Notes 截图库](https://uinotes.com/pin) 用公开的 App 名和页面功能搜索，也可用浏览器筛选、打开大图并对照相邻页面。禁止联网时跳过，不上传项目截图、源码或内部需求。
- 只采用实际看见的布局和视觉细节，复用项目组件并保持跨页连续性。遵守已批准的设计和业务契约。交付时注明参考页面链接和采用的细节。无法查看时说明限制，不把搜索摘要当成已核实的截图。

对照[质量基线](../software-development-framework/references/quality.md)，沿真实入口复用实现，保留获批断言。各模式[按影响筛选自测](../software-development-framework/references/dev-evidence.md#按影响筛选自测)。优先复用现有用例，按行为分批，先测直接影响和必测项，稳定后补调用方。避免重复运行已覆盖的套件，失败或范围不明时扩大检查。核对实际差异和[本轮证据](../software-development-framework/references/dev-evidence.md)，修复后重验。按档交给[独立验收](../verify/SKILL.md)。报告复用、质量变化、通过数、失败和未跑项及原因。Quick 纯文案可一行说明。缺少独立证据只报告自测。未获授权不推送、合并或发布。

## 开发收尾

每次开发验证结束后，协调者按[项目知识库](../software-development-framework/references/knowledge.md)逐条索引重要且已核实的结论，复用已有编号。所有档位和自然语言续办都适用，不等提交。只读、`no-save`、禁用记忆或无新证据时跳过。
