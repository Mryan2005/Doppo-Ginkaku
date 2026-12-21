# Framework Approvals

只处理用户指定的项目、目标分支和 PR。`/approve` 保留需求或设计批准含义。开发代理不得给自己的 PR 签发通过结果、投票、调用 App 凭据、使用管理员绕过或代点「确认此版本」。独立验收读 GitHub 的实际数据。App 的两个评审会话不得接收本地项目经验，历史评分不参与审批，审批结果不回写经验。本地 `/verify` 和 CI 自报结果只作定位参考。

## 初始化目标项目

从 [`/init`](../../init/SKILL.md) 进入。仅为选择接入的目标项目准备文件。设 `ROOT` 为核实的目标项目根目录，`INIT` 为插件内[初始化脚本](../scripts/init_approvals.py)的绝对路径。使用 Python 3.10+ 和 [PyYAML](../scripts/requirements-approvals.txt)。选择 [personal](../assets/approvals/personal.yml) 或 [team](../assets/approvals/team.yml) 作为 `MODE`。

```sh
python3 -B "$INIT" --project "$ROOT" --mode "$MODE" --no-save
```

预览与写入使用相同的测试选项。仅在允许落盘时去掉 `--no-save`。脚本只补缺少的文件，保留已有规则和工作流。模式冲突时说明差异，不覆盖。已有工作流需另行核对测试命令与结果格式。

- 脚本将规则写入 `.github/framework/approvals.yml`。测试入口未确定时先只准备规则，报告 `needs_test_suite`，待明确后用同一模式补齐工作流。
- 确认项目无需额外安装就能用 Python unittest 发现 `tests/` 时加 `--unittest`。其他项目加 `--suite-stdin`，从标准输入提供核实过的 Bash 测试步骤，包含所需的依赖安装命令。脚本把步骤嵌入[工作流模板](../assets/approvals/framework-tests.yml.in)，生成 `.github/workflows/framework-tests.yml`，初始化时不执行这些步骤。
- 按真实测试报告将 `counts=通过数/总数` 追加到 `"$GITHUB_OUTPUT"`，失败、跳过、空套件或缺失报告都要返回非零。禁止硬编码通过数或嵌入凭据、GitHub 表达式。保留模板的 PR 版本核对、只读权限和汇总作业。
- 回读文件，向用户区分本地准备、目标分支已落地、App 与 Ruleset 已生效。根据授权按[部署说明](https://github.com/Mryan2005/Doppo-Ginkaku/blob/main/tools/framework-approvals/README.md)完成目标仓库的远端接入，不能把本地生成当成启用成功。

## 合并时判断适用范围

先看目标项目指令和目标分支实际要求的检查。未要求 Framework Approvals 时，按项目本身的合并流程核对最新 PR、必要检查、审查状态、冲突及用户授权，直接使用常规 GitHub 合并工具。不要要求安装 App、选择审批模式或确认绕过。仅有模板、本地配置或候选分支中的文件不会启用远端检查。

目标项目已要求 Merge Gate 时才使用下列审批流程。即使配置已丢失，也不能把必要检查降级为可选。无法核实要求时说明缺少的证据，不把读取错误当作未接入。

## 已接入项目的命令

`MERGE` 为[合并脚本](../scripts/merge.py)的绝对路径，依赖 Python 3.10+、Git 和 [PyYAML](../scripts/requirements-approvals.txt)。GitHub 请求使用当前账号的 `GH_TOKEN` 或 `GITHUB_TOKEN`，不在命令、输出或仓库中保存令牌。不要把 App 的私钥、安装令牌或 Checks 写权限交给开发者。先用项目及 GitHub 上下文定位同一 PR 的 `REPO`、`PR` 和当前目标分支。仅有本地分支时，从已核对的远程跟踪分支取得 `BASE`，明确本地缓存的时效。

```sh
python3 -B "$MERGE" policy --project "$ROOT" --base "$BASE"
python3 -B "$MERGE" check --project "$ROOT" --base "$BASE"
python3 -B "$MERGE" status --repo "$REPO" --pr "$PR"
```

- `/merge policy` 展示目标提交、模式、必要检查、风险人数、个人确认及超时。`policy_present` 只描述目标提交中是否有规则文件，不能据此签发合并许可。
- `/merge check` 比较目标分支与已提交的 HEAD，报告范围、风险、人数、循环和复用，单列本地未提交内容。发现已有 PR 时也查远端状态，区分本地 HEAD 与远端 head。预检不能宣称允许合并。
- `/merge status` 展示当前版本检查、批准进度、失败项和下一步。启用 Ruleset 前，只有项目管理员已提供受信 App ID 时可为 status 增加 `--app-id`。
- `/merge review` 用当前版本启动独立复审。已有明确的公开留言授权时执行下方第一条，向 PR 发布 `/framework review <完整提交>`。未获授权时先说明这条公开内容并征求同意，或引导用户在 Checks 中直接重新运行。提交请求后查询新检查，区分正在执行、已通过和失败。`no-save` 仅查看，不启动。
- `/merge` 用户明确授权合并指定 PR 时才执行下方第二条。先核对目标、最新提交、活动 Ruleset 指定的 App 与成功的同一检查。`HEAD_SHA` 来自刚核验的版本，必须在用户授权范围内。版本变化、未完成或 GitHub 拒绝时停止并报告。禁止修改保护规则重试。

```sh
python3 -B "$MERGE" review --repo "$REPO" --pr "$PR" --post-request
python3 -B "$MERGE" merge --repo "$REPO" --pr "$PR" --expected-head "$HEAD_SHA" --authorized
```
