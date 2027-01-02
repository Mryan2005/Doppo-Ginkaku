# Software Development Framework

[English](README.md) · **简体中文**

**直接说要改什么，Codex 找到代码、动手修改、验证结果。**

试试说「保存失败后按钮一直是灰的，修一下，别丢掉草稿」。范围清楚的小修复会直接改、针对性验证，再由独立会话复核。无需先建档、写设计稿或记命令。

需要完整流程时说「用满血版开发」，或输入 `/dev rigorous`。完整设计、独立审查、隐藏测试和独立验收都保留。自动选档时，高风险任务走这条路径，项目原有规则始终有效。

## 直接说你想做什么

启用插件后，可以用自然语言描述任务。需要指定插件时，在对话中选择 **Software Development Framework** 再说目标。插件按当前请求自动路由，命令和技能卡仍可用。

| 你说 | 插件怎么处理 |
| --- | --- |
| 昨天做到哪了？ | 按时间核对进度，指出还差什么，保持只读 |
| @Software Development Framework 看看还有什么没完成 | Codex 对话里直接显示[四列看板](plugins/software-development-framework/skills/software-development-framework/references/progress.md#对话内看板)。点卡片查看来源、前置项和测试依据。也可用 `/status kanban` |
| 这个按钮在哪改？ | 给出相关文件、行号和点击后调用的函数 |
| 就把刚才那个按钮改成“收藏”，其他别动 | 沿用刚才定位的对象，限定范围修改并验证 |
| 收藏后刷新就没了，查下原因，先别改 | 只读排查，给出证据和修复建议 |
| 那就修好，别动数据库 | 沿用刚才的问题，检查现有实现，在限制内修复并验证 |
| 先把收藏流程写进设计稿，再做出来 | 审查、保存并回读设计，再衔接开发和验收 |
| 按我最初的要求查漏项 | 独立核验，列出缺口，不代为修改 |
| 这个 PR 现在能合吗 | 只核对合并条件 |

“继续”沿用唯一尚未完成且已获授权的工作。目标不清时会先核对上下文，必要时才向你确认。自动路由在插件被调用后生效，不接管其他插件的会话。

### 边聊边设计

在同一段对话里，第一次选中插件就可以开始，不必每轮再输入命令。

> **你**　@Software Development Framework 我想做个词典，先聊聊收藏怎么设计。
>
> **助手**　建议在词条详情点星标收藏，从「我的收藏」回到词条。未登录时也能收藏吗？
>
> **你**　可以，先存在本机。再加个搜索结果页入口。
>
> **助手**　详情页和搜索结果共用同一份本机收藏。任一处取消收藏，另一处的星标也同步更新。登录后是否同步到账号还没定。

说「整理一下」可在对话中查看完整方案。「保存设计」会进入审查和保存流程。「开始实现」才进入开发。

## 中途改需求或恢复任务

例如，先说「导入失败时保留原文件，导出格式稍后定」，再说「只批准导入部分，先验证失败时源文件没有变化」。下一次回来可以直接问「上次做到哪了，哪些结果还有效？」。

- `/wish` 和 `/design` 用同一份[需求清单](plugins/software-development-framework/skills/software-development-framework/references/intake.md)。更正、拆分、合并和撤回保留原话与修订，可查看受影响的设计、依赖方和测试。
- `/approve` 和 `/dev` 依据[当前批准范围](plugins/software-development-framework/skills/software-development-framework/references/lifecycle.md)继续。保留原文件是导入的约束，不能漏掉。导出仍待定，单独通过导入验收只算该范围通过。
- `/status`、`/resume` 可[只读恢复](plugins/software-development-framework/skills/software-development-framework/references/progress.md)。`/verify` 重新核实当前源码和每个[回归缺口](plugins/software-development-framework/skills/software-development-framework/references/verify.md)。`/eval` 支持[逐轮实验](plugins/software-development-framework/skills/software-development-framework/references/eval.md)，可验证中途暂停、纠正和恢复。

### 只改刚才说的那一处

「新建时先选择目标」和「从历史记录直接进入」可以同时保留。接着说「只改后一个入口的位置」时，框架按[对象、入口和版本](plugins/software-development-framework/skills/software-development-framework/references/intake.md#更正对象与答复)找到对应决定。旧问题的答案晚到时，先核对中间的更正。未采纳的独立建议另列，真正影响交付的未决项仍保留。

一条命令可以[自测多个需求](plugins/software-development-framework/skills/software-development-framework/references/progress.md#可选开发自测)。恢复时能分别看到每个行为和环境的结果。用[三组多轮校准题](benchmarks/turns)检查同名入口、只读设计和暂停恢复，或给 `/eval` 指定前版插件做逐轮对照。

## 文档导航

| 文档 | 内容 |
| --- | --- |
| [Wiki 首页](https://github.com/Mryan2005/GPT-Skill-Software-Development-Framework/wiki) | Framework 概览和文档目录。 |
| [快速开始](https://github.com/Mryan2005/GPT-Skill-Software-Development-Framework/wiki/Getting-Started) | 安装插件，从 `/wish`、`/design` 到 `/dev`。 |
| [大型项目开发](https://github.com/Mryan2005/GPT-Skill-Software-Development-Framework/wiki/Large-Project-Workflow) | 从一个词典收藏需求看增量索引、复用分析、独立验收与质量对照。 |
| [Framework Approvals](https://github.com/Mryan2005/GPT-Skill-Software-Development-Framework/wiki/Framework-Approvals) | 在 GitHub PR 的 Checks 查看独立审查、测试、风险和个人或团队审批进度。 |
| [完成核验与准确率评估](https://github.com/Mryan2005/GPT-Skill-Software-Development-Framework/wiki/Verification-and-Evaluation) | 用 `/verify` 独立重跑，用 `/eval` 比较原生、pstack 适配版、当前和上一版 Framework。 |
| [项目开发经验](https://github.com/Mryan2005/GPT-Skill-Software-Development-Framework/wiki/Development-Experience) | 复用九类项目经验，追溯实际结果，停用过期记录。 |
| [项目地图](https://github.com/Mryan2005/GPT-Skill-Software-Development-Framework/wiki/Project-Map) | `/project-map text` 用三份 Markdown 描述系统。`/project-map` 生成含 2D、3D 和依赖表的离线 HTML。 |
| [使用示例](https://github.com/Mryan2005/GPT-Skill-Software-Development-Framework/wiki/Examples) | 常用命令、界面与验收配对示例、Agent 规则示例。 |
| [设计语言与验收](https://github.com/Mryan2005/GPT-Skill-Software-Development-Framework/wiki/Design-Language) | 自然语言伪代码、中文 HTML、SQL、信号量和测试用例。 |
| [语句手册](https://github.com/Mryan2005/GPT-Skill-Software-Development-Framework/wiki/Statement-Reference) | 按语句查阅写法、示例与检查规则，包括 P/V 操作和 SQL 增删改查。 |
| [独立审查与 Agent 规则](https://github.com/Mryan2005/GPT-Skill-Software-Development-Framework/wiki/Review-and-Agent-Rules) | 保存前的语法审查、会话隔离和项目规则配置。 |

在线阅读可直接打开 Wiki。需要在本地查看对应版本时，按下文的 [Wiki 子模块说明](#wiki-文档) 检出。

## 使用门槛

使用本 Framework 编写或评审设计伪代码、源码骨架及验收用例前，需要具备以下基础。

- **软件工程的 UML 用例图**：能阅读和绘制用例图，识别参与者、用例和系统边界，并能用关联、包含（`«include»`）和扩展（`«extend»`）表达需求。
- **C 语言的 `goto`**：会使用标签和 `goto`，能跟踪跳转后的错误处理与资源清理路径。
- **Python**：能阅读和编写 Python，熟悉缩进、函数、条件、循环、异常处理和 `with` 语句。Framework 的伪代码采用 Python 风格。
- **Java 的类设计**：会设计类和接口，能明确对象职责、状态归属、方法签名和组件之间的依赖。
- **SQL 与数据库理论基础**：理解关系模型、主键、外键、约束和事务，能写 SQL 增删改查与建表语句，并理解级联更新和删除的影响。
- **操作系统的 P/V 操作**：理解信号量、临界区和互斥，能用 `P/wait` 获取许可、用 `V/signal` 释放许可，并检查异常和提前退出时的释放路径。

## 安装

### Codex CLI

```sh
codex plugin marketplace add Mryan2005/Doppo-Ginkaku --ref main
codex plugin add software-development-framework@mryan2005-framework
```

### Codex 桌面端

通过上面的命令注册仓库市场后打开 Codex，进入「插件」，搜索 **Software Development Framework** 并安装。已由 CLI 安装时，在新的项目会话中使用插件即可。

## 按任务选技能

插件提供 29 个技能。可以直接选技能卡，或问 [`$software-development-framework`](plugins/software-development-framework/skills/software-development-framework/SKILL.md)「我想给词典加收藏，应该先用什么？」。只问用法时会得到命令建议和预期产物。`/` 写法是发给 Framework 的任务指令，`$` 表示技能。

首次接手项目时，先明确产品用途、使用者和边界。已有结论直接复用，小改仍可直接开发。测试、独立验收、发布版本和部署到目标环境各自按指令执行。

| 阶段 | 技能 | 可以直接这样说 |
| --- | --- | --- |
| 产品定义 | [`$product`](plugins/software-development-framework/skills/product/SKILL.md) | 这个程序做什么、给谁用、负责到哪里？ |
| 业务建模 | [`$business-model`](plugins/software-development-framework/skills/business-model/SKILL.md) | 收藏由谁发起，怎么流转，失败时怎么办？ |
| 需求分析 | [`$wish`](plugins/software-development-framework/skills/wish/SKILL.md) | 明确要保存什么，给出初步方案。 |
| 分析与设计 | [`$design`](plugins/software-development-framework/skills/design/SKILL.md) | 分析收藏归属和状态变化，再设计接口。 |
| 编码 | [`$dev`](plugins/software-development-framework/skills/dev/SKILL.md) | 按选定的小节实现收藏。 |
| 测试 | [`$test`](plugins/software-development-framework/skills/test/SKILL.md) | 复测重复收藏，核对记录数。 |
| 部署 | [`$deploy`](plugins/software-development-framework/skills/deploy/SKILL.md) | 先检查能否部署到预发布环境，暂不执行。 |

可以先说「在空收藏夹里连续收藏两次『茶』，应该只留一条」，临时执行后说「把刚才这条用例存为重复收藏」。以后说「重跑重复收藏」，或用 `/test list` 看编号、`/test run T001` 重跑。[自定义用例](plugins/software-development-framework/skills/test/references/custom-cases.md)仅保存在本机，按项目隔离。`no-save` 只预览，不运行、不保存。

| 其他任务 | 技能 |
| --- | --- |
| 接入项目、约定 Agent 规则 | [`$init`](plugins/software-development-framework/skills/init/SKILL.md)、[`$agent-rules`](plugins/software-development-framework/skills/agent-rules/SKILL.md) |
| 理解代码、查缺陷与优化空间 | [`$project-map`](plugins/software-development-framework/skills/project-map/SKILL.md)、[`$analyze`](plugins/software-development-framework/skills/analyze/SKILL.md) |
| 批准指定修订 | [`$approve`](plugins/software-development-framework/skills/approve/SKILL.md) |
| 一次提出要求，写入设计文稿后直接开发 | [`$quick-dev`](plugins/software-development-framework/skills/quick-dev/SKILL.md) |
| 理解页面思维导图、设计页面内容和跳转 | [`$page-flow`](plugins/software-development-framework/skills/page-flow/SKILL.md) |
| 配置界面主题、预览已有功能 | [`$theme-design`](plugins/software-development-framework/skills/theme-design/SKILL.md)、[`$preview`](plugins/software-development-framework/skills/preview/SKILL.md) |
| 独立验收、对照评估 | [`$verify`](plugins/software-development-framework/skills/verify/SKILL.md)、[`$eval`](plugins/software-development-framework/skills/eval/SKILL.md) |
| 按描述生成测试用例、训练集或练习题 | [`$test-data`](plugins/software-development-framework/skills/test-data/SKILL.md) |
| 起草、续写和核对毕业设计任务书、开题报告与论文 | [`$graduation-docs`](plugins/software-development-framework/skills/graduation-docs/SKILL.md) |
| 查进度、恢复任务、规划版本 | [`$status`](plugins/software-development-framework/skills/status/SKILL.md)、[`$resume`](plugins/software-development-framework/skills/resume/SKILL.md)、[`$version`](plugins/software-development-framework/skills/version/SKILL.md) |
| 审查 PR、发布指定版本 | [`$merge`](plugins/software-development-framework/skills/merge/SKILL.md)、[`$release`](plugins/software-development-framework/skills/release/SKILL.md) |
| 练习判断、管理项目经验、报告插件问题 | [`$train`](plugins/software-development-framework/skills/train/SKILL.md)、[`$experience`](plugins/software-development-framework/skills/experience/SKILL.md)、[`$feedback`](plugins/software-development-framework/skills/feedback/SKILL.md) |

同名技能并存时，选 **Software Development Framework** 下的卡片，例如 `software-development-framework:wish`。子命令沿用所属技能。`/train wish` 只练习推断，`/design review` 只评审现有设计，`/merge status` 只查 PR。给组合任务加 `no-save` 时，各阶段都只在回复中展示内容。

### 用思维导图设计页面跳转

在聊天中上传截图、文本导图或现代 XMind 文件，告诉插件「把这张图转成页面设计」。也可以直接说「根据现有页面画出查词和收藏的入口，点进详情后分别回到哪？」。`/page-flow` 可单独调用，`/design` 遇到页面导图会自动接入。

点页面查看显示内容、操作条件、去向和各入口的返回位置。编辑后点「应用到导图」，入口和跳转设计同步更新。「将修改带回 /design」把差异交回对话。普通分组、原地操作和未确认的方向不会变成跳转。

上传导图转设计时，原图层级转为 Markdown，与页面说明和 Mermaid 跳转图一起通过审查后保存到**同一份设计文稿**。保留原附件。`no-save` 只在回复展示。交互导图使用 Node.js 20+，导图转写使用 Python 3.10+。不支持交互的宿主可直接用文字修改。

### 生成测试用例和训练集

直接说规则和想要的样例。给出数据结构时，沿用它的字段和类型。

```text
/test-cases 一次能借 1 至 5 本书，测两个端点和两侧刚越界的值。
/dataset 一次能借 1 至 5 本书，给图书管理员出 8 道借阅判断练习题，题目和参考答案分开，用 Markdown。
/test-data 数量在 1 至 5 之间才有效，输入参考 {"count": 2}。生成 4 条测试用例和 6 条 JSONL 训练数据。
```

[生成技能](plugins/software-development-framework/skills/test-data/SKILL.md)提供测试伪代码、含输入与期望结果及判断标准的 JSONL，或独立的 Markdown 题本和答案。要求两类都用 JSONL 时，测试用例也会保留结构化输入和预期。需要文件时说明保存位置，`no-save` 只在回复中展示。生成过程不会运行测试、启动训练或上传数据。

### 写毕业设计文档

```text
/graduation-docs no-save 依据任务书写开题报告，只保留范文中的栏目，逐栏给出可粘贴的纯文本。
/graduation-docs 按论文模板另存 Word 副本，结合测试记录续写测试结果，缺少证据的地方单独告诉我。
```

也可以直接说「按课题和学校表格起草任务书」。技能会区分计划与实际结果，写作本身不会启动开发或提交表单。

### 用 JitRL 训练愿望推断

内置[通用训练案例库](plugins/software-development-framework/skills/train/references/cases.md)，覆盖收藏词典、任务栏固定、输入预测、并发预约、报表导出、海上平台、采集任务和清理历史。8 个场景各有愿望、设计、开发前核对三道题，共 24 题，每题配一个变式和一个例外。无需联网下载或关联项目即可练习。

```text
/train cases
/train cases wish
/train case wish-01 no-save
/train case wish-01 variant no-save
/train case wish-01 exception no-save
```

每次梳理需求、设计或开发，Framework 会自动检索已安装题库中最相关的案例，每次最多两条。比如文本块自动合并遇到新增换行时，程序应自行定位差异。开发时要复现并修复定位错误，验证换行得到保留、正文修改落在目标位置。案例只用于查漏，当前需求和项目约定优先。Quick 也会查题库。

试答后可以说「复盘这道题」查看主问题的参考思路。题库和复盘不自动写入训练记录。只在项目明确、允许记忆且你评价了具体判断时，插件才会在本机更新该项目的训练经验。

### 创建和上传通用案例

用 `/train create` 现场出题，插件把案例保存在本机并返回编号。单独输入 `/train upload` 会列出可选草稿，选好后先预览，再确认提交。也可以直接附上一个或多个草稿编号。

```text
/train create wish 我写了一半的评论，切到别的页面后回来还想继续写。
/train cases local
/train upload
/train upload <草稿编号> no-save
```

**说法习惯仅保存在本机，按项目隔离。** 它们不会出现在投稿草稿列表中，不能通过 `/train upload` 提交到 GitHub PR。可用 `/experience` 查看、更正或忘记记录。

`/train create` 不会上传内容。`/train upload` 只为选定的草稿向 [Mryan2005/Doppo-Ginkaku](https://github.com/Mryan2005/Doppo-Ginkaku) 发起 PR，不会读取项目训练记录、自动合并或修改当前项目。加 `no-save` 可只看预览。审核合并并更新插件后，案例会出现在 `/train cases`。详见[案例贡献流程](plugins/software-development-framework/skills/train/references/contribute.md)。

### 通过反馈调整推断

用 [`$train`](plugins/software-development-framework/skills/train/SKILL.md) 教 Framework 哪些细节值得主动建议、哪些得先问、哪些不要擅自加入。可以直接说「我想训练你处理 `/wish` 时推断细节」，也可以连续几轮这样练习。

```text
/train wish 我想给词典加个收藏功能。你先试着推断细节。
收藏后能在哪里找到单词，这个建议很好。跨端同步不要直接建议开启，应该先问我。
/train wish try 我希望能收藏例句。
```

第一轮先试答，第二轮逐项反馈。第三轮换题只读检验。正常 `/wish` 会主动参考本项目同类情境，推断保留为建议或待确认项。用户已经说「只存本机」时不再追问同步。

接受一个判断记 +1，否决记 −1，未评价不计分。按 [JitRL](https://arxiv.org/html/2601.18510v1) 的方法在插件层用相似情境中的相对收益调整动作权重，详见[算法与反馈格式](plugins/software-development-framework/skills/train/references/training.md)。训练按项目与阶段隔离，不改模型权重。`/train design` 和 `/train dev` 分别练习设计取舍与开发前核对。`/train wish list` 查看反馈，`invalidate` 停用，`forget` 删除，`no-save` 全程不写入。

### 软件体检与优化设想

> @Software Development Framework 这个软件有哪些缺陷，程序上还能怎么优化？

用 `/analyze` 或 [`$analyze`](plugins/software-development-framework/skills/analyze/SKILL.md) 检查当前项目，也可以指定模块、改动或症状，例如 `/analyze 收藏失败时为什么仍显示成功？`。想找功能改进方向时，可直接问「哪些操作可以简化，值得增加什么功能？」。

体检按用户影响区分 **已证实缺陷、待验证风险、优化设想**。给出证据位置、触发条件和回归方法，说明改进的预期收益、代价和衡量方法。默认只在对话中报告，不运行或修改被检查的软件。选定后可用 `/wish` 整理初稿或 `/design` 细化方案。需要独立验收时使用 `/verify`。

项目地图提供[只读扫描命令](tools/project-map/README.md#软件体检)。Python 使用语法树和项目内导入关系，C/C++、Rust、QML 使用针对性文本匹配。其他语言可直接阅读源码。静态命中和未命中都需要结合实际行为核实。

### 审查一次改动

对 **@Software Development Framework** 说「review 一下这次改动」或向插件发送 `/review`。默认只读，分别说明隐私、安全的依据与缺口。设计和开发评审同样执行[这两项检查](plugins/software-development-framework/skills/software-development-framework/references/privacy-security.md)，语法通过不能代替它们。

### 从报错到修复

先说「保存超时后草稿没了，保存按钮也点不了，帮我看看原因」，插件会只读排查。接着说「修好，我要自己点重试」，它会沿用原场景，核实草稿是否保留、按钮能否再点、点击前是否发生了自动提交。

[故障修复](plugins/software-development-framework/skills/software-development-framework/references/bug-repair.md)会区分已复现的问题和原因推测。项目能生成 JUnit 时，可用[两份原报告](plugins/software-development-framework/skills/software-development-framework/references/dev-evidence.md#核验修复)核对同一测试在修复前失败、修复后通过。加 `--control` 可核对正常保存等相邻场景在两版都通过。跳过测试或启动失败不能证明复现了原问题。

比如「先搜 A 再搜 B，有时显示 A，修一下」。插件会[从用户操作取证](plugins/software-development-framework/skills/software-development-framework/references/runtime.md)，让 A 的响应晚于 B，再看页面最终显示哪个词。若只能测到服务端，界面仍标为待验。

「加快搜索，结果顺序不能变」会触发[性能对照](plugins/software-development-framework/skills/software-development-framework/references/performance.md)。在相同负载下逐个验证假设，分开报告测量波动、改善和是否达标。结果或副作用改变时停止比较。

### 敏捷开发

直接说要改什么，或使用 [`/agile`](plugins/software-development-framework/skills/dev/SKILL.md)。Codex 先动手，遇到需要你决定的问题就问，等待时继续不受影响的工作。你答复后它直接接着开发和验证，无需再发 `/dev`。

```text
/agile 词典搜索失败时保留输入，显示重试按钮，重试成功后更新结果。
```

例如，重试时用户已经改了搜索词。如果项目没有约定，Codex 会问你重试原词还是搜索新词，同时继续实现输入保留和失败提示。你回答「用新词」后，它会接着实现并补测这个场景。

默认不另写设计稿。改动按风险自动选档，涉及数据库、权限等高风险操作时仍执行严格检查。只想预览改动范围和验证计划可用 `/agile no-save`。希望先保存设计文稿再开发时用 `/quick-dev`。

### 快速开发

直接说「快速开发」并附上要求，也可以用 [`/quick-dev`](plugins/software-development-framework/skills/quick-dev/SKILL.md)。

```text
/quick-dev 词典搜索失败时保留输入，显示重试按钮，重试成功后更新结果。
```

1. **提要求**。沿用当前任务的确认项和修正。只有会影响结果的关键条件不明确时才提问。
2. **写入设计文稿**。按需求组织复用位置、伪代码、源码骨架和验收用例。通过语法和逻辑审查后，在每条需求目录保存并回读两稿，更新索引。
3. **接着开发**。开发代理核对文稿和修订后直接实现，独立验收者复测。交付文稿链接、代码变更、验证结果与缺口。

无需逐步输入 `/wish`、`/design` 和 `/dev`。项目要求的人工审批仍然生效。文稿没保存成功或发生变化时暂停开发。`/quick-dev no-save` 只在对话中展示草稿。仅需低风险小修且不需要文稿时可用 `/dev quick`。

### 预估 Token 并安排 Agent

可以直接问「估一下这几项任务各要用多少 Token，怎么分给 Agent，先别开发」。Framework 会只读核对范围，逐项给出档位、依据和分工。开发时默认在内部估算，无需手动选档。

风险决定检查范围，复杂度决定推理强度，预估用量决定分批方式。仅在未传 `--risk` 和 `--complexity` 的兼容调用中按下表分配推理强度。

| 预计消耗 | 兼容模式推理强度 | 例子与分工 |
| --- | --- | --- |
| **Less Token** | High（`high`） | 修改收藏按钮提示语。先检查按钮显示和触发条件，省去与文案无关的同步测试。 |
| **More Token** | `xhigh` | 调整收藏同步逻辑。分批测试改动和直接调用方，保留同步冲突、失败恢复与跨端联调，省去等价输入的重复组合。 |

`/dev` 和 `/agile` 按[一个任务，一个独立 Agent](plugins/software-development-framework/skills/dev/SKILL.md#一个任务一个独立-agent)分工。比如，原 Agent 正在做词典收藏，你说「顺便修一下设置页的错字」，它继续开发收藏，另一个 Agent 同时改设置页。你补充「取消收藏后保留列表位置」，仍由原 Agent 处理。

保留原会话、进度和未提交的改动。任务有前后依赖、写入冲突或没有空闲 Agent 时，只让受影响的工作等候。Quick、Standard、Rigorous 保留各自的必检项，验收与同批所有实现者隔离。

开发只按获准的设计修订和小节实施。原本没有设计稿时，直接做你明确提出的内容，缺少关键决定才问。例如，只改收藏页的按钮文案，就保留设置页和全局主题。涉及界面或可能跨模块时，[改动范围检查](plugins/software-development-framework/skills/software-development-framework/references/dev-evidence.md#改动范围)会对照开工时的实际文件，保留未提交改动的依据。评审另查共用样式和组件的其他页面。确需超出范围，先问你。

默认固定宿主可用的最强适用模型。独立评审默认请求 `gpt-6.3-astra`，可由协调者按主机支持情况用 `SDF_MODEL` 指定本次型号。不会为了少用 Token 自动换小模型。评审使用隔离会话，不改全局配置。仅有请求参数不能证明实际用量，宿主提供完整数据后才[按成功交付统计](plugins/software-development-framework/skills/software-development-framework/references/eval.md#用量汇总)。

从需求和真实调用中找可能破坏现有行为的条件，按[反例与对照](plugins/software-development-framework/skills/software-development-framework/references/design-acceptance.md#反例与对照)复用已有验收。比如保存响应迟到时检查新草稿是否还在，同时验证正常保存。已确认且在授权范围内的缺陷由开发阶段修复。独立验收分别重跑两种情况。

[按符号读代码](plugins/software-development-framework/skills/project-map/references/symbols.md)支持 Python、TypeScript、TSX。先看签名与调用线索，核对版本后展开原文。同名候选和未解析的引用需要回查。长日志可以[先看异常和行号](plugins/software-development-framework/skills/software-development-framework/references/dev-evidence.md#读取长输出)，保留完整证据。

需求清单有可信上版时，`/wish` 和 `/design` 可只读本轮变化，交付前仍逐项核对。`/dev` 的 [`--brief-dir`](plugins/software-development-framework/skills/software-development-framework/references/dev-evidence.md#可执行验收) 让模型先看计数与问题，原始测试日志、JUnit 和完整回执保存在项目外，供复查与验收。

`/dev` [默认不新建测试文件](plugins/software-development-framework/skills/software-development-framework/references/dev-evidence.md#测试脚本取舍)。改文案就核对实际显示。修复收藏重复时，先复用收藏测试，缺少回归保护再在原文件补重试用例。一次性排查不在项目里留下脚本。确需新文件时按模块和运行环境组织，避免每条需求各写一个。

两档都可[按影响筛选自测](plugins/software-development-framework/skills/software-development-framework/references/dev-evidence.md#按影响筛选自测)。项目地图沿 Python 和 SQL 依赖、Java/Kotlin 导入与符号、Go 同包引用、JS/TS 相对导入和 C/C++ 相对头文件查找候选测试。用户指定、项目必跑和已批准的用例始终保留。Rigorous 和独立验收覆盖全部受影响路径。失败或范围不明时定向补查。仅在创建新版本且候选提交固定后，按发布要求安排全仓回归。

没有可比用量记录时只报档位。有至少两次同项目、同类任务的完整实测，才显示包含主会话、子代理和返工的历史最小值至最大值。若宿主无法切换推理强度，会说明限制。详见[预估依据](plugins/software-development-framework/skills/software-development-framework/references/project-context.md#任务-token-预估)和[Agent 调度](plugins/software-development-framework/skills/software-development-framework/references/engineering-team.md#按预计用量安排-agent)。

### 自动选择开发模式

启用 `$software-development-framework` 后，直接说要改什么，也可以用 `/dev <任务>`。Framework 先看相关入口和调用方，根据影响范围、修改风险和项目复杂度选档。只有修改请求进入开发，`/wish`、`/design` 和只读请求保留原来的范围。

| 模式 | 适用场景 | 工作流程 |
| --- | --- | --- |
| **Quick** | 文案、局部小修复、简单调整 | 定位 → 修改 → 针对性验证 |
| **Standard** | 普通功能开发 | 需求 → 简要设计 → 开发 → 独立验收 |
| **Rigorous** | 核心业务、数据库、并发、大规模重构 | 完整设计 → 多代理审查 → 开发 → 隐藏测试 → 独立验收 |

也可直接指定本次模式。

```text
/dev quick 修复按钮文字
/dev standard 增加词典收藏功能
/dev rigorous 重构整个订单支付系统
```

开发与最终验收使用不同会话。Quick 只做针对性复核。Standard 在验收前另设需求审查。Rigorous 还隔离设计审查、隐藏测试和源码审查。[角色分工](plugins/software-development-framework/skills/software-development-framework/references/engineering-team.md)由宿主执行，缺少独立会话时明确标出未验收项。自动模式发现影响扩大时会升档。手动选择优先，仍遵守项目已有审批和必检要求。[选择规则、例子与验收](https://github.com/Mryan2005/GPT-Skill-Software-Development-Framework/wiki/Development-Modes)

### 核验需求与评估准确率

在 Codex 中向 `$software-development-framework` 发出请求。以下命令由 Skill 解释。

```text
/verify 逐条核对刚才的词典需求，列出实际操作、结果和漏测项
/eval 用词典联想样例对比原生 Codex 和启用本插件后的准确率
/eval 对固定的三项历史变更做四组多轮盲测，计入所有子代理和返工的 Token
```

- [`/verify`](plugins/software-development-framework/skills/software-development-framework/references/verify.md) 由独立验收者从原始要求和当前源码找反例，重跑对应断言及受影响的回归测试。只读回放旧报告时 `delivery_verified` 为 `false`。单独核验不改实现。
- [`/eval`](plugins/software-development-framework/skills/software-development-framework/references/eval.md) 保留[两组配对](benchmarks/dictionary)，新增[四组校准套件](benchmarks/calibration)。固定题面、版本、模型与预算，追踪完成率、首次验收、隐藏测试、回归、重复代码、返工、总 Token 和错误完成声明。质量相当时节省 20% Token 是待实测目标。[使用方法与限制](https://github.com/Mryan2005/GPT-Skill-Software-Development-Framework/wiki/Verification-and-Evaluation)

### 查找和修订需求

直接说“找一下收藏的设计稿”或“查这个任务的 R001”。[检索](plugins/software-development-framework/skills/software-development-framework/references/requirement-drafts.md)默认只查 `docs/requirements/INDEX.md`，返回最多 3 条短摘要、修订和位置。点目录链接或按行号读相关小节，需要时再跟进依赖。

每条需求一个文件夹。例如 `docs/requirements/<任务UUID>/R001/` 下，`/wish` 在 `wish.md` 中先写需求分析，再写初步设计。`/design` 把建模和详细设计写入同目录的 `design.md`，经审查后保存。大任务可在任务与需求之间加一层功能模块。同一目标的更正和补充优先修订原稿，只有需要独立展开的新设计才另建需求目录。

### 从已有代码还原设计稿

在已有项目运行 [`/init`](plugins/software-development-framework/skills/init/SKILL.md)，缺少等价设计时，默认从现有文档和代码反推产品定义、业务流程、需求分析与详细设计，并建立索引。已有人工文档保持原样，空项目不生成占位稿。`/init no-save` 只预览。

旧合稿仅在指定文件并要求拆分时另存，原文保留。也可选择检查、只补缺失部分或按新版架构重写。用 `/init rewrite docs/design.md no-save` 预览，逐项关联旧稿并标出与源码的差异。

新项目可直接描述想法，或用 `/product` 梳理定位。只想知道已有程序做什么、谁在用、负责到哪里，可用 `/init check product`。它会区分文档目标和代码现状，标出冲突与待确认项。完整初始化通过审查后，项目共用一份 `docs/requirements/product.md`，可从需求索引直接打开。

用 `/init check business` 只读查看参与者、业务对象、触发条件、规则、例外、结果和源码依据。每条业务流程在 `docs/requirements/<任务UUID>/B001/business.md` 这样的独立文件中保存一次。多条需求可引用同一流程，按流程编号或需求编号都能找到对方。

业务建模后，`/wish` 反推需求并检查已有文档和实现之间的差异。只想看需求和问题清单时用 `/init check wish`。它会列出源码依据、疑似重复或冲突、未关联的入口和需要核实的异常场景。已有稿保留原文，推断的产品意图仍待确认。

| 阶段与文件 | 以词典收藏为例 |
| --- | --- |
| `/product` 产品定义 · `product.md` | 读者通过词典查词和回看收藏，词条由外部编辑系统维护。 |
| `/business-model` 业务建模 · `business.md` | 从发起收藏到列表读回，标明参与者、业务规则、异常结果及相关需求。 |
| [`/wish`](plugins/software-development-framework/skills/wish/SKILL.md) 需求分析 · `wish.md` | 谁在什么场景收藏词条？重复点击、保存失败时应看到什么结果？ |
| `/wish` 初步设计 · `wish.md` | 从词条页发起收藏，在收藏列表查看。说明两个页面和收藏服务的分工、失败后的去向与取舍。 |
| [`/design`](plugins/software-development-framework/skills/design/SKILL.md) 建模 · `design.md` | 描述用户、词条和收藏记录的关系，明确收藏状态如何变化、失败后保留什么。 |
| `/design` 详细设计 · `design.md` | 写清接口、数据写入、异常分支、行为伪代码、源码骨架和验证重复点击与失败的用例。 |

每节标注源码位置，推测的产品意图和无法证实的行为单列待确认。稿件经独立语法与逻辑审查后才保存。详见[反推流程](plugins/software-development-framework/skills/init/references/as-built.md)。

### Framework Approvals

在使用插件的项目中运行 [`/init`](plugins/software-development-framework/skills/init/SKILL.md)，选择个人模式、团队模式或暂不接入。可以直接说 `/init 按团队模式接入 Framework Approvals`。仅请求审批时，只在所选项目补齐审批配置和适配该项目测试的工作流。测试入口待定时只生成配置。加 `no-save` 可预览。

**Doppo-Ginkaku 仓库只提供模板。** 安装插件或提交、合并插件源码不会启用审批。未接入的项目沿用自身的合并规则。

启用项目的 GitHub App 后，在 PR 的 Checks 中查看 **Framework Approvals / Merge Gate**。个人项目对公共接口、迁移、权限、核心架构和规则变更要求作者点击「确认此版本」。团队项目按风险默认需要 0、1 或 2 位合格评审者。必要检查失败、超时或证据缺失均阻止放行。新提交需要重新核验。

| 请求 | 用途 |
| --- | --- |
| `/merge policy` | 读取目标分支的项目规则。 |
| `/merge check` | 本地预检已提交的变更、风险、架构和复用。 |
| `/merge review` | 请求 App 对最新 PR 重新审查。 |
| `/merge status` | 查看对应版本的检查结果、批准人数及阻塞原因。 |
| `/merge` | 获授权后按项目实际规则合并。要求 Merge Gate 的项目还需核实 Ruleset 绑定与当前版本的检查结果。 |

[团队模式模板](plugins/software-development-framework/skills/software-development-framework/assets/approvals/team.yml) · [个人模式模板](plugins/software-development-framework/skills/software-development-framework/assets/approvals/personal.yml) · [GitHub App 与 Actions 部署](tools/framework-approvals/README.md) · [命令说明](plugins/software-development-framework/skills/software-development-framework/references/merge.md)

安装插件只提供命令和本地预检。要真正限制 GitHub 合并，需独立部署 App、安装测试工作流并启用绑定该 App 的必要检查。开发代理不持有签发权限。已提交的 `/verify` 报告仅作参考。

### 对照指定对象，确定开发方向

```text
/wish 对照旧版规范和这张截图，只看断网重试。还差什么，先做什么？
/design 先解决重试要重新输入的问题，成功路径不变。给出改动顺序和验收用例。
```

也可以直接说「和这个项目比，哪些差距值得补」。`/wish` 和 `/design` 都会先在对话里[列出差距和可选做法](plugins/software-development-framework/skills/software-development-framework/references/reference-comparison.md)，说明本项目差在哪里、对方怎么做、借哪一部分有用、代价是什么。可以多选或只取一部分，例如「要 1 和 3，2 暂缓，保留现有布局」。开发方向按选择确定，未选项不进入实现。只想看结果可加 `no-save`。

### 开始设计

`/wish` 先明确用户目标、约束、范围与可观察的结果，再提出总体流程和模块分工。`/design` 沿用同一需求编号，先建模，再细化实现和验收。只想看其中一步可直接说“只分析需求”或“只建模”。已有明确需求也可直接用 `/design`。实施时用 `/dev`。各阶段沿用同一份需求清单，逐条保留答案、限制和例外。允许保存时在项目外记录引导过程，`no-save` 在回复中展示完整清单。UML 以文本围栏保存在设计 Markdown 中。

例如「只把超时改成 45 秒」会保留其他限制。有上一版清单时可[只看本轮变化](plugins/software-development-framework/skills/software-development-framework/references/intake.md#只读取本轮变化)。详细设计中的每个验收用例都要能回指确认需求。已绑定任务修订的交接包在修订变更后失效，即使用户后来把原文改回去也需重新核对。

[项目地图](plugins/software-development-framework/skills/software-development-framework/references/project-context.md)贯穿开发。`/wish` 定位已有能力，`/design` 把入口、复用位置、调用方和回归范围关联到需求，`/dev` 动手前复核源码版本和真实调用链，`/verify` 根据最终差异回查受影响的旧入口。允许保存时在项目外按内容增量索引 Python 与 SQL。Quick 只取摘要。独立验收从当前源码重建。日常开发无需生成 3D 网页。

[质量变化报告](plugins/software-development-framework/skills/software-development-framework/references/quality.md)对照开发前后的重复代码、循环依赖和复杂函数，标出需要核对的变更范围、复用点和遗留风险。自动指标主要覆盖 Python，其他语言使用项目工具补证。

保存设计前核对需求覆盖，并通过独立语法与逻辑审查。检查入口需要 Python 3.10 或以上，SQL 检查另需安装随 Skill 提供的依赖，独立审查需要可运行且能登录的 Codex CLI。[独立审查与环境要求](plugins/software-development-framework/skills/software-development-framework/references/syntax-review.md)

用 `$agent-rules` 维护项目共享规则及其适用范围。独立审查使用专属配置和隔离会话。[Agent 规则 Skill](plugins/software-development-framework/skills/agent-rules/SKILL.md)

### 项目主题和开发经验

可以直接说「参考现有阅读 App 实现书架和详情页，保留我们的品牌色」。`/wish` 记录参考对象和借鉴范围，`/design` 将它们对应到目标页面。只有 `/dev` 实现界面时才按需搜索 [UI Notes 截图库](https://uinotes.com/pin) 或用浏览器查看截图。`/theme` 不触发检索。

用 [`$theme-design`](plugins/software-development-framework/skills/theme-design/SKILL.md) 描述项目界面的配色、字体、间距和明暗模式。Framework 也识别 `/theme show`、`preview`、`set` 和 `reset`。预览只展示方案，设置只修改本地偏好。`/wish` 保留视觉目标，`/design` 将采用的[主题配置](plugins/software-development-framework/skills/software-development-framework/references/design-theme.md)和组件映射写入设计并检查文字对比度。`/dev` 使用已审查的版本。

Framework 借鉴 [JitRL](https://arxiv.org/html/2601.18510v1) 的相似经验检索与相对收益排序，按项目分别记录**需求、设计、主题、架构、编码、调试、测试、性能和 Token** 九类反馈。`/wish` 可回查曾经漏掉的条件，`/design` 可查找引发重复实现的决策，`/dev` 可用已复现的故障补回归用例。每次按阶段最多返回三条线索，Quick 默认跳过。当前需求和项目证据优先。

每次开发收尾时，协调者把有复用价值且已验证的结论逐条存入[项目知识库](plugins/software-development-framework/skills/software-development-framework/references/knowledge.md)。可直接问「上次处理换行错位用的是哪个函数？」。需求、设计和开发阶段默认按标签或路径检索，最多带回两条摘要，需要时再按编号取证。关联文件变化后自动停止推荐。知识库按项目保存在本机，`no-save` 不读写历史。

开发中切换模块、排查新报错、补测试或优化性能时，协调者先复用已有结论，再按需查询新线索。可用 `--seen 编号@修订` 省略当前上下文已有的摘要。源码变化后重新核实。

每条[项目经验](plugins/software-development-framework/skills/software-development-framework/references/design-experience.md)都要有来源、适用范围和实际结果。性能和 Token 还需同条件前后实测和质量核对。可用自然语言查看、更正、停用或删除记录。过期或已停用的记录不再参与推荐，旧记录补齐依据后才能使用。

经验与主题偏好分别保存在本机 Codex 状态目录，独立克隆和工作树互不共享。重置主题会保留经验。`no-save` 不写入。独立评审、隐藏测试和对照评估不读写历史，分数不参与验收或审批。插件不训练模型。

### 查看已有项目的架构

输入 **`/project-map text`**，也可以直接说「根据现有代码和项目知识建立文本框架」。Codex 对照项目文档、已确认设计和地图中的业务说明，在同一版本上生成三份可分别维护的 Markdown。冲突处并列标明来源与源码现状。未确认的草稿不作为现有能力。

| 文件 | 回答的问题 |
| --- | --- |
| `系统架构图.md` | 请求从哪进入，模块如何关联，数据流向哪里？用文字与箭头表示，无需图形工具。 |
| `模块职责.md` | 各模块负责什么、由谁使用、依赖哪些组件，源码在哪？ |
| `接口契约.md` | 有哪些入口，接收和返回什么，失败或写入会产生什么结果？ |

默认保存在项目外。`/project-map text --output docs/架构` 可指定目录，遇到不同内容的同名文件会保留原件。`/project-map text no-save` 只在对话里显示。[知识来源、差异核对与覆盖范围](plugins/software-development-framework/skills/project-map/references/text-framework.md)

在项目会话输入 **`/project-map`** 或 **`/project-map html`**，Codex 就会扫描当前项目，直接返回可打开的 `project-map.html` 链接。也可以使用 [`$project-map html`](plugins/software-development-framework/skills/project-map/SKILL.md)。网页内嵌查看器和数据，双击即可离线浏览，无需启动服务。

```text
/project-map
/project-map 2d
/project-map html --view 2d --output docs/项目地图.html
/project-map 把 ./web、./api 和 ./shared 画在同一张地图里，点项目或箱子后再显示箭头
/project-map 生成带业务流程图和「快速了解」导读的 HTML
```

**[多项目地图](plugins/software-development-framework/skills/project-map/references/multiple-projects.md)** 保留各项目的房间、同名对象和源码位置。地图打开时隐藏关系线。点击侧栏的项目名查看跨项目关联，点击箱子只看该对象的直接关联。3D 视图中，楼间地铁连接项目车站，楼内箭头连接对象。双击楼名聚焦，点击轨道查看依据。右键选择「数据传输」，跨项目路径可播放列车演示。2D 箭头从使用方指向依赖方，例如前端调用文件 → 后端 API。点空白处或按 Esc 收起。方法和路径匹配多个 API 时标出歧义，待核实后再补线。

Android 模块采用[Android 项目架构地图标准](plugins/software-development-framework/skills/project-map/references/android-map.md)。Codex 核对页面、流程、数据与实现后整理地图。选择 L4 页面，在详情侧栏切换已有布局和语言、放大查看。L3 只展示业务流程。L2 集中展示 SQLite、JSON 和多语言资源。非界面的 Java/Kotlin 实现归 L1。预览使用本地静态材料，缺失时注明原因。

在网页右上角切换 **3D 模型、2D 平面、依赖表**。默认打开 3D。输入 `/project-map 2d` 可直接从平面图开始，无需 WebGL。平面图按楼层和房间分组，支持拖动平移、滚轮缩放。点击对象才显示有方向的依赖线。切换视图时保留当前选择。

在 **2D 平面或 3D 模型** 中，右键任意楼层的箱子，选择 **数据传输**。L4 界面接口、L3 业务逻辑、L2 数据访问和 L1 基础设施都能作为查看入口。依赖表中也可以右键名称。选择实体、DTO 或数据类，按业务流程查看路径，例如 `API → 请求处理函数 → 服务方法 → 仓库方法 → 数据表`。字段列表给出类型，有明确映射时还显示表名。

**点击传输路径中的任一卡片**，下方会显示该节点的说明和这条路径上相邻的传入、传出记录。例如，点服务方法可以看到它从哪个仓库取得数据，又把结果交给了哪个处理函数。点箭头查看单次传输的依据，点「在地图中定位」回到选中的箱子。

选中 **L4 API** 后，点「API 调试」旁的「数据传输」即可查看当前接口的链路。调试窗口顶部也有同一入口，关闭传输图即可继续编辑。

接口的主路径从 API 开始，按请求顺序显示 `API → 处理函数 → 后续调用`。返回结果在下方查看，点击箭头可核对数据实际的传递方向和源码位置。

只传编号的接口也可以沿路径追踪。例如 `DELETE /items/{id} → 控制器 → 服务 → 仓库 → 数据表`。路径下方单列有依据的返回结果，例如 `HTTP 204 · 无响应体`。同一张表参与多个业务流程时，可按流程切换。只有定义时，仍可打开节点卡片查看已有字段、约束和源码位置，图中不画未经证实的箭头。

自动识别覆盖 Python 结构化对象、明确绑定的路径参数及其直接传参，以及能与唯一接口契约匹配的 JS / TS `fetch` 和 `axios` 调用。其他技术栈和数据库操作可通过[源码标注](plugins/software-development-framework/skills/project-map/references/object-transfers.md)补充。图上展示静态关系，不采集运行时数据。

直接生成使用源码中的静态证据，默认保存在项目外，与带讲解的默认导出分开。指定 `--output` 时写入选定位置。需要业务解释时，Codex 结合源码补充讲解。点顶部的 **快速了解** 打开独立子页面，选择问题查看简答、阅读路线和相关源码。只问调用方或影响范围时可以直接查证。

完整地图和「快速了解」共用一个离线 HTML。可在地址末尾加 `#quick-start` 直接进入导读，也支持只监听本机的实时预览。大项目先按功能房间汇总。`no-save` 只在回复里给出分析。

地图上方的搜索栏可按类型浏览全项目，也可以按 `/` 或 `Ctrl/Cmd + K` 直接输入名称、路径或业务词。「接口」同时查 API 和外部句柄。选「函数」可直接查处理函数。类、方法、属性、包、流程、数据表和导读也能单独查找。用 ↑ ↓ 选择结果，按 Enter 打开详情。

三维模型从上到下依次展示界面接口、业务逻辑、数据访问和基础设施。API 和外部应用通过句柄调用的接口分区展示。只有发现窗口消息接收分支或接收实例句柄的库导出函数，才显示「接口句柄」房间。数据库连接、文件流等内部资源留在业务说明中，所有包只摆在底层。点击门牌可进入对应的小房间。点击箱子后出现关联线，其他箱子淡化。详情中的「相关代码」按文件列出用途和行号，支持复制位置。导出时可关联公开 GitHub 仓库的固定提交，点击即可跳到对应源码行。表详情以分行的 `CREATE TABLE` 展示字段和约束，可复制 SQL。没有 WebGL 时可使用 2D 平面或依赖表。

选中接口，在详情中点 **API 调试** 打开双栏窗口。顶部填写服务地址，路径会随参数更新。左侧按行填写查询参数、请求头，取消勾选即可临时停用。请求体支持 JSON 校验和格式化。点 **发送** 或按 `Ctrl / ⌘ + Enter`，在右侧查看 HTTP 状态、耗时、响应体和响应头，可以切换到原文并复制。写请求可能修改服务数据，取消等待不会撤销已发送的操作。

按 `Esc` 或关闭窗口回到原来的地图位置。重新打开当前接口可以接着编辑，切换到其他对象会清除调试内容。请求草稿和响应不会写入导出文件。

设计稿和 `/project-map text` 中的泛流程图和细节流程图统一使用 Markdown 内嵌 Mermaid，两图相同时只写一次。离线地图可点击「复制 Mermaid」获取当前层级的代码块。

点开三层的业务流程，按箭头查看处理步骤、条件分支和结果。点击节点可查看说明、源码行号和相关对象。选择「放大查看」可缩放流程图，沿分支逐步核对失败、重试和汇合路径。

自研包详情可切换查看各个类的用途、父类、属性和方法签名。点击成员或搜索 `类名.成员名` 展开用途说明。方法区分直接调用者和回调等函数引用，属性列出谁读取、写入或修改内容。点调用方可继续查看对应成员，点行号可在「相关代码」中定位。静态分析可能遗漏运行时才确定的调用。

解析需要 Python 3.10+ 和 [项目地图依赖](plugins/software-development-framework/skills/project-map/scripts/requirements-map.txt)。默认只读本地文件，明确选用公开发行版时可补充 PyPI 元数据。通用命令行扫描器对 Java 仅补充显式 JPA 表映射，C/C++ 仅用于补充句柄接口。导出文件包含代码位置和表结构，分享前请核对内容。[使用方法及限制](https://github.com/Mryan2005/GPT-Skill-Software-Development-Framework/wiki/Project-Map)

## 反馈

在 Codex 中说「报告SoftwareDevelopmentFramework插件问题」，可获得供检查和编辑的公开反馈草稿。也可从表单选择问题报告或功能建议。[GitHub Issue 表单](https://github.com/Mryan2005/GPT-Skill-Software-Development-Framework/issues/new/choose)

## Wiki 文档

[`wiki/`](wiki) 是 [项目 Wiki](https://github.com/Mryan2005/GPT-Skill-Software-Development-Framework/wiki) 的 Git 子模块。主仓库记录对应的 Wiki 提交。

首次克隆时一并检出文档：

```sh
git clone --recurse-submodules https://github.com/Mryan2005/GPT-Skill-Software-Development-Framework.git
```

已克隆主仓库时，在仓库根目录运行：

```sh
git submodule update --init wiki
```

需要升级主仓库记录的 Wiki 版本时，运行 `git submodule update --remote wiki`，检查新的文档提交并提交更新后的 `wiki` 引用。

## 许可

本仓库以 **GNU Affero General Public License v3.0 only** 发布。SPDX 标识为 `AGPL-3.0-only`。完整条款见 [LICENSE](LICENSE)。三维查看器内嵌的 Three.js 保留其 [MIT 许可声明](plugins/software-development-framework/skills/project-map/assets/three.min.js)，可用[构建脚本](tools/project-map/build.sh)重建。

该许可适用于本 Skill 及其版权法意义上的派生作品。使用 Skill 开发独立的项目时，项目仍按其自身的许可证分发。
