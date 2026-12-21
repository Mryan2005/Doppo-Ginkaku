---
name: merge
description: "Doppo-Ginkaku · /merge check、review、status、policy 及获授权的 PR 合并。需求或设计的批准使用 /approve。"
---

# 按项目规则合并

先核对目标仓库、目标分支、PR、最新提交及项目实际要求。开发代理不能签发许可、代为投票或代点确认。

- 默认按目标项目约定和 GitHub 实际保护规则处理。未接入的仓库（包括 Doppo-Ginkaku 自身）使用正常 PR 流程，不要求 Framework App、额外批准或豁免确认。已获授权时按实际检查与合并条件操作，核对结果。不要在合并时启动 `/init`。
- 只有目标项目要求 Framework Approvals 时才按[合并说明](../software-development-framework/references/merge.md)使用[审批脚本](../software-development-framework/scripts/merge.py)。插件内模板、单独的示例文件和 PR 新增配置都不能证明检查已启用。实际要求的检查缺失、失败或无法核实时不得绕过。

以下是已接入项目的命令。未接入时，查询直接报告项目实际规则与 GitHub 状态，复审不发送 Framework 评论。

| 命令 | 执行与核验 |
| --- | --- |
| `/merge policy` | 展示目标修订的个人或团队规则、必要检查、人数、失效条件与超时设置。 |
| `/merge check` | 比较目标分支与已提交变更，列出风险、复用、架构及未提交差异。有 PR 时区分本地预检和远端结果。 |
| `/merge status` | 读取当前提交的 GitHub Checks、有效审批与阻塞项，标明尚未配置或无法验证的条件。 |
| `/merge review` | 根据已获授权的范围请求独立复审。通过公开评论触发时须有明确发言授权。复查当前提交的审查进度。 |
| `/merge` | 有明确合并授权才执行。核对 Ruleset 绑定、可信 App、必要检查和批准都对应当前提交。提交变化、超时或检查失败即停。成功后查合并状态与提交。 |

只问能否合并或 `no-save` 时仅查询，不发评论、不启动复审、不合并。报告当前版本、依据、阻塞和实际执行结果。缺少远端证据时不得用本地测试作出通过结论。
