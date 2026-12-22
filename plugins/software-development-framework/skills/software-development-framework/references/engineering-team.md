# 按风险分配职责

由协调者调用宿主可用的独立会话能力。先读当期任务、项目指令和授权。下表的角色文件是该角色的指令模板，脚本列出分组和校验身份，实际会话由宿主启动。不要把整段开发对话传给下一阶段。

| 职责 | 输入与产出 |
| --- | --- |
| [需求](../agents/requirements.toml) | 用户原句、修订、例外与确认状态。维护清单，不写实现 |
| [架构](../agents/architecture.toml) | 从当前项目定位入口、调用方、表、复用与回归风险。只读生产代码 |
| [设计](../agents/design.toml) | 把确认范围转为设计、伪代码、骨架和公开验收。不得自审 |
| [开发](../agents/implementation.toml) | 按有效契约最小化修改，运行公开测试，不能改变验收标准 |
| [测试](../agents/dev-hidden-tester.toml) | 依据需求、接口和夹具独立构造反例。隐藏测试在开发前固定，与实现方隔离 |
| [审查](../agents/dev-code-reviewer.toml) | 从差异和真实调用点检查逻辑、技术债和回归。[需求审查](../agents/dev-requirements-reviewer.toml)另核对原句 |
| [验收](../agents/acceptance.toml) | 自主读取源码，确认断言能检出错误，运行当前程序及关联测试，报告实际行为 |
| [协调](../agents/coordination.toml) | 安排交接，核对来源、会话和证据，不能替任何人签发通过 |

- Quick 由开发者做定位、修改和针对性检查。独立验收者只复查相关差异和目标行为，可使用短会话，不必生成完整文档或启动设计评审。
- Standard 的协调、需求、架构、简要设计可在同一会话完成。开发、需求审查和最终验收各自独立。已有详细设计继续遵守封存交接要求。
- Rigorous 按[严格流程](rigorous.md)隔离所有职责。单独进行设计语法、逻辑、需求与源码审查。隐藏测试作者不向开发者披露题目或结果细节。

## 按预计用量安排 Agent

按[任务预估](project-context.md#任务-token-预估)给本次 Agent 设置推理强度。Less Token 用 `reasoning_effort=high`，More Token 用 `reasoning_effort=xhigh`。在宿主支持的创建或续办调用中显式传入。若不支持或当前会话无法切换，保留现状并说明，不能宣称设置已生效。不要改用户全局配置。只执行本轮授权阶段，估算本身不启动 Agent。

协调者用[分工脚本](../scripts/engineering_team.py)规划开发。已有本轮地图 JSON 时传 `--context "$CONTEXT"`，或用 `--context -` 从标准输入读取。无地图或已根据交付物修正预估时改用 `--token-load less` 或 `--token-load more`。单独用 `--mode` 仍可只查看职责。已明确的简短任务可直接套用同一规则，无需重复调用。

```sh
python3 -B "$SCRIPTS/engineering_team.py" --mode "$MODE" --context "$CONTEXT"
```

- 按 `tokenPlan.steps` 依次执行。`group` 从 1 起对应 `groups`。优先把当前合适的会话用于首个职责。`start` 为首次安排，`reuse` 为同组续用，`resume` 为恢复本任务已核实的会话。会话复用限于本任务和兼容职责。开发、审查、验收必须隔离。
- Less Token 尽量一次完成。More Token 由同一职责会话按依赖分批推进，交接只带相关需求、契约、变更位置和待测项。新提交或证据变化后按原规则重新审查，不复用旧结论。
- 两档均可[按影响筛选自测](dev-evidence.md#按影响筛选自测)。开发者先跑本轮必要项，交接时区分已跑、失败和延后。验收者从实际差异独立重建范围。
- 默认串行。仅当任务相互独立、无写入冲突，且节省的上下文或返工超过新增会话和交接开销时才并行。Rigorous 可按实际条件加 `--parallel-confirmed design-reviews` 或 `--parallel-confirmed change-reviews`，分别合并语法与逻辑审查、需求与源码审查的执行时段。同一步内的不同角色仍用独立会话。
- 调用插件内的独立评审脚本时，在该条命令前加 `SDF_REASONING_EFFORT="$EFFORT"`，`EFFORT` 取计划里的 `reasoning_effort`。只向临时评审配置写入推理强度，不传历史或调度理由。

按需将宿主真实标识以角色名到会话 ID 的 JSON 保留在项目外，并用 `--sessions "$SESSIONS"` 校验。可附 `--verification "$REPORT"` 交叉核对验收、评审和交接身份。通过分组校验只说明申报的会话没有冲突，宿主必须核实其来源和隔离。

所有审查和验收不继承上下文、项目经验、历史记忆或实现者结论。材料评审用[工具关闭的运行器](syntax-review.md)。验收在受控工作副本中独立读源码、运行可信测试，按[独立重跑](verify.md)验证。不要将可执行工具开放给材料评审角色。缺少独立会话时报告已完成的自测和未完成的独立验收，不得以同一会话改角色名代替。

## 何时给出 Token 数值

用户询问预估时默认只报告档位。仅协调者在有可核实的同类任务实测时加 `--usage "$USAGE" --project "$ROOT" --model "$MODEL" --workload "$WORKLOAD"`。脚本只读指定的脱敏 JSON 数组，不搜集本机聊天记录。每一项对应一次完整任务。

- `source` 为 `usage`，`complete` 为 `true`。`project` 为项目根目录的规范绝对路径，`workload` 为同一任务类别及交付范围，`mode` 为小写开发模式。
- 主会话与平铺的 `subagents` 数组中每项都要有唯一 `session`、可追溯且不重复的 `evidence`、实际 `model`、`budget`（实际推理强度）和独占 `tokens`。按[评测计数口径](eval.md)计入工具和返工，已复用会话合并计一次。缺测填 `null`，不补零或推测值。
- 只比较同项目、同任务类别、同模式、同模型和推理强度的完整记录。至少两次才用 `measuredRange` 报历史最小值、最大值和样本数。范围待核实或无法验证来源时只报档位。区间不承诺本次用量，禁止写回实测记录。
