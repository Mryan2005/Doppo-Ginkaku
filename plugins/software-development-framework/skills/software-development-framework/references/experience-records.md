# 记录与管理项目经验

`ROOT`、`SCRIPTS` 和查询条件见[项目经验](design-experience.md)。先核对当前项目的原始来源与实际结果。只保留可追溯的脱敏摘要。没有证据、未执行、仅有推测、沉默、评审意见或无关的构建通过都不记录。脚本校验格式和数值一致性，无法代替核实来源。不得记录原对话、源码、隐藏用例、凭据或个人信息。

## 写入一条观察

`REV` 取同项目同类别 `rank` 或 `list` 返回的 `revision`，也可取 `recall` 返回的 `revisions` 中该类别的值。首次为 0。以下数据仅演示格式，禁止作为真实反馈导入。

```sh
python3 -B "$SCRIPTS/design_experience.py" --project "$ROOT" --scope debugging record "$REV" <<'JSON'
{
  "id":"history-R4-reconnect-test",
  "source":{"kind":"test","ref":"ci/184/history.xml#test_reconnect"},
  "applies_to":{"module":"history","api":"v2"},
  "tags":["查询历史","断网","重试"],
  "choice":"重试复用请求标识",
  "details":{"symptom":"断网重连后历史重复","cause":"每次重试生成新标识","fix":"复用首发标识"},
  "outcome":"passed",
  "evidence":"同一请求重试三次，修复前新增三条，修复后只新增一条",
  "expires_at":"2030-01-01T00:00:00+08:00"
}
JSON
```

- `id` 以任务、需求、选择和反馈来源稳定标识一次观察，至多 120 字符。`choice` 写可重复比较的做法，至多 80 字符，忽略大小写。`source.ref` 写可追溯的任务修订、测试选择器、事故编号或两次测量的定位信息。`evidence` 写实际发生的结果。后两项及详情中的文本各至多 160 字符。文本均为非空单行。
- `source.kind` 为 `user` 时，`outcome` 只能是用户明确采纳 `accepted` 或否决 `rejected` 的做法。其他来源对应有证据的 `passed` 或 `failed`。可用 `test` 针对性验收、`incident` 已复现故障、`analysis` 可复查的源码或重复分析结果。`benchmark` 和 `usage` 专用于下表两类实测。不要颠倒错误做法和已验证修复的奖惩方向。
- `applies_to` 列出经验成立的必要条件。`tags` 和 `choice` 沿用检索时的项目术语。`expires_at` 可省略，指定时用带时区的 ISO 8601 时间，精确到秒，可含小数。到期即停止参与检索，无需定时任务。

| `--scope` | 必填 `details` 字段 |
| --- | --- |
| `design`、`theme` | 保留设计或主题取舍，省略 `details` |
| `requirements` | `omission` 遗漏或误解，`correction` 用户纠正或已查实的要求 |
| `architecture` | `duplication` 重复规则及位置，`cause` 造成重复的设计 |
| `coding` | `pitfall` 易错实现和触发条件 |
| `debugging` | `symptom` 症状，`cause` 已查实根因，`fix` 经复测的修复措施 |
| `testing` | `boundary` 漏掉的输入、状态或时序边界 |
| `performance` | `metric`、`unit`、`direction`（`lower` 或 `higher`）及下述对照字段。来源为 `benchmark` |
| `tokens` | `context` 实际增删的上下文及下述对照字段。来源为 `usage` |

两类实测均需 `workload` 说明相同环境、任务与负载，`before`、`after` 为同口径非负有限数，`quality_preserved` 是布尔值。只有目标严格改善且质量未下降才填 `passed`。未改善或损害质量填 `failed`，缺测时跳过。性能记录保留指标和单位。Token 用同模型、同预算、同任务的完整会话实际用量整数，只改变待验证的上下文。用相同验收比较需求覆盖和返工情况，在 `evidence` 中说明。禁止估算或用插件开关的差异归因单个上下文。

## 记录说法

复用上面的 `record`，类别用 `--scope wording`。只记录用户明确确认的解释及不可扩大的边界。用同一项目、阶段、模块、短语和限定条件查找已有条目，修正时沿用 ID 和最新修订，含义不变不重复记。仅有否定、没有明确新含义时，停用已明确否定的旧解释，不猜替代项。单次例外只用于本轮。反馈只存当前项目本机，不投稿、不写入项目文档或全局记忆。

以下是格式示例，不是用户偏好。按真实情况替换来源、模块与必要限定。只保留脱敏短语，不保存对话。

```json
{"id":"dev-sidebar-fold","tags":["侧栏"],"choice":"interpret","outcome":"accepted",
 "source":{"kind":"user","ref":"R2/rev3"},"evidence":"用户确认侧栏术语的含义",
 "applies_to":{"stage":"dev","module":"map.sidebar","phrase":"收起来"},
 "details":{"meaning":"折叠侧栏","boundary":"保留内容和重新展开的入口"}}
```

阶段限 `wish`、`design`、`dev`。按阶段 `recall` 精确匹配，不用 `rank` 近似猜测。可用 `list`、`invalidate`、`forget` 和有效期管理，停用和删除遵守下文规则。

## 更正与失效

按解析后的项目根目录隔离，链接到同一路径时共用，独立克隆或工作树分开。状态在 `$CODEX_HOME/software-development-framework/design/<路径摘要>/state.sqlite3`，未设置时使用 `~/.codex`。每类单独计修订，保留最近 128 条。已失效或已到期的记录被挤出后仅留 ID 摘要，防止旧编号重新启用。`list` 的 `retired_count` 表示这类摘要数量，`forget` 或 `clear` 也会删除相应摘要。主题偏好与反馈独立。

- 同一观察的更正或重跑用原 ID 替换，相同内容不重复计分。修订冲突先重读再核对，不能盲目覆盖。只读操作不建库、不迁移。`list` 可查看 `active`、`legacy`、`expired` 和 `invalidated`。旧设计和主题记录缺少来源与范围时只供查看，核实并按原 ID 补齐后才参与推荐。
- 旧契约已变、来源撤回或用户要求停用时，核实原因后用 `invalidate`。原记录和理由保留。过期或已失效的记录不因重放而恢复，有新证据使用新 ID。按用户明确要求才用 `forget "$REV" "$ID"` 删除单条或 `clear "$REV"` 清空指定类别。

```sh
python3 -B "$SCRIPTS/design_experience.py" --project "$ROOT" --scope debugging list
python3 -B "$SCRIPTS/design_experience.py" --project "$ROOT" --scope debugging invalidate "$REV" "$ID" "v2 接口已退役"
```
