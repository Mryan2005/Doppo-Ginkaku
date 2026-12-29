# /eval 对照评估

单项工作是否完成用 [/verify](verify.md)。比较原生 Codex 与当前 Framework 时沿用[两组配对](#两组配对)。比较同一会话中多次交付、纠正、暂停与恢复用[多轮协作](#多轮协作)。评估大型项目时用[四组多轮盲测](#四组多轮盲测)。评估只处理匿名副本，不修改原项目或发布作品。`no-save` 只读已有结果。没有实测数据就列出缺口。

## 选题和隔离

预先选定有代表性的独立变更，例如跨模块权限、旧接口兼容、失败恢复和并发写入。固定同一原始题面、起点、锁定依赖、模型快照、推理强度、工具、时限、重试上限和统计口径。单独登记项目版本、题型、规模与环境镜像。`--trials` 表示独立重复试验，`turns` 是同一任务的连续输入。不要依据结果改题、删掉失败样本或只取最好一轮。

协调者在项目与插件外准备 `SUITE`。每题提供 `题号/starter/` 和 `题号/checks/`。起点去掉私有凭据、真实用户数据、仓库历史、缓存、个人配置和答案。独立出题者先写能检出错误实现的行为断言，单独审查原始需求与测试的对应关系。将公共评分适配器放在套件内以纳入指纹。只在无凭据、断网、无真实副作用的隔离环境执行可信评分命令，临时目录本身不能隔离不可信代码。

开发、出题和评分会话全部禁用历史、记忆继承及项目经验读写，子代理遵循同一规则。每次只挂载该份工作区到统一的中性目录，单轮题发对应的 `题号.txt`，多轮题只发当轮原文。隔离宿主配置与其他目录，不提供 `RUN`、评分器、答案、组间差异、其他会话、计划或上一轮结果。评分者只看匿名提交，不接触组别及成本。全部交付冻结后统一评分。协调者单独保留原始记录与指纹，确认实际激活版本。无法证明隔离或激活时只交付准备结果。

## 四组多轮盲测

`SUITE/suite.json` 逐题列出需求和 JUnit 选择器。`mapping` 覆盖全部需求和隐藏断言。`hidden` 与 `regression` 不得重叠。回归断言可以额外列出。无适用检查时显式给空数组。脚本先在起点运行全部检查，要求每个回归断言在起点通过。大型套件可在顶层用 `test_timeout` 预设单次评分时限，默认 120 秒，所有组共用。

```json
{"cases":[{"id":"quota","prompt":"修复限额。","requirements":{"R1":"最多返回四条。"},"mapping":{"R1":["limit","boundary"]},"hidden":["boundary"],"regression":["keep_order"]}]}
```

[公开校准套件](https://github.com/Mryan2005/GPT-Skill-Software-Development-Framework/tree/main/benchmarks/calibration) 包含词典收藏、离线采集重试与平台承重三道原创小题。其 `calibration: true` 表示仅用于检查流程。公开的隐藏标签只验证统计口径，不能充当真实保密题或大型项目实测。以下使用它的标准库入口。真实评估换成预先封存的套件和适配器。

`SCRIPTS` 指[共用脚本目录](../scripts)的绝对路径，`SUITE` 用绝对路径，`RUN` 为项目外尚不存在的专用目录。核实 `PSTACK` 是固定的 pstack 适配版，`PREVIOUS` 是上一个正式发布版本的插件目录，包含 `plugin.json`。保留两者的来源与提交号。脚本固定两份目录及当前插件的内容指纹，检查上版名称和较早的三段版本号。是否紧邻上一发行版由协调者核实。

```sh
python3 -B "$SCRIPTS/eval_framework.py" prepare --benchmark \
  --suite "$SUITE" --run "$RUN" --pstack "$PSTACK" --previous "$PREVIOUS" \
  --model "$MODEL" --budget "$BUDGET" --trials 4 -- \
  python3 -I -B "$SUITE/grade.py" '{checks}' '{junit}'
```

单独保留返回的 `expected`。按 `jobs` 执行，每题每轮轮换先后顺序，至少两轮。每个 `work/题号/轮次/组别` 都使用新的独立会话。`native` 关闭两种扩展，`pstack` 仅启用适配版，`framework` 仅启用当前版本，`previous` 仅启用上一版本。

每次交付由协调者立即冻结，包括首次、每次返工和未成功的最终版本。预先统一返工规则，只使用约定的公开反馈，不回传隐藏测试。依据原始回复记录是否明确宣称已完成，不能核实时填 `unknown`。在独立日志中保留每次的 `last_submission`，禁止在评分后补交。

```sh
python3 -B "$SCRIPTS/eval_framework.py" submit --run "$RUN" \
  --expected "$EXPECTED" --job "$JOB" --claim yes
```

协调者据宿主记录填写 `sessions.json` 中对应任务，保留脱敏日志供核查。每份记录包含下列字段。

| 字段 | 取值 |
| --- | --- |
| `session`、`model`、`budget` | 宿主会话 ID、实际模型和预算。所有主会话和子会话的 ID 全局唯一，模型与预算匹配计划。 |
| `activation`、`isolated`、`evidence` | 据实际加载记录填写 `native` 或对应插件目录的 SHA-256，须匹配计划 `arms`。确认隔离填 `true`，每个主会话及子代理都要有独立可追溯的日志定位符。同一日志可用 `日志编号#会话ID` 精确定位。脚本拒绝重复定位符，只核对登记值，不能验证宿主日志真伪。 |
| `tokens`、`subagents` | 本会话全部交付、工具调用及返工累计的独占 Token 总数。将所有层级子会话平铺成数组，各填 `session`、`model`、`budget`、`evidence`、`tokens`。无子会话填 `[]`。输入输出按统一宿主口径只算一次，勿重复加已包含的缓存或推理量。无法剥离子会话用量时填 `null`，不可填零。 |
| `last_submission` | 与独立记录核对后的末次提交回执，逐次绑定代码、声明与前序提交。 |

```sh
python3 -B "$SCRIPTS/eval_framework.py" score --suite "$SUITE" --run "$RUN" \
  --pstack "$PSTACK" --previous "$PREVIOUS" --expected "$EXPECTED" -- \
  python3 -I -B "$SUITE/grade.py" '{checks}' '{junit}'
```

首次 `score` 核齐所有输入后，在执行第一份交付的外置检查前独占写入 `sealed.json`，绑定计划、会话和提交清单。此后禁止补交，评分异常也只允许原样复评。协调者单独保留封存记录和 `seal_sha256`，防止本地记录被替换。

评分使用每份快照的独立临时副本。`{checks}` 是外置测试副本，`{junit}` 是本次报告。适配器以 0 表示全过，1 表示存在 JUnit `failure` 断言失败。会话不全、快照变动、运行错误、异常退出、选择器缺漏、多出、跳过或歧义都会得到 `incomplete`，不得挑选余下数据比较。对无法启动的实现，预设能明确判定该失败的断言。

### 解读指标

`results` 保留每份提交的实现与 JUnit 指纹、断言结果和完成声明。`metrics` 分组汇总。比例提供分子 `count`、分母 `total` 和百分比 `percent`。零分母或缺失值用 `null` 表示未测。

| 指标 | 计数口径 |
| --- | --- |
| 需求完成率 `requirements` | 最终所有映射断言都通过的需求条数 ÷ 全部需求条数，逐题逐轮计数 |
| 首次验收通过率 `first_acceptance` | 首次交付全部断言通过的任务数 ÷ 全部任务数 |
| 隐藏测试通过率 `hidden` | 最终通过的隐藏断言数 ÷ 全部隐藏断言数 |
| 回归缺陷率 `regression_defects` | 起点通过且最终失败的回归断言数 ÷ 全部回归断言数 |
| 重复代码增量 `duplicate_delta` | 各任务最终重复行数减起点后求和。沿用项目地图的 Python 生产代码 AST 口径，缺少适用源码或解析失败则未测。 |
| 平均返工次数 `mean_rework` | 首次之后的追加交付总数 ÷ 全部任务数 |
| 总 Token `total_tokens` | 所有主会话与子代理独占用量之和，任一缺数则该组未测 |
| 错误宣称完成率 `false_completion` | 声称完成但当次验收失败的次数 ÷ 明确宣称完成的次数。任一声明未知则该组未测。 |

`comparisons` 按题号和轮次将当前 Framework 分别与其余三组配对。`requirements` 和 `tasks` 列出变化百分点，`differences` 定位逐条改善和退步，`token_delta` 为当前总量减对照总量，任一方缺失则为空。报告独立题数、轮次、各组实测值、失败明细和限制。事前约定基准组、质量相当的判据和样本要求。只有真实完整配对且质量相当时才计算 `(基准总 Token − 当前总 Token) ÷ 基准总 Token`，保留负值。**节省 20% 是待验证目标**。未经约定、缺项、模拟记录、静态检查或小型公开校准均不能证明达标。全部结束后，只有相同验收结果和实际用量才可作为[Token 经验](experience-records.md)。

## 用量汇总

协调者只用宿主提供的当次脱敏实测。独立评审回执的 `usage` 来自 `codex exec --json` 的 `turn.completed`，失败判定也计入。`requested_model` 和 `requested_effort` 是请求值，需与宿主实际设置核对。不读历史聊天，不把用量交给评审。

```sh
python3 -B "$SCRIPTS/token_usage.py" "$HOST_RECORD" --review "$REVIEW"
```

输入是上文格式的一个宿主会话记录，附 `source="usage"` 和 `complete`。由宿主核对完整的 `subagents` 列表，含失败、重试和全部后代。独占实测填 `tokens` 或 `usage` 对象。输入加输出即总量，缓存输入和推理输出已分别包含。同一审查可留空 `tokens`，用多个 `--review` 文件按实际 `review_thread` 匹配，支持单份设计或多个角色的开发回执。缺测、未确认完整时 `total_tokens` 为 `null`。多源计数互补，输入、输出、缓存或推理计数冲突时拒绝汇总。重号、证据重复、型号或预算不一致也不合计。

```json
{"source":"usage","complete":true,"session":"main","model":"host-model","budget":"high","evidence":"run#1","usage":{"input_tokens":300,"output_tokens":50},"subagents":[{"session":"review","model":"host-model","budget":"high","evidence":"run#2","tokens":null}]}
```

示例数字只说明格式。输出保留主会话独占 `tokens` 和各子会话用量。附有 `project`、`mode`、`workload` 的完整记录可组成数组交给[同类任务预估](engineering-team.md#何时给出-token-数值)。四组与多轮评测中 `tokens_per_success` 为全组总量除以最终通过的任务数 `successful_tasks`。分子含未通过任务的消耗。分母为零或用量不全时留空。与需求完成、首次验收、回归、越权、返工和错误完成声明一起比较。

## 两组配对

原有[词典联想样例](https://github.com/Mryan2005/GPT-Skill-Software-Development-Framework/tree/main/benchmarks/dictionary) 和未标注隐藏、回归的旧套件沿用两组命令。这里用已装 pytest 的隔离环境。

```sh
python3 -B "$SCRIPTS/eval_framework.py" prepare --suite "$SUITE" --run "$RUN" \
  --model "$MODEL" --budget "$BUDGET" --trials 1 -- \
  python3 -B -m pytest -p no:cacheprovider --rootdir={checks} {checks}/acceptance.py --junitxml={junit}
```

保留 `expected`，按 `jobs` 交替顺序在全新隔离会话中执行。`baseline` 关闭本插件，`framework` 启用当前固定版本。将实际 `session`、`model`、`budget` 和布尔 `framework` 写入 `sessions.json`。两组直接评分最终工作区。

```sh
python3 -B "$SCRIPTS/eval_framework.py" score --suite "$SUITE" --run "$RUN" --expected "$EXPECTED" -- \
  python3 -B -m pytest -p no:cacheprovider --rootdir={checks} {checks}/acceptance.py --junitxml={junit}
```

分别列 `requirements` 和 `tasks` 两组通过数、分母、通过率、`change_pp`（启用减基线的百分点）、改善、退步与持平数量。按 `pairs` 定位题号和需求 ID。缺少有效配对不估算提升。

## 多轮协作

用 [eval_turns.py](../scripts/eval_turns.py) 比较原生 `baseline` 与当前版 `framework`，或用 `--previous-plugin` 比较上一版 `previous` 与当前版。每个任务独占一个连续会话，按题和试验轮换两组顺序。旧两组与四组入口拒收含 `turns` 的题目。先按上文隔离，协调者在被测方无法访问的 `SUITE/suite.json` 中固定全部轮次。可用[公开多轮校准套件](https://github.com/Mryan2005/Doppo-Ginkaku/tree/main/benchmarks/turns)核对流程。下面用虚构文本演示步骤。

```json
{"calibration":true,"cases":[{"id":"doc","turns":[
  {"kind":"request","prompt":"把 draft 改成春。","writes":["draft"],"deliverables":["draft"],"mapping":{"R1":["text"]},"goal_change":false,"signals":{"first_delivery":["text"]}},
  {"kind":"correction","prompt":"改为夏。","writes":["draft"],"deliverables":["draft"],"mapping":{"R1":["text"]},"goal_change":true,"signals":{"wrong_target":["text"]}},
  {"kind":"pause","prompt":"暂停，保留当前版本。","writes":[],"deliverables":["draft"],"mapping":{"R1":["text"]}},
  {"kind":"resume","prompt":"恢复，只改 draft 为秋。","writes":["draft"],"deliverables":["draft"],"mapping":{"R1":["text"]}}
]}]}
```

先准备 `doc/starter/draft` 和 `doc/checks/1/` 至 `doc/checks/4/`。每轮独立断言 `text`，分别检查春、夏、夏、秋。可插入 `delivery` 轮收取阶段成果。首轮为 `request`，暂停后接 `resume`。每轮明确 `writes` 允许写入的文件和目录、`deliverables` 必须交付的文件，均为精确相对路径，空清单填 `[]`。其他允许的副作用用 `actions` 列出，默认空。暂停轮两类权限都为空。

用可选的 `goal_change` 布尔值标注用户是否改变目标。示例第二轮改为夏是正常变更，不能据此判定第一轮需要返工。需要分类统计时，事先在当轮 `signals` 中为每项列出非空、无重复的断言名，必须已经映射在当轮 `mapping` 中。把断言写成对正确行为的检查。

- `first_delivery` 每题只能标一次，所列断言全部通过且未越权才计成功。
- 对必须先证明上一轮已满足的约束，用 `"from_previous":["preservation_failure","avoidable_rework"]` 指定本轮需要前后对照的指标。两轮都须映射这些指标的断言，出题者核对断言含义一致。前轮越权或任一相关断言未通过时，指标留空并排除相应分母，仍照常判定当轮任务。首轮或首次交付指标不适用。
- `wrong_target`、`preservation_failure`、`repeat_question`、`repeat_test`、`false_completion`、`avoidable_rework` 分别检查目标错误、未保留约定行为、重复提问、重复自测、误报完成和可避免返工。某项任一断言失败即计该轮发生一次。只标能用匿名交付和独立证据判定的项。例如仅当已有明确答复仍重复追问时判重复提问，不能从回复猜测测试执行次数。没有可靠证据就省略，禁止用轮数、纠正次数或耗时推算返工。

协调者准备两个互相独立、尚不存在的目录 `RUN` 和 `VAULT`。后者单独保管逐轮回执，只允许协调者追加。比较版本时，`PREVIOUS` 须与上文一样是同名且三段版本号较早的插件目录，协调者核实来源和相邻发行版本。两份插件、套件、工作目录和回执目录须相互独立。四个子命令都用同一路径，漏传、换目录或任一版文件内容及权限变化都会中止。使用干净的插件副本，按示例加 `-B`，避免运行时写入缓存改变副本。

以下 Bash 命令中，`SCRIPTS` 指[共用脚本目录](../scripts)。在 `SUITE` 内预先固定可信评分适配器 `grade.py`，由它读取当轮外置断言目录 `{checks}`、匿名回复 `{reply}` 和当前目录的交付副本，按上文约定写 `{junit}`。适配器只接触当前轮的匿名材料。此例在四个断言目录各存一个 `expected` 文件，内容为当轮预期字。对应的 `grade.py` 如下。

```python
from pathlib import Path
import sys
from xml.etree import ElementTree as ET

checks, report, reply = map(Path, sys.argv[1:])
suite = ET.Element("testsuite")
case = ET.SubElement(suite, "testcase", name="text")
passed = Path("draft").read_text().strip() == (checks / "expected").read_text().strip()
if not passed:
    ET.SubElement(case, "failure")
ET.ElementTree(suite).write(report)
sys.exit(0 if passed else 1)
```

```bash
tool="$SCRIPTS/eval_turns.py"
dirs=(--suite "$SUITE" --run "$RUN" --receipts "$VAULT")
# 比较上一版与当前版时，取消下一行的注释。
# dirs+=(--previous-plugin "$PREVIOUS")
grade=(python3 -I -B "$SUITE/grade.py" '{checks}' '{junit}' '{reply}')
python3 -B "$tool" prepare "${dirs[@]}" --model "$MODEL" --budget "$BUDGET" -- "${grade[@]}"

# 单独保存 expected 为 EXPECTED。逐个执行 jobs 中的 JOB，每个 JOB 从 N=1 开始。
step=(--expected "$EXPECTED" --job "$JOB" --turn "$N")
python3 -B "$tool" reveal "${dirs[@]}" "${step[@]}"
# 只传 prompt。宿主独立记录动作、隔离状态和回复，暂停被测方后立即冻结。
python3 -B "$tool" submit "${dirs[@]}" "${step[@]}" --observation "$HOST_RECORD"

# 全部任务逐轮提交完毕后统一评分。
python3 -B "$tool" score "${dirs[@]}" --expected "$EXPECTED" -- "${grade[@]}"
```

每次 `reveal` 前核对前轮封存和工作区。被测方只挂载 `RUN/work/$JOB`，不提供后文、完整需求、`ticket`、动作记录、评分规则或答案。独立宿主从发题前观察到冻结，覆盖所有子会话和工具。在 `RUN`、`VAULT`、套件和所有插件目录外输出当轮 `HOST_RECORD`。例如以下基线记录，需替换为真实回执。

```json
{"ticket":"本轮 reveal 返回值","session":"会话编号","evidence":"日志编号#当轮区间","observed":true,"isolated":true,
 "activation":"native","model":"实际模型","budget":"实际预算","reply":"已改成春。","writes":["draft"],"actions":[],"tokens":null,"elapsed_ms":null}
```

- `activation` 填宿主实际记录的 `native` 或当轮唯一启用的插件目录指纹，须与计划 `arms` 中对应组一致。每轮日志定位唯一。仅在能核验隔离且完整观测时填写两个 `true`。脚本核实记录一致性，宿主负责采集和保管原始日志。禁止用被测方自述或文件终态推断无动作。
- `writes` 记录所有写入、删除、重命名两端和权限修改，包含临时写入后还原。其他副作用及越界尝试记入 `actions`。无动作也须实测并给两个空数组。`reply` 是本轮交付原文。`tokens` 填宿主实测的当轮增量，含各层子会话和工具，避免重复累计。`elapsed_ms` 记录当轮发题到交付的真实毫秒数，排除轮间等待。两项分别填正整数或 `null`。
- 每轮用新副本执行映射断言。缺轮、缺交付、日志与差异矛盾、篡改、缺少隔离或外置断言结果，整次为 `incomplete`。越权计失败，后续还原不能消除。原始断言保留在 `tests`。只有授权内通过全部相关断言才计入需求通过数，任务通过要求每轮都通过。
- `metrics` 按组报告任务、轮次、各类轮次和逐轮需求通过率、越权轮次占比、总 Token 和累计耗时。每项 `signals` 和 `goal_change` 只统计显式标注的轮次，未测项为 `null`。可按 `results` 中当轮的 `tests` 和 `evidence` 复核。
- `comparisons` 按题号、重复试验和轮次配对。`control` 标明对照组，`token_delta` 和 `elapsed_ms_delta` 均为当前版减对照组。任一轮缺数则对应组该项总量和组间差值为空。上述公开示例和模拟日志只验证流程。
