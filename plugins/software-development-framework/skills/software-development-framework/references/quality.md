# 代码质量变化与复用

`/design` 分析多入口、公共契约或复杂模块时，先看已有重复与依赖，再比较直接复用、在原职责内抽取或保持独立的代价。优先解决本次需求触及的风险。已有设计封存后，开发者不能为了降低指标擅自改契约。

## 前后对照

`MAP` 指同级 project-map 目录。开发前将 `BEFORE` 指向项目外尚不存在的文件。完成后同一项目和额外文件范围运行第二条命令。按本轮已确认的修改边界重复添加 `--allow`，未约定时省略。`--file` 可把额外配置或文案纳入变更检测。

```sh
python3 -B "$MAP/scripts/project_map.py" --project "$ROOT" quality --index --baseline "$BEFORE"
python3 -B "$MAP/scripts/project_map.py" --project "$ROOT" quality --index --before "$BEFORE" --allow service --allow tests
```

每次交付说明修改范围、复用位置、受影响旧入口及验证情况。代码任务附 `before`、`metrics`、`delta` 和定位证据。`outOfScope` 是超出预期的路径，需要核对是否属于既有用户改动。`--limit` 控制输出条数，完整数量见对应指标。Quick 仅文案等无代码改动时用实际差异给一行简报。没有基线、无法解析或目标语言未覆盖时明确缺口，使用项目工具或手查，不能将缺测记为零。`no-save` 只读已有资料或运行 `quality --no-save`，不创建快照。

## 指标口径

- Python 生产文件排除 tests、test、test_*.py、*_test.py 和 conftest.py。重复函数体按去掉文档字符串后的相同语法树、至少三条语句所在行识别。每组保留一份，重复语句行按文件和行号去重。比例的分母为可解析生产文件的物理行。相似但不完全相同的业务规则仍要顺调用链检查。
- importCycles 是成环的模块组数。complexFunctions 为分支计数加一超过 10 的函数，longFunctions 超过 60 行，largeClasses 超过 15 个方法。重复的带类型字段集合、相同字面量数据库查询、单步转发、存储层到界面层导入、不可达语句和弃用标记都是复核线索。对照项目自己的分层规则，另查循环查询、动态 SQL、废弃接口调用、未使用实现和过度抽象。
- 需要统计新增规则与复用时，第二条命令可附 `--decisions "$DECISIONS"`。按本轮确认的变更提供下面的 JSON。`declared.rules` 按变更文件中的位置去重，`declared.reuse` 按原有符号 ID 去重并核对解析到的调用。目标符号 ID 或名称改变需要另行复核。该统计依赖提供的对应关系，未提供时不推测业务规则数量。

```json
{"rules":[{"requirement":"R1","file":"service/new.py","line":8}],"reuse":[{"requirement":"R1","file":"service/new.py","line":9,"target":"function:identity.py:4"}]}
```

报告每个值得关注的问题会影响谁、在什么条件下触发，以及有没有更简单且不影响旧契约的实现。指标仅供参考，不用分数决定通过、自动扩大重构范围或代替回归测试。
