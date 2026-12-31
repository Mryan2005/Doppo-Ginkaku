# 恢复任务与开发自测

协调者在目标项目根目录执行。将 `SCRIPTS` 设为[共用脚本](../scripts)的绝对路径。状态只在本项目、指定范围内查询，不加载聊天、经验库或其他项目。隔离评审和验收角色不读取进度。待办总览直接用[对话内看板](#对话内看板)。文字查询和 `no-save` 只用以下读取命令，不生成文件。

```sh
python3 -B "$SCRIPTS/design_intake.py" --project "$PWD" status
python3 -B "$SCRIPTS/design_intake.py" --project "$PWD" status "$TASK" --brief
python3 -B "$SCRIPTS/design_intake.py" --project "$PWD" status "$TASK"
```

无任务返回 `unknown`，只有一个时返回其进度，多个时列出 `candidates`，不能按最近时间代选。根据用户原句、任务 UUID 和来源消除歧义。查询不重放保存、测试、合并、发布或投稿。继续执行前先复核本轮授权、有效范围和项目必检。

- 先用 `--brief` 取状态和待办计数、变更与失效 ID，不回传原话。存在[独立备选](intake.md#更正、拆合与撤回)时，`advisory` 列出其 ID，`counts.advisory` 单列数量，`counts.pending` 只计算其余未决项。需要定位具体原因时再读完整状态。
- `items` 保留原句、有效决定与依赖，`changes` 比较上一修订。更早的变化用 [清单](intake.md) 的 `show TASK --since REV` 和 `impact TASK --since REV`。先处理 `todo` 中阻塞下游的待定项。
- `repository` 给出当前 Git 分支和提交，非 Git 项目为空。逐项查 `evidence[ID].checks` 的开发检查和 `independent` 的历史验收。无记录为 `unknown`。遇到 `stale` 看 `reason` 和 `previous_state`。仅影响其他需求的清单变更不抹掉本项历史。清单升版后重新核实授权与交接，重新自测和验收。项目地图的依据改变时，`context_changed` 标明最近修订的变化，期间改后还原也会使旧证据过期。
- 核对指纹 `reference` 对应的本轮原始材料。查询只提供进度线索，`delivery_verified`、`scope_verified` 始终为假。历史通过不免除任何新验收。

## 对话内看板

从当前项目和已确认范围直接生成本轮回复的内容。使用宿主的 `visualize` 对话渲染约定。`VIS_DIR` 取本线程在可写根目录列出的可视化目录，没有时用宿主明确支持的项目外工作目录。不要猜测线程 ID、写入项目、调用浏览器或启动服务。

```sh
python3 -B "$SCRIPTS/design_intake.py" --project "$PWD" kanban --inline-dir "$VIS_DIR"
```

- 看单个完整任务时在 `kanban` 后传 UUID。指定版本、分节或多个编号时先核实范围，只将选中条目交给 `--checklist -`，不叠加 UUID。项目总览按本项目各任务分别读证据，同号不互认。只问阻塞加 `--lane blocked`。查询不能转为继续开发。
- 没有登记任务时只查根目录与 `docs/` 中的 TODO、TASKS、ROADMAP Markdown 清单。指定清单用 `--checklist docs/计划.md`。只追踪部分范围或没有清单时，可把本轮从明确计划和实际依据逐条核实的待办通过 `--checklist -` 送入标准输入，用 `## 待办`、`## 有阻塞`、`## 待复查`、`## 待验收` 与 `- [ ] 内容（文件及行号）`。不把示例、勾选、分节通过或未查到任务当作交付完成。无依据保留未知。
- 返回的 `inline` 是本轮对话内容引用所需的绝对路径和宽模式。按宿主约定在最终回复中单独一行原样嵌入，只显示看板。若宿主不支持交互显示，省略 `--inline-dir`，直接在回复里排四列 Markdown。超出内嵌容量按任务拆分，不漏项。不上传任务数据。

## 按风险规划

```sh
python3 -B "$SCRIPTS/engineering_team.py" --mode standard --token-load less \
  --complexity low --risk high --required-test tests/test_orders.py
```

同时指定复杂度和风险。两者均可取 `low`、`medium`、`high`、`unknown`。复杂度低或中用 high 推理强度，高或未知用 xhigh。风险低保留直接测试，中补直接调用方，高或未知保留[全部受影响候选](dev-evidence.md#按影响筛选自测)。两项中只给一项，另一项按未知处理。Token 档位只决定分批。完整可比的实测不足两条不报数值。两项全省略时保留[旧版规划](engineering-team.md)。有地图时用 `--context "$CONTEXT"` 替换 `--token-load less`。清单不全时先核实缺口，原有必检、Rigorous 和独立验收的检查范围不缩减。

## 可选开发自测

仅在已授权开发及本地保存时使用。开发会话从当前公开交接读取任务、修订和需求。下面以 pytest 为例，替换成项目实际命令和 JUnit 选择器。映射和计划只列授权内已确认、前置已解决的需求。重复 `--snapshot` 列全实现、依赖、测试、配置和夹具。使用项目内常规文件，拒绝链接和越界。外部工具版本、数据或运行条件变化时更换 `ENV_ID`。

```sh
python3 -B "$SCRIPTS/dev_self_test.py" --project "$PWD" --task "$TASK" --revision "$REV" \
  --handoff "$HANDOFF" --handoff-sha256 "$HANDOFF_SHA256" --developer "$DEV_SESSION" \
  --session "$DEV_SESSION" --environment "$ENV_ID" --requirement R001 \
  --selector 'tests.test_orders#test_small' --snapshot orders.py --snapshot tests/test_orders.py \
  -- python3 -B -m pytest -p no:cacheprovider tests/test_orders.py --junitxml={junit}
```

有交接时传入当前封条并使开发者与会话一致。只在独立任务直接获准且没有设计交接时，才用 `--standalone` 替换交接行。限定范围内不得用它绕过授权。

同一条命令覆盖多个需求时，把 `--requirement` 和所有 `--selector` 换成 `--mapping "$MAP"`。映射文件按需求列出本次实际检查的 JUnit 选择器，如 `{"R001":["tests.test_orders#test_small"],"R002":["tests.test_orders#test_limit"]}`。要求每个选择器能唯一定位相应断言。参数化行为用不同的测试名。命令只执行一次，`requirements[ID].tests` 返回逐项观察，`state` 和退出码反映本批结果。非零退出、报告异常或映射外未通过项（见 `unmapped`）会阻止整批通过。映射内漏测、跳过、歧义和失败逐项保留，本批返回非零。

分批检查时可加 `--plan "$PLAN"` 登记本修订预期检查，例如 `{"R001":{"linux":["tests.test_orders#test_small"],"mac":["tests.test_orders#test_small"]}}`。环境键对应 `--environment`。未跑项显示为 `outcome=planned`、`state=incomplete`。计划只增加待查项，不启动额外命令。省略或缩小计划不会清除本修订已有记录。

恢复时按需求、选择器和回执中的环境摘要 `environment_sha256` 看最近一次结果。在相同环境下补跑同一选择器，通过后才会清除该项失败或缺测。所有已登记项都有效且通过时，需求才显示 `self_test_passed`。检查范围还须对照项目和用户必测清单，工具无法判断未声明的断言。

只改其他独立需求时，本项的失败和缺测继续保留。新修订开始补测后，同一需求里仍沿用旧版通过结果的检查标为 `stale`。本项、前置、保护关系或项目依据有变时，在下次登记时按新契约重建该项检查集。旧格式记录不能复用。使用原单项命令实跑，且原有调用指纹、交接和选择器均匹配时，才会替换对应的旧记录。

默认实跑，`--force` 也强制实跑。仅额外且等价的开发检查可显式加 `--reuse`。同项目、任务、清单修订、交接指纹、整批映射和计划、会话、环境、命令及文件快照均相同，且各项来自同一次完整通过的执行时，才会返回 `reused=true`。失败、跳过、缺测或中断后重新执行。动态依赖不明、强制复跑或需重复采样时禁用复用。正式[公开验收](dev-evidence.md)、隐藏测试和[独立重跑](verify.md)始终各走原流程。

协调者仅在获准保存时，指定本轮独立验收的原始 JSON 登记历史。保留原始报告供复核。登记时核对独立重跑生成的 `stability.basis_sha256` 与当前分支、提交、文件身份和项目地图。缺少该依据的旧报告仅供查阅。回放、跨项目、过期和范围不符的报告会被拒绝。重新登记不会让旧报告恢复有效。

```sh
python3 -B "$SCRIPTS/design_intake.py" --project "$PWD" record "$TASK" "$REV" --verification "$REPORT"
```

互不重叠的需求可以同时自测。执行前整批标记未完成。期间同一需求出现更新，或清单、源码快照、映射、计划等发生变化时，拒绝整批旧结果，按最新条件重跑。

本地记录在清单目录的 `progress/` 子目录。保存文件标识、摘要和状态，不存命令原文、环境值、测试日志或验收评语。协调者仍须核实会话身份和原件来源。脚本不会据此批准、启动或恢复外部操作。
