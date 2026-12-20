# 从设计代理交接给开发代理

详细设计进入开发时，协调会话确认范围和授权，分别启动两个不继承上下文的 Agent。宿主不支持时分别新建会话，如两次 `codex exec --ephemeral`。独立评审另开会话，协调者核验证据。

- 设计代理根据原句、确认清单和项目契约交付[详细设计](planning.md)与候审包，到此停止，不改生产代码。
- 开发代理只接收本轮交接材料、项目位置与核验标识，读取实际代码。发现契约冲突或需要改变需求时，定位小节并退回设计。相关内容变更后重新审查和交接。
- 采用主题时交接包中的设计必须包含生效配置与样式映射。开发和审查均按这一版核对，不加载本地主题偏好或历史经验。修改本地偏好不会追溯更改交接包。

## 固定交接版本

使用[审查通过的同一份设计、候审包和回执](syntax-review.md)。`APPROVAL` 指向项目认可的授权依据，包括用户明确授权连续设计和开发的请求。封存只记录已有授权。以下 `SCRIPTS` 指当前 Skill 的脚本目录，在项目根目录运行。

```sh
python3 "$SCRIPTS/prepare_dev_handoff.py" --project "$PWD" --task "$TASK" \
  seal "$DESIGN" "$PACKET" "$SYNTAX" "$LOGIC" \
  --mode "$MODE" --designer "$DESIGN_SESSION" --authorization-reference "$APPROVAL" > "$HANDOFF"
```

`MODE` 为当前任务选定的 `quick`、`standard` 或 `rigorous`。封存后交接、公开验证和评审沿用此模式。模式变更时核对新增要求并重新封存，原有有效设计及回执可复用。无引导清单时省略 `--task`。含[项目地图版本](project-context.md)时保存、封存和编辑前核验都传 `--project`。旧包缺少版本时，先对照当前源码重新核实影响。有独立骨架时在 `seal` 后另传[骨架回执](syntax-review.md#保存前核对回执) `--artifact-receipts <JSON>`。

协调者把交接文件和它的 SHA-256 分别交给开发会话。开发代理在修改前核验会话、设计和最新清单，核对候审包绑定的项目版本后从交接包读取原型。开始实现后改用本轮验收快照，避免用编辑前的指纹检查开发结果。

```sh
python3 "$SCRIPTS/prepare_dev_handoff.py" --project "$PWD" verify "$HANDOFF" \
  --expected "$HANDOFF_SHA256" --developer "$DEV_SESSION"
```

## 开发验收与评审

候审包带 `project_context` 时，开发后重新采集 `context --stage verify`，公开验收传 `--context "$CURRENT_CONTEXT"`，手工验收则在 `acceptance` 放入新 `project_context`。同一批额外配置仍用 `--file` 指定，有删除或调整时另记原因。

交接不改变用户选择的模式。Quick 只做本次范围的针对性检查并保留已获批的验收要求。其余按[实现与验证](delivery.md#实现与验证)开发，再走 Standard 的[独立验收](dev-evidence.md#提交评审)或 Rigorous 的[隐藏测试与双评审](rigorous.md)。`verify_dev_coverage.py` 和 `review_dev_change.py` 都传入同一组 `--handoff "$HANDOFF" --handoff-sha256 "$HANDOFF_SHA256" --developer "$DEV_SESSION"`。工具沿用封存的任务标识。没有任务时验收仍须列出需求 ID。

| 指纹所指内容 | 字段对应关系 |
| --- | --- |
| 设计 Markdown 的 UTF-8 字节 | 交接包、交接验证结果和逻辑回执的 `design_sha256`。 |
| 原始候审 JSON 文件 | 交接包的 `packet_sha256`，逻辑回执的 `sha256`，开发验收回执和开发评审输入的 `design_sha256`。 |
| 完整交接文件 | 协调者给出的 `HANDOFF_SHA256`，验收回执的 `handoff_sha256`。 |
