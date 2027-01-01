# 从设计代理交接给开发代理

详细设计进入开发时，协调会话确认范围和授权，分别启动两个不继承上下文的 Agent。宿主不支持时分别新建会话，如两次 `codex exec --ephemeral`。独立评审另开会话，协调者核验证据。

- 设计代理根据原句、确认清单和项目契约交付[详细设计](planning.md)与候审包，到此停止，不改生产代码。
- 开发代理只接收本轮交接材料、项目位置与核验标识，读取实际代码。发现契约冲突或需要改变需求时，定位小节并退回设计。相关内容变更后重新审查和交接。
- 采用主题时交接包中的设计必须包含生效配置与样式映射。开发和审查均按这一版核对，不加载本地主题偏好或历史经验。修改本地偏好不会追溯更改交接包。

## 固定交接版本

使用[审查通过的同一份设计、候审包和回执](syntax-review.md)。`APPROVAL` 指向项目认可的授权依据，包括用户明确授权连续设计和开发的请求。封存只记录已有授权。以下 `SCRIPTS` 指[共用脚本目录](../scripts)的绝对路径，在项目根目录运行。

```sh
python3 "$SCRIPTS/prepare_dev_handoff.py" --project "$PWD" --task "$TASK" \
  seal "$DESIGN" "$PACKET" "$SYNTAX" "$LOGIC" \
  --mode "$MODE" --designer "$DESIGN_SESSION" --authorization-reference "$APPROVAL" > "$HANDOFF"
```

`MODE` 为当前任务选定的 `quick`、`standard` 或 `rigorous`。封存后交接、公开验证和评审沿用此模式。模式变更时核对新增要求并重新封存，原有有效设计及回执可复用。无引导清单时省略 `--task`。含[项目地图版本](project-context.md)时保存、封存和编辑前核验都传 `--project`。旧包缺少版本时，先对照当前源码重新核实影响。有独立骨架时在 `seal` 后另传[骨架回执](syntax-review.md#保存前核对回执) `--artifact-receipts <JSON>`。

建档任务无论是否使用 `--save-design`，新交接包都记录 `intake_revision`。开工、测试和评审前核对任务、修订和完整条目。若清单已更新，用[两版差异](intake.md#只读取本轮变化)定位受影响的内容，复核后重新封存。旧包若没有修订信息，完整比对条目只能确认内容一致，无法识别中途改回原文的情况。

协调者把交接文件和它的 SHA-256 分别交给开发会话。开发代理在修改前核验会话、设计和最新清单，核对候审包绑定的项目版本后从交接包读取原型。开始实现后改用本轮验收快照，避免用编辑前的指纹检查开发结果。

```sh
python3 "$SCRIPTS/prepare_dev_handoff.py" --project "$PWD" verify "$HANDOFF" \
  --expected "$HANDOFF_SHA256" --developer "$DEV_SESSION"
```

## 部分需求

若只批准独立部分，使用[分节批准与交接](lifecycle.md#分节批准与交接)。完整任务指纹及修订仍须匹配，执行范围和整单完成判定分开。仅指定窄测或分节双审不能直接交接。

## 快速开发先保存文稿

`/quick-dev` 沿用同一套交接命令。在 `seal` 末尾追加 `--quick-dev --save-design`，让协调者先写入审核过的设计。开发者用 `verify` 追加 `--quick-dev` 复查。只读请求不启动交接，误传 `--no-save` 时两步都会拒绝。旧版 `/dev` 的 `--mode quick` 仍可单独使用。以下示例中 `SCRIPTS` 为[共用脚本目录](../scripts)的绝对路径。候审文件、回执和交接包放在项目外的私有临时目录，`ROOT` 为目标项目根目录。

```sh
python3 -B "$SCRIPTS/prepare_dev_handoff.py" --project "$ROOT" --task "$TASK" \
  seal "$DESIGN" "$PACKET" "$SYNTAX" "$LOGIC" \
  --mode "$MODE" --designer "$DESIGN_SESSION" --authorization-reference "$APPROVAL" \
  --quick-dev --save-design > "$HANDOFF"
```

- `TASK` 取[清单](intake.md)的任务 UUID，`MODE` 取已选档位，`APPROVAL` 指向本次明确要求保存并开发的原始请求或项目要求的批准依据。保存前仍按[独立审查](syntax-review.md)取得并核验回执。独立原型照常提供 `--artifact-receipts`。用完整的设计阶段地图绑定项目版本，不用简略查询代替。
- [按需求归档](requirement-drafts.md)并更新索引。`design_file` 定位首份设计或明确指定的完整导出，`design_files` 存在时逐份校验。随稿封存的 `wish_files` 核对每份设计对应的 `wish.md`。原稿缺失或被改写时，先核对受影响的需求和初步方案。`design_sha256` 始终绑定双审的完整候审原文。多稿时 `dev_scope.py start --design` 传项目外的这份原文，不能只传第一份分稿。相同内容可重试。
- 无法生成语义地图时，手查相关源码、未识别文件及契约。候审包缺少 `project_context` 时，脚本在保存前用静态文件清单生成 `pre_edit_context`，开发前再比对。这只核实从保存到开工之间的已识别文件，不能证明更早的设计依据未变化。
- 只有命令成功且交接包含 `design_file`、`design_revision` 和 `design_sha256` 才交给开发者。交接文件指纹取完整输出字节的 SHA-256，由协调者另行传递。开发者运行上面的 `verify`，确认 `verdict` 为 `ready`、文稿和修订与本次任务一致。被删除、被修改、清单已更新或项目版本不匹配时停止，回到受影响的设计小节重新核实。
- 实现后的公开测试、变更审查和独立验收继续传同一交接包。用 `--snapshot` 指定实现和测试文件，公开测试自动把已保存的文稿纳入快照并在测试结束后复核。项目代码改动后重新提取验收上下文，保留已审文稿原文。
- `no-save`、只问用法或尚未授权开发时，跳过上述写入和开发。单独的 `seal` 保持原行为，不创建项目文稿。

## 开发验收与评审

候审包带 `project_context` 时，开发后重新采集 `context --stage verify`，公开验收传 `--context "$CURRENT_CONTEXT"`，手工验收则在 `acceptance` 放入新 `project_context`。同一批额外配置仍用 `--file` 指定，有删除或调整时另记原因。

交接不改变用户选择的模式。Quick 只做本次范围的针对性检查并保留已获批的验收要求。其余按[实现与验证](delivery.md#实现与验证)开发，再走 Standard 的[独立验收](dev-evidence.md#提交评审)或 Rigorous 的[隐藏测试与双评审](rigorous.md)。`verify_dev_coverage.py` 和 `review_dev_change.py` 都传入同一组 `--handoff "$HANDOFF" --handoff-sha256 "$HANDOFF_SHA256" --developer "$DEV_SESSION"`。工具沿用封存的任务标识。没有任务时验收仍须列出需求 ID。

| 指纹所指内容 | 字段对应关系 |
| --- | --- |
| 设计 Markdown 的 UTF-8 字节 | 交接包、交接验证结果和逻辑回执的 `design_sha256`。 |
| 原始候审 JSON 文件 | 交接包的 `packet_sha256`，逻辑回执的 `sha256`，开发验收回执和开发评审输入的 `design_sha256`。 |
| 完整交接文件 | 协调者给出的 `HANDOFF_SHA256`，验收回执的 `handoff_sha256`。 |
