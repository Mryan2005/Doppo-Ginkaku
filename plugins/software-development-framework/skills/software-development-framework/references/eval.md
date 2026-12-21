# /eval 插件准确率对照

只比较两组在同一批任务上的实际结果。单项工作是否完成用 [/verify](verify.md)。评估不修改原项目或发布作品。`no-save` 只读已有结果，缺少成对数据时说明缺口，不能估算提升。

配对评估期间两组、出题与评分会话都禁用项目经验读写，防止污染比较。若要衡量某段上下文有没有帮助，另做只改变该段上下文的对照。全部结束后，协调者才能依据实际用量和相同验收结果记入[Token 经验](experience-records.md)，不可用 `/eval` 的准确率差值估算用量。

## 选择任务

优先使用用户指定任务和匿名化的项目起点。无指定时可用仓库的[词典样例](https://github.com/Mryan2005/GPT-Skill-Software-Development-Framework/tree/main/benchmarks/dictionary)，或按下述格式从项目建立一组覆盖典型变更的可执行小任务。项目外、插件外准备 `SUITE`，每题放入 `题号/starter/` 干净起点和 `题号/checks/` 评分用例。使用可信的独立验收者按原始需求预先写好区分错误实现的断言，先检查能检出原问题。评分目录、答案和另一组输出不交给开发会话。公开样例只用于校准。不要复制私有凭据、环境、依赖缓存或无关文件。

`suite.json` 每题独立列出需求和 JUnit 选择器。评估前确认所有原句都有对应的行为断言，各组取得完全相同的题面。选择器应覆盖整个评分报告。

```json
{"cases":[{"id":"suggest","prompt":"修复词典联想。","requirements":{"R1":"空白输入返回空列表。"},"mapping":{"R1":["acceptance#test_blank"]}}]}
```

## 实施

`RUN` 为项目外一个尚不存在的专用目录。`SCRIPTS` 指本 Skill 脚本目录。用同一 Python、依赖和可信测试入口。下面是 pytest 示例，其他项目可直接替换为输出 JUnit 的命令。适配器以 0 表示通过，1 表示存在 JUnit `failure` 断言失败，运行错误和其他退出码视为评估不完整。每组在临时副本中执行，`{checks}` 是外置测试目录，`{junit}` 是本轮报告文件。仅在无凭据、无真实副作用的隔离测试环境运行，临时目录本身不能隔离不可信代码。

```sh
python3 -B "$SCRIPTS/eval_framework.py" prepare --suite "$SUITE" --run "$RUN" \
  --model "$MODEL" --budget "$BUDGET" --trials 1 -- \
  python3 -B -m pytest -p no:cacheprovider --rootdir={checks} {checks}/acceptance.py --junitxml={junit}
```

1. 单独保留 `expected`。按 `jobs` 顺序，每个 `work/题号/轮次/组别` 交给全新、无记忆继承的独立会话。只发对应的 `题号.txt` 和独立工作区。两组模型、推理强度、工具、时间、重试预算和起点一致。`baseline` 禁用本插件，`framework` 启用同一固定版本的本插件并按 Skill 执行。核对实际激活情况。禁止借用前一组的经验、答案或把评分器交给任一组。不同轮交替先后顺序。
2. 协调者据宿主记录填写 `sessions.json` 每项实际的 `session`、`model`、`budget` 和布尔 `framework`，保留执行日志供核查。脚本只能校验这些记录是否一致。两边完成后再统一评分，不根据初次结果修改用例、重新抽题或选择最好的一轮。无法开启独立会话或无法证明激活状态时只交付准备结果，说明缺口。
3. 使用相同的入口评分。每组报告有缺项、多项、歧义、跳过、命令异常或不成对时为 `incomplete`。修好评估环境后复核，不能删掉不利样本。如实现本身无法启动，为此预设可执行的失败断言。

```sh
python3 -B "$SCRIPTS/eval_framework.py" score --suite "$SUITE" --run "$RUN" --expected "$EXPECTED" -- \
  python3 -B -m pytest -p no:cacheprovider --rootdir={checks} {checks}/acceptance.py --junitxml={junit}
```

## 报告

分别列 `requirements` 和 `tasks` 两组通过数、分母、通过率、`change_pp`（启用减基线的百分点）、改善、退步和持平数量。每条需求的所有断言通过才计一条，整题全过才计一题。按 `pairs` 定位改善与退步的题号和需求 ID。写明题型、独立题数、轮次、插件版本、模型、预算和限制。重复轮次不等于独立题目。零提升和负值照实报告。小样本不外推，模拟结果、单组通过率或静态检查不计为插件收益。
