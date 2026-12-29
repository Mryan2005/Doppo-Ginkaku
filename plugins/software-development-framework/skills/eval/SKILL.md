---
name: eval
description: "Doppo-Ginkaku 的 /eval 对照评估。用户希望比较启用框架前后的需求完成率、回归、返工或 Token 用量，或开展多版本盲测、多轮纠正与暂停恢复实验时使用。"
---

# 对照评估

`/eval`、`$eval` 按[评估规程](../software-development-framework/references/eval.md)比较多组表现。单项交付是否完成用[独立验收](../verify/SKILL.md)。只处理匿名副本，不改原项目或发布作品。`no-save` 只读已有结果，列出缺失数据。

## 固定条件

核对项目和插件版本。预先固定独立题目、起点、依赖、模型、推理强度、工具、时限、重试次数、质量标准与统计口径。在项目和插件外准备脱敏套件，清除凭据、真实数据、历史和答案。独立出题并核对需求到断言的映射。开发、出题、评分及子会话均隔离，不继承记忆，不读写项目经验。只在无凭据、断网且无真实副作用的环境执行可信评分命令。

## 选择一种实验

保留 `prepare` 返回的 `expected`，按 `jobs` 轮换顺序，每个任务使用全新会话。核实实际加载版本和隔离证据，无法证实时只报告准备结果。

- [多轮协作](../software-development-framework/references/eval.md#多轮协作)用 [eval_turns.py](../software-development-framework/scripts/eval_turns.py)。默认比较原生与当前版。对比上版与当前版时，每个子命令都传同一 `--previous-plugin` 目录。一个任务内连续对话，每次只发当轮 `prompt`，冻结交付和宿主动作后再发下一轮。逐轮核对激活证据和外置断言，暂停时写入再还原仍计越权。缺少交付、隔离、动作或断言证据则整次 `incomplete`。单列正常目标变化和有断言依据的可避免返工，耗时与用量只报实测值。

以下两种单轮题用 [eval_framework.py](../software-development-framework/scripts/eval_framework.py)。重复试验用 `--trials`。

- [两组配对](../software-development-framework/references/eval.md#两组配对)比较原生 Codex 与当前框架。`baseline` 关闭插件，`framework` 启用固定版本。登记实际会话、模型、预算与开关，`score` 评分最终工作区。报告需求和任务的通过数、分母、通过率、变化百分点，按题号和需求 ID 定位改善、退步与持平。
- [四组多轮盲测](../software-development-framework/references/eval.md#四组多轮盲测)用于大型项目。`prepare --benchmark` 固定原生、pstack 适配版、当前版和上一正式版，至少两轮。起点回归须通过，隐藏和回归断言分开。每次交付含返工与失败立即 `submit` 冻结并记录完成声明。全部冻结后匿名统一 `score`，评分者不看组别或成本。封存后仅可原样复评。

## 报告

列独立题数、轮次、失败和限制。`incomplete` 不挑样比较。四组另报首次验收、隐藏测试、回归缺陷、重复代码增量、返工、错误宣称完成率和总 Token。汇总主会话与各层子会话的独占用量，工具与返工计入一次，缺数用 `null`。仅在真实完整配对且质量相当时计算节省比例，保留负值。公开校准不能证明达到 20% 目标。

按[用量汇总](../software-development-framework/references/eval.md#用量汇总)同时报告成功任务数与每次成功交付用量。未通过任务的消耗也计入分子。
