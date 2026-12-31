# /verify 完成核验

由独立验收代理从当前源码和用户要求寻找反例，执行测试并逐项报告。单独调用不修改项目、不调整原有断言、不自动修复。只执行已确认安全且不影响真实数据的验证。`no-save` 仅核对已有材料，在回复中列出无法新验的部分。

开发中的[日常小改](../../dev/SKILL.md#日常小改)可直接独立复核，不生成正式回执。显式 `/verify`、正式交接、要求回执或项目强制核验时仍执行以下流程。

## 谁来核验

1. 协调者另开无上下文继承、无共享记忆的验收会话，记录宿主提供的真实会话 ID。验收者与开发、设计、设计审查、隐藏测试作者、需求和源码评审各自独立。缺少独立会话时明确报告未完成。各方不传评语、开发者的通过结论、隐藏用例或经验库内容。
2. 验收者先按最新原句、修正和已确认选择恢复完整范围。优先采用当前项目的 `--task` 和获批交接包。无任务时在评审包之外提供[清单](intake.md)条目数组 `--requirements`。保留待定、排除和延期项。无法恢复时只询问缺失部分。
3. 从[当前项目地图](project-context.md)和真实调用点读取实现，检查范围外差异、共享依赖和回归风险。按每条要求写出可证伪的预期，再检查现有断言。覆盖正常、失败、适用的边界和禁止副作用。主动寻找开发者未覆盖的反例，必要时在项目外写临时探针。修复尽量保留相同反例从失败到通过的记录。
4. 验收者固定自己的映射、测试文件和可信测试命令后，由协调者将其与本轮[验收证据](dev-evidence.md)和对应评审回执合并核验。Quick 核查本次针对性证据，Standard 还须有独立需求评审，Rigorous 还要核查[隐藏测试和双评审](rigorous.md)。核验过程不读写项目经验，核验结论不得计分。

## 独立重跑

按[改动范围](dev-evidence.md#改动范围)重新核对本轮可写文件和实际变化。公开回执已有 `edit_scope` 时，传同一组 `--edit-scope "$SCOPE" "$PIN"`，不可用事后重建的基线代替。仍要核对获准文件中的每处实际行为和共享调用方，不以文件名单或指定用例通过替代界面复核。

Quick 存在本次改动时，由验收者本机执行 `python3 -B "$SCRIPTS/dev_scope.py" --project "$PWD" check "$SCOPE" --expected "$PIN" --diff`。逐处核实依据、保留项和相邻页面后，独立重跑附 `--checked-diff` 和刚核对的 `diff_sha256`，不接受开发者代填。Standard 和 Rigorous 从独立评审回执核对差异。涉及 GUI 或跨模块时，缺开工基线或无法实测界面的项目标为未核实，不能只凭自动测试宣称没有越界。

两档 Token 预估都要从实际差异独立重建范围。开发自测的 `testPlan` 不能用作回归计划，延后项仍须纳入受影响范围复核。

`SCRIPTS` 为[共用脚本目录](../scripts)的绝对路径。使用原始评审包和对应回执，包内声明 `mode`。所有模式都须提供当前源码和测试快照，`--base` 评审的差异会重新读取。自动化验收附本轮 `--keep-junit` 留存的原始公开报告和原始 `--map`。通过 `--design` 验收时再附同一候审包。

局部测试通过后，整单验收仍会比对设计和原清单中的状态、操作对象、依赖和保护关系。两份材料冲突时先核实原决定。旧包仅有 ID 和状态时按记录核对，仅有覆盖表时逐项核对有效覆盖。即使缩小测试范围，也不能给未采纳的备选分配文件或测试。

另用项目外的 `VERIFY_MAP` 保存验收者自己的 JSON。整单的键覆盖全部且仅已确认的需求。[分节交付](lifecycle.md#分节批准与交接)则严格等于审核过的 `delivery_scope`。每条 `implementation` 至少给一个快照内的真实实现位置，行号从 1 开始。每个 `assertions` 键为 JUnit 的 `classname#name`，无类名时用 `name`。记录输入、预期与断言所在文件。普通路径相对项目，`@` 开头的临时探针相对映射文件所在目录，须位于项目外。

有[配对用例](design-acceptance.md#反例与对照)时，另选边界输入或执行顺序，分别验证反例和对照。已唯一关联的选择器自动识别，新选择器在对应 `assertions` 条目填 `case`。不能把共享检查重贴为某一侧证据。

```json
{
  "R001": {
    "implementation": ["orders.py:12"],
    "assertions": {
      "tests.test_orders#test_small": {"file": "tests/test_orders.py", "expected": "输入 2，保留 2"},
      "test_probe#test_boundary": {"file": "@test_probe.py", "expected": "输入 5，限制为 4"}
    }
  }
}
```

独立核验优先使用核实过的 `edit_scope.changed`，无开工基线时按本轮评审 Git 差异推导。没有可用差异时从独立映射的实现和测试定位，快照内未改的共享依赖不能自动扩大执行范围。逐一执行映射及所有受影响的候选文件，不受地图展示条数限制。遵守[定向回归规则](dev-evidence.md#按影响筛选自测)，缺口交给独立核查，不用全仓测试兜底。

需要提前核对回归计划时，用编辑后的项目运行 `project_map.py --project "$ROOT" context --stage verify --change orders.py`，将完整 JSON 保存为项目外的 `PLAN`。按实际变更重复传入 `--change`，有 Git 基线时可改用 `--base "$BASE"`。截断时将 `--test-limit` 增至候选总数并重新导出。

传入 `--regression-plan` 时，脚本会核对源码版本并重算候选。有开工或 Git 基线时，计划的变更列表须与真实差异一致，额外必检通过独立映射加入。没有可核实的变更时，若快照额外引出未覆盖的测试，先阻止执行并提示补查基线、独立映射或已核对的计划。查看 `regression_basis`、`regression` 和 `test_files` 核对依据、最终范围与实测结果。静态分析有缺口时按 `gaps` 和动态入口补查。多语言项目用受信的项目测试入口按文件分派对应工具，逐个输出真实 JUnit。不能运行的候选列为未验证，不把 Java、TS 等文件交给 Python 运行器后跳过。

```sh
python3 -B "$SCRIPTS/verify_delivery.py" --project "$ROOT" --mode standard \
  --task "$TASK" --developer "$DEV_SESSION" --packet "$REVIEW_PACKET" --review "$REVIEW_RECEIPT" \
  --map "$MAP" --junit "$JUNIT" --regression-plan "$PLAN" \
  --independent "$VERIFY_SESSION" --independent-map "$VERIFY_MAP" -- \
  python3 -B -m pytest -p no:cacheprovider '{tests}' --junitxml={junit}
```

- Quick 独立任务使用 `--mode quick --requirements "$CHECKLIST"` 替换模式和任务，省略 `--review`，保留开发和验收会话 ID。交接任务使用封存模式和同一 `--handoff "$HANDOFF" --handoff-sha256 "$HANDOFF_SHA256"`，任务标识可沿用交接包。
- 命令由验收者核实。脚本逐文件运行映射和计划中测试的并集，每次将独立参数 `{tests}` 替换为一个真实文件路径，`{junit}` 为本次临时报告位置。每个文件都必须实际收集到用例。JUnit 各层显式声明的用例数、错误数和失败数须分别与明细一致。跨目录时核实测试框架生成的选择器。有需要时使用可信适配器保留真实结果和跳过状态。
- 重跑使用临时 Codex 目录，移除继承的 Codex 配置和 OpenAI 密钥，屏蔽测试日志。满足完整复制条件时优先使用临时只读副本，其他情况仍在所给项目目录执行。需提供独立可丢弃的工作副本、隔离数据和受限权限，关闭写入缓存。脚本会复核文件和输入是否变化，无法鉴别伪造会话或伪造报告的运行器。协调者须核实会话来源，验收者须阅读实际断言。
- UI 等无法输出 JUnit 的项目按项人工操作，记录 `action`、`expected`、`actual` 和 `evidence` 四个非空文本及当前 `snapshot`。单独报告独立观察和未能自动复跑的范围。无证据标记 `unverified`。

## 回放与判定

分节包以 `verification=independent`、`scope_verified=true`、`delivery_verified=false` 且 `verdict=pass` 为该节通过条件。列出其余需求状态 `remaining`。仅从同一当前完整快照重跑后才可判断整单。

只核对已有材料时，从上述命令去掉 `--independent`、`--independent-map`、`--regression-plan` 和 `--` 起的测试命令。独立 Quick 任务还须省略 `--developer`。纯手工回执省略 `--map` 与 `--junit`。回放结果为 `verification=replay`、`rerun=false`、`delivery_verified=false`。此时 `verdict=pass` 仅说明原始回执与输入一致。

整单独立自动核验须同时检查 `verification=independent`、`delivery_verified=true` 和 `verdict=pass`。逐项报告来源、要求、修订、实现位置、输入与预期、断言结果，另列回归文件、通过数及未确认、延期、排除项。有清单时修订为版本号，其余使用清单或交接文件指纹。`fail` 表示实际失败，`blocked` 表示缺证、跳过、未收集、结果歧义或证据失效。列明下一项所需验证。仅核验时止于报告。

## R003 逐项复核静态分析缺口

独立验收时查看 `regression.gaps` 的完整列表。发现缺口后，验收者使用本轮报告中 `project_context.revision`、`gap_review.basis_sha256` 和真实路径，在项目外准备如下 JSON，重跑时在 `--` 前加 `--gap-review "$GAP_REVIEW"`。回放时省略此选项。

```json
{
  "revision": "<本轮独立验收报告中的项目修订>",
  "basis_sha256": "<本轮 gap_review.basis_sha256>",
  "gaps": {
    "policy.cfg": {
      "status": "covered", "requirement": "R001", "selector": "test_probe#test_boundary",
      "reason": "探针读取实际配置，核对输入 5 时返回 4"
    },
    "sample.cfg": {
      "status": "unrelated", "reason": "该示例由演示入口使用，本次订单入口只加载 policy.cfg",
      "evidence": "sample.cfg:1"
    }
  }
}
```

- 补证须指向当前独立映射内的需求和断言，断言及所在文件均须实测通过。排除须说明理由并指向缺口文件的有效非空行。删除的文件可引用本轮快照中仍存在的相关实现行。验收者核实理由与行为的联系。交接包标明且指纹完全一致的已保存设计稿自动列入排除项。
- `gap_review` 分列 `covered`、`unrelated` 和 `unverified`。依据绑定项目、任务、修订、授权范围、验收会话、回归计划、测试命令、文件及原始证据。任何一项变化都需按新报告重新核实。未处理、依据过期或不匹配会阻断通过。所有回归候选仍与映射测试去重并逐文件执行。失败按实测报告。
- 核对 `stability`。项目可按已核实的文件完整复制且支持只读权限时，在临时只读副本中重跑。其他项目在原验证目录重跑，请使用隔离工作区。整套运行前后核对全部输入。每个测试执行前后再核对该测试原件与副本，比较字节指纹、文件标识、大小及纳秒级状态变更和修改时间。缺失路径还检查最近存在的父目录，新增又删除文件也会改变目录状态。用项目外临时目录存放输出，避免在该目录创建无关缓存。文件改回、清单升版或无法取得稳定性依据时，重新核实并验收。
