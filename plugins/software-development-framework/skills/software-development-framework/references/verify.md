# /verify 完成核验

核验目前实际交付的行为。单独调用不改实现、不改断言、不自动修复。只执行已确认安全且不影响真实数据的验证。`no-save` 仅核对已有材料，在回复中列出无法新验的部分。

核验只用当前需求与本轮证据，不读取或更新项目经验。核验结束后，开发流程的协调者可用公开测试记录已复现的漏测边界。核验员的结论不得计分。

1. 先独立还原用户的完整要求，按最新原句、修正及已确认选择逐项列出 ID、原文、含义和状态。优先用当前项目的 `--task` 和获批交接包。无任务时在评审包之外提供[清单](intake.md)条目数组 `--requirements`。不能用改动、通过的测试或开发者总结倒推分母。没有可恢复的目标时只询问缺失部分。
2. 按[当前项目地图](project-context.md)检查入口、相关调用点、范围外差异和回归风险。按[验收证据](dev-evidence.md)从真实入口复跑。至少查正常、失败和适用的边界与禁止副作用。修复尽量保留失败到通过的反例。每条用可以复现的输入、预期、实际、位置和用例 ID 支撑。对 UI 或无 JUnit 项目，在 `acceptance.requirements.ID` 逐条填写 `action`、`expected`、`actual` 和 `evidence` 四个非空文本字段，附当前 `snapshot`。无证据写 `unverified`，不能用代码存在或构建通过代替。
3. 用同一实现和测试快照按原模式核对。Quick 只查针对性证据，显式 `/verify` 才需要生成核验包。Standard 由独立需求验收员审查。Rigorous 还要核对[隐藏测试和双评审](rigorous.md)。独立会话只收原始证据。完整回执可复用，变动后重跑。当前任务只有局部检查时，只报告该部分。
4. 报告每条要求、实际证据、通过或失败原因、未确认/延期/排除项及通过数。`pass` 才可声明当前范围完成。`fail` 为实际失败，`blocked` 为证据缺口或已失效，二者均列出下一项所需验证。用户只要求核验时止于报告。

## 核对全量回执

`SCRIPTS` 为本 Skill 脚本目录。使用[原始评审包](dev-evidence.md#提交评审)和对应的评审输出，包内声明 `mode`。所有模式均须有当前文件快照，手工观察可用 `dev_snapshot.snapshot_paths`。`--base` 评审的差异由脚本重新读取。机器检查验证输入的一致性，仍须核查原句、测试断言和来源可信度。

```sh
python3 -B "$SCRIPTS/verify_delivery.py" --project "$ROOT" --mode standard \
  --task "$TASK" --developer "$DEV_SESSION" --packet "$REVIEW_PACKET" --review "$REVIEW_RECEIPT" \
  --map "$MAP" --junit "$JUNIT"
```

- 自动化验收使用本轮 `--keep-junit` 保存的原始公开报告及同一 `--map` 重算，通过 `--design` 验收时再附同一候审包。纯手工观察省略 `--map` 与 `--junit`。
- 独立 Quick 任务改用 `--mode quick --requirements "$CHECKLIST" --packet "$REVIEW_PACKET"`，无需开发会话和评审回执。`diff` 填实际差异，有依据的既有行为可用空字符串。
- 交接任务改用封存模式，传入同一 `--handoff "$HANDOFF" --handoff-sha256 "$HANDOFF_SHA256" --developer "$DEV_SESSION"`，任务标识可沿用交接包。Rigorous 评审通过后核验同一评审回执。无独立评审能力时明确该步骤未完成。
