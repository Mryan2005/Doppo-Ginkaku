# 修改前理解项目

沿用同插件 [project-map](../../project-map/SKILL.md) 的静态索引，只取与问题有关的几条证据。无需生成 HTML、启动服务或把全量索引发给模型。`MAP` 指同级 `project-map` 目录，`ROOT` 为项目根目录。从可信目录、干净的 Python 环境运行，勿加载项目的启动脚本或环境变量。`no-save` 只读，省略安装、重定向和持久化。

## 按阶段查证

1. **wish** 先读项目说明、启动方式、主要模块和对外入口。用业务词和源码名定位当前用户路径。指出已有行为、愿望改变的结果、未确认项。把版本和关键位置随初稿保留，不替用户增加需求。
2. **design** 复核上阶段的版本。为每组需求串起入口、可复用符号、实际调用方、数据与副作用、对应测试。核对同名定义、失败路径、跨模块共享规则及允许的改动边界。逐项附 `文件:行号` 和回归用例，分清事实与推断。
3. **dev** 首次编辑前比对设计版本和本地未提交差异。没有设计时从当前需求独立定位。沿真实入口和旧调用方读实现与断言，先确定要保护的行为。发现更高风险时按模式规则处理。地图变化时重新读受影响路径，更新相关依据并按需重审，禁止直接改指纹。已有改动的恢复任务对比实际差异，勿要求还原用户代码。
4. **verify** 用变更后的源码和入口重查，核对新增调用方、误伤范围、兼容性、漏测和未预期差异。候选测试逐个核实实际断言和本轮结果。不得把搜索命中或没有静态调用当成验收证据。

## 只看所需部分

`STAGE` 取上述英文阶段名。首次用无筛选命令，后续按词查找，同名时按路径、行号和签名选定 ID。

```sh
python3 -B "$MAP/scripts/project_map.py" --project "$ROOT" context --stage "$STAGE" --limit 3
python3 -B "$MAP/scripts/project_map.py" --project "$ROOT" context --stage "$STAGE" --query "$TERM"
python3 -B "$MAP/scripts/project_map.py" --project "$ROOT" context --stage dev --id "$ID" --expect "$REVISION"
```

- Quick 使用 `--brief` 只取概况、目标和上游数量。摘要不用于版本封存。版本绑定用完整的 `context` 输出。
- `roots`、`extensions`、`manifests` 和 `counts` 提供全局概况。`total` 是当前查询的数量。用 `--start` 翻页，`--limit` 限制在 1 到 50。文件名匹配另见 `matchingFiles`。查具体对象时，`sites` 是使用位置，`impact` 是上游 API 和测试候选，`ownerLinks` 是所在模块的关联，不能直接认作该函数的调用。需要更多时用 `read --id`、`read --impact` 分页。遇到回调、动态注册、跨语言边界需手查配置和源码。
- 详细设计在候审 JSON 顶层原样放入 `project_context`，在 `evidence` 写必要的源码摘录。`revision` 是可识别源码、清单和指定文件的内容指纹。影响契约的额外配置用 `--file 相对路径` 逐个加入，跨阶段使用相同参数。保存、封存和交接验证会检查版本。`--expect` 只用于编辑前。验收另取 `context --stage verify` 输出给 `verify_dev_coverage.py --context`。
- 主索引分析 Python、SQL、显式 JPA 表映射和部分原生句柄。其他语言提供文件级概况，未解析路径用项目工具、源码搜索和测试补证。地图依赖缺失、无匹配、新项目或扫描失败时明确缺口，改用可核对的本地依据，无索引时省略版本字段。重要契约仍不明时先澄清。
