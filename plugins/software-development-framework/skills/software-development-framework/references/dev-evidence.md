# 验收证据与独立评审

## 改动范围

先核对任务、设计修订和获准小节。原本无稿且未指定依稿时，按用户的明确要求执行和续办。协调者根据实际入口列出本任务可写的**具体文件**，含新增、删除、改名两端及确需改动的测试。读取、复用、测试或出现在依赖图中都不授予写入权限。同文件内也要限定到获准的控件与行为。

改 GUI 或可能跨模块时，在**仓库根目录**核对原有差异和归属，覆盖同仓其他模块。并行写入先[分开工作区](engineering-team.md)，各自留基线。以项目外私有临时区内的新路径为 `SCOPE`，共用脚本目录为 `SCRIPTS`。下例只允许改收藏页的按钮文案。`start --design` 指当前 Markdown，无稿省略，`--basis` 填本轮明确要求。

```sh
PIN=$(python3 -B "$SCRIPTS/dev_scope.py" --project "$PWD" start --basis "R1 收藏页按钮文案" \
  --design "$DESIGN" --allow src/favorites/Toolbar.tsx --save "$SCOPE" |
  python3 -c 'import json,sys; print(json.load(sys.stdin)["sha256"])')
python3 -B "$SCRIPTS/dev_scope.py" --project "$PWD" check "$SCOPE" --expected "$PIN" --target src/favorites/Toolbar.tsx
```

- 协调者保留原指纹。基线含可写文件的开工内容，只留本机，核验结束后按项目要求清理。每次写前用 `--target` 核对具体路径，`--allow`、`--target` 均可重复。改后、测试后和交付前省略 `--target`。在提交前检查，Git 忽略项只核对列出的目标。无 Git 时比对项目文件摘要。构建产物、缓存和报告放项目外。检查不替代宿主权限控制。
- 文件越界、依据失效或归属不清时暂停相关写入，报告具体路径和影响。已有暂存内容保持原样，含用户改动的文件不得整文件代暂存。仅纠正自己新增且可分离的越界改动，不替别人回退、扩大名单或重设基线掩盖差异。确需跨模块先问用户，保留此前证据，更新获准范围后再继续。
- 公开测试、评审和独立核验统一附 `--edit-scope "$SCOPE" "$PIN"`，放在位置参数和测试命令之前。快照覆盖实际改动和相关只读依赖。人工验收将修改后 `check` 的完整 JSON 放入 `acceptance.edit_scope`。按[界面修改边界](design-ui.md#界面修改边界)对照同一入口、视窗、状态下的结果，另查共享样式、组件和事件的其他使用方。

Quick 由独立验收者用 `check "$SCOPE" --expected "$PIN" --diff` 在本机逐处对照原始要求，查看开工差异和 `diff_sha256`。核实后按[独立重跑](verify.md#独立重跑)传指纹。无法核对的差异、缺少开工依据或界面证据时报告缺口。基线文件和完整源码不写进回执。

## 测试脚本取舍

开发时先看真实入口和现有断言。按以下顺序填补验证缺口，找到能判错的最简办法就停。

1. **直接复用**　已有检查能区分正确与错误时，选中原用例运行，不复制断言、不另写启动器。纯文案核对显示或链接即可。
2. **当场验证**　一次性排查、样式微调或数据核对优先用现有命令、标准输入或真实操作。工具必须读文件时，在项目外的临时目录复用探针，用后清理。保留必要的操作和结果，不提交探针、日志或临时夹具。
3. **补长期回归**　已确认缺陷、关键规则或必测行为缺少保护时，先在同模块现有套件补断言。输入不同但准备和动作相同的用参数表，逐例保留名称、预期和失败定位。一次性验证不能替代约定的可执行用例。
4. **最后才建文件**　没有合适套件时，同模块、同运行器、同隔离条件的用例尽量只新建一个文件。不同环境或夹具必须隔离时分开。用户、项目规范和已批准的交接要求优先。仅整理本轮自己新增的重复脚本，合并后重跑，不能删减已有测试、保护项或验收映射。

`testPlan.scripts.defaultNewFiles` 默认为 0，不限制必测用例数。地图发现唯一直接关联所有改动源码的测试时，`inspectFirst` 指出优先查看的文件。先核对职责、断言、夹具和可编辑范围。缺少提示时按模块查找，不能据此断定没有测试。提示不改变执行清单。

## 按影响筛选自测

同一命令能覆盖多个需求时，用 [开发自测](progress.md#可选开发自测) 的 `--mapping` 逐项绑定实际 JUnit 选择器，一次运行分别取证。跨批次或环境的预期检查可用 `--plan` 登记，恢复时核对 `evidence[ID].checks` 中的失败和缺测。仅明确可选且等价的自测可在同一会话加 `--reuse`。独立验收、竞态复现、性能采样、用户和项目必检一律实际运行。

按可验证的行为分批，避免每次编辑都启动套件。先保留能复现原问题的检查、已修改测试、已批准的用例、项目和用户必测项，以及本次变更涉及的独特边界、失败和副作用。对额外自测按以下原则取舍。

- 低风险优先检查直接改动。中风险在本批稳定后检查直接调用方和关键集成。高风险或风险不明时核实并保留全部受影响候选。
- 仅在未传 `--risk` 和 `--complexity` 的兼容调用中，Less Token 默认选直接检查，More Token 还选直接调用方。

先查已有命令的覆盖范围，能一次收集必要证据就不叠跑单测、目录和全套。同一开发会话内，源码及相关依赖、测试、配置、数据和环境未变且已有可信通过记录时，不重复等价可选自测。不同分支、失败状态或副作用不能互相代替。

日常开发和[独立验收](verify.md#独立重跑)都要指定用例、文件或受影响的模块。先核实命令实际收集范围，避免裸跑全库命令或分批遍历全仓。失败、动态依赖、公共夹具或构建配置变化时，只沿相关调用和配置补查。无法定向执行或项目要求全仓必检时，列为未验证并保留门禁，不擅跑、不报通过。正式用例映射和隐藏测试仍须核验。仅在获准创建新版本且候选固定后，按[发布要求](../../release/SKILL.md)统一安排全仓回归，同一候选和环境不重复跑。

已有[本轮变更的地图](project-context.md#只看所需部分)时复用其 JSON。否则可从 Git 基线生成计划，`MAP_SKILL` 指向 project-map 技能目录，`SCRIPTS` 指向[共用脚本](../scripts)。为每个必跑文件传入 `--required-test` 和项目相对路径，包括地图未识别的必跑文件、重现问题的调用方测试与独特边界用例。

```sh
python3 -B "$MAP_SKILL/scripts/project_map.py" --project "$ROOT" context --stage dev --base "$BASE" --no-save --limit 1 |
  python3 -B "$SCRIPTS/engineering_team.py" --mode "$MODE" --context - \
    --risk "$RISK" --complexity "$COMPLEXITY" --required-test tests/test_orders.py
```

`testPlan.selected` 是本轮自测清单。先跑其中不在 `afterBatch` 的文件，批次稳定后补跑 `afterBatch`（缺省为空），无需再跑整个 selected。改动后重新核对影响，补测已失效项。`deferred` 是本轮可延后的额外候选，`reason` 给出理由。按[静态依赖](project-context.md#只看所需部分)筛选候选文件。先核实断言与必测项，补查未解析路径和动态入口，再使用项目对应语言的测试命令。计划本身不执行测试。

仅完整且每个变更都有直接测试的开发上下文允许自动延后。`testPlan.scope=affected`，Rigorous、`--full-tests` 和 `policy=full` 只表示不延后受影响项。旧版 `all-python-tests` 清单须重算，仅保留已改测试与显式必测项。`complete=false` 时先补查缺口。截断时用 `--test-limit` 增至 `regression.total` 重取关联清单。只传 `--token-load` 时仅给策略和显式必测项。

## 可执行验收

以下脚本位于[共用脚本目录](../scripts)。项目能生成 JUnit 时，用 `verify_dev_coverage.py` 运行原有测试入口。将 `MAP` 指向 JSON 映射文件。选择器为报告中的 `classname#name`，无类名时用 `name`。

| 输入 | 需求与用例映射 |
| --- | --- |
| 无详细设计交接 | `{"R001":["tests.Orders#test_declined","tests.Orders#test_success"]}` |
| [交接包](handoff.md)或 `--design <获批候审包>` | `{"R001":{"declined":["tests.Orders#test_declined"],"success":["tests.Orders#test_success"]}}` |

例如从项目根目录运行，`SCRIPTS` 为脚本目录的绝对路径。

```sh
python3 -B "$SCRIPTS/verify_dev_coverage.py" --project "$PWD" --task "$TASK" --map "$MAP" --keep-junit "$JUNIT" \
  --snapshot orders.py --snapshot tests/test_orders.py -- \
  python3 -B -m pytest -p no:cacheprovider --junitxml={junit} tests/test_orders.py
```

- 迭代时可将 `--keep-junit "$JUNIT"` 换成 `--brief-dir "$RUN"`，指定项目外尚不存在的目录。先读计数、待定和未通过项、缺失用例与映射外异常。检查 `tests.log` 中的警告，按失败位置展开。`receipt.json` 和 `junit.xml` 完整传给复验和评审，简报不能代替证据。测试、判定和退出码不变。
- 旧用法 `--keep-junit` 保留项目外原始报告，标准输出仍为完整回执。两种方式都用私有临时位置，逐次换新路径，不提交日志。
- `--task` 默认覆盖最新清单。限定范围或没有清单时，逐个传 `--requirement R001` 等稳定 ID，映射只列该范围。保留排除、延期项，范围内未决项阻塞验收。
- 有[项目地图](project-context.md)时追加 `--context "$CURRENT_CONTEXT"`，取编辑后 `context --stage verify` 的 JSON。测试和评审都会复核本次源码版本。
- `--snapshot` 逐个列出相关实现、测试、配置与夹具，包括本轮直接复用且影响结果的项目源码，即使该文件没有改动。获批验收文件自动纳入。工具替换 `{junit}` 并记录报告和文件指纹。检查回执的 `scope` 和 `status`。漏测、跳过、歧义、未知或失败均不能计为通过。

### 读取长输出

只取获准读取的当期公开构建或测试日志，保留原文件和退出码。短输出直接读。`--brief-dir` 遇到警告或错误线索时附 `log_alerts` 数量、行号和指纹，不改原证据或判定。

```sh
python3 -B "$SCRIPTS/brief_output.py" "$RUN/tests.log"
python3 -B "$SCRIPTS/brief_output.py" "$RUN/tests.log" --expect "$SHA" --line 42
```

只折叠整行成功项和空白分隔。`attention`、`other` 分页，`next` 非空时带上 `--expect` 和 `--start` 续读。`--find` 搜索原始行，含折叠项。按行号展开长行。分类可能误判或漏报，先看失败、跳过与警告，再查相关上下文。不得由计数推定通过、以摘要替换 JUnit 或向开发者暴露隐藏日志。

### 核验修复

按[故障修复](bug-repair.md)从同一入口复验。修复前后各运行一次上面的公开验收命令，保持需求、映射、相对参数、测试、夹具和快照路径一致。用 `--keep-junit` 分别保留两个原报告，回执也分别保存。原版因目标断言失败而返回非零是预期现象，先核实实际失败点。每个测试或夹具用 `--test-file`，每个反例用 `--witness`。限定修改范围时可加 `--control 需求ID 选择器` 指定要保持原状的相邻场景。该断言须在两版都通过，不能与反例使用同一选择器。两个参数都可以重复。

已有[反例与对照](design-acceptance.md#反例与对照)时，保留两份原始 JUnit，使用 `--design "$PACKET" --map "$MAP" --counterexample R001 stale` 即可取代该对的 `--witness` 和 `--control`。核验会从原映射重建两轮用例，原先确实有专属断言失败、修后通过且对照始终通过，才能认定该反例修复。

```sh
python3 "$SCRIPTS/verify_dev_repair.py" "$ORIGINAL_RECEIPT" "$REPAIRED_RECEIPT" \
  --before-junit "$ORIGINAL_JUNIT" --after-junit "$REPAIRED_JUNIT" \
  --test-file tests/test_orders.py --witness R001 'tests.Orders#test_declined' \
  --control R001 'tests.Orders#test_success'
```

成对传入原报告时，工具核对摘要、重算用例与断言结果，成功返回 `reports_checked: true`。省略两项只做回执一致性检查。若回执包含独立备选，追加 `--project "$PWD"` 核实原任务与修订。无任务时用 `--design "$PACKET"` 核实原候审包。快照中项目地图能识别的测试路径也受保护。自定义夹具与测试仍须全部列为 `--test-file`，涉及测试变更时先固定一版，再对两份实现重跑。

跳过、选择器歧义或运行错误不能证明已复现。带异常类型的 `failure` 仅认可可识别的断言类型。无类型且带说明时须能识别断言信息。旧格式的空 `<failure/>` 沿用 JUnit 的失败标记。还须检查失败内容是否真是用户反馈的现象，同一测试名可能包含多条断言。

## 提交评审

所有角色只接收必要且允许送审的材料，分别填写[隐私与安全检查](privacy-security.md)。缺少有效依据时不进入通过状态。

将下表材料汇入一个 JSON。只交原始证据，不附实现者结论或其他评语。Standard 启动一位独立需求验收员。用 `--developer` 传入开发会话实际标识，保留回执供[完整核验](verify.md)。使用交接包时改为追加[交接参数](handoff.md#开发验收与评审)。没有验收快照时省略 `--base` 并提供真实差异。

```sh
python3 -B "$SCRIPTS/review_dev_change.py" --mode standard --developer "$DEV_SESSION" --project "$PWD" --base "$BASE" "$REVIEW_PACKET"
```

公开测试若用独立 JSON 候审包，评审和核验都附同一份 `--design "$PACKET"`。已交接则沿用原交接参数。普通 Markdown 原稿通过开工基线传入。评审读取核验过的原文，实施者无需转述设计。完整任务中的独立备选保留原状态和来源，不分配实现和断言。

| 字段 | 本轮证据 |
| --- | --- |
| `mode` | 完成核验时必填。与命令、验收回执和封存模式一致，评审使用 `standard` 或 `rigorous`。 |
| `requirements` | 范围内全部已确认项，每项含 `id`、用户原句 `source` 和确认内容 `text`。已有 `focus` 时原样带入，防止同名入口错配。分节交接须原样保留获批条目的 `status`、类型和关联字段。 |
| `diff` | 有 `--edit-scope` 时自动与开工原文比较，含原有未提交工作。仅用 `--base` 时对照 Git 提交，含未跟踪文件。两者均未传时提供真实差异，验证已有行为可传空字符串并附源码依据。 |
| `evidence` | 含 `source` 与 `text` 的摘录数组。列明命令或操作、可定位的结果及改动的断言。涉及复用时附设计依据、共享实现与调用点的必要摘录，尤其是差异中看不到的代码。 |
| `acceptance` | 当前验收报告。手工或其他格式按相同的 `status`、`requirements` 结构记录，每条通过项用 `evidence` 写实际操作与观察。交接任务的手工结果还须用 `cases` 逐项记录获批用例。分节时 `scope` 和 `delivery_scope` 同为交接中的完整有序范围，`remaining` 写其余 ID 和当前状态。 |
| `design_revision`、`design_sha256` | 有获批设计时提供修订和原始候审包指纹。交接任务沿用[同一交接参数与指纹](handoff.md#开发验收与评审)。 |

Rigorous 用[严格流程的命令](rigorous.md)执行隐藏测试后，再分别审查需求与源码。旧调用不传 `--mode` 仍执行双评审，不代表已做隐藏测试。

只有本轮验证和所选模式的独立验收全部通过、各会话独立且证据仍有效，才能确认完成。源码、测试、需求或差异变化后重跑。有效反例先写成失败测试，修复后以相同输入复验并重新评审。无法评审时保留未完成状态。汇报通过数、总数、未验证项，区分构建、行为验收和评审结果。

协调者从可复现的公开证据中提取本轮的取舍、根因或漏测边界，按[项目经验](experience-records.md)记录。不得把回执判定、评语或隐藏用例作为经验。独立开发和评审代理均不读写历史。
