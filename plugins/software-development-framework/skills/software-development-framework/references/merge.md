# Framework Approvals

只处理用户指定的项目、目标分支和 PR。`/approve` 保留需求或设计批准含义。开发代理不得给自己的 PR 签发通过结果、投票、调用 App 凭据、使用管理员绕过或代点「确认此版本」。独立验收读 GitHub 的实际数据。App 的两个评审会话不得接收本地项目经验，历史评分不参与审批，审批结果不回写经验。本地 `/verify` 和 CI 自报结果只作定位参考。

## 命令

`MERGE` 为当前 Skill 的 `scripts/merge.py`，依赖 Python 3.10+、Git 和 [PyYAML](../scripts/requirements-approvals.txt)。GitHub 请求使用当前账号的 `GH_TOKEN` 或 `GITHUB_TOKEN`，不在命令、输出或仓库中保存令牌。不要把 App 的私钥、安装令牌或 Checks 写权限交给开发者。先用项目及 GitHub 上下文定位同一 PR 的 `REPO`、`PR` 和当前目标分支。仅有本地分支时，从已核对的远程跟踪分支取得 `BASE`，明确本地缓存的时效。

```sh
python3 -B "$MERGE" policy --project "$ROOT" --base "$BASE"
python3 -B "$MERGE" check --project "$ROOT" --base "$BASE"
python3 -B "$MERGE" status --repo "$REPO" --pr "$PR"
```

- `/merge policy` 展示目标提交、模式、必要检查、风险人数、个人确认及超时。仅 PR 内有规则时说明待引导安装。项目可从[个人模板](../assets/approvals/personal.yml)或[团队配置](https://github.com/Mryan2005/GPT-Skill-Software-Development-Framework/blob/main/.github/framework/approvals.yml)起步。
- `/merge check` 比较目标分支与已提交的 HEAD，报告范围、风险、人数、循环和复用，单列本地未提交内容。发现已有 PR 时也查远端状态，区分本地 HEAD 与远端 head。预检不能宣称允许合并。
- `/merge status` 展示当前版本检查、批准进度、失败项和下一步。启用 Ruleset 前，只有项目管理员已提供受信 App ID 时可为 status 增加 `--app-id`。
- `/merge review` 用当前版本启动独立复审。已有明确的公开留言授权时执行下方第一条，向 PR 发布 `/framework review <完整提交>`。未获授权时先说明这条公开内容并征求同意，或引导用户在 Checks 中直接重新运行。提交请求后查询新检查，区分正在执行、已通过和失败。`no-save` 仅查看，不启动。
- `/merge` 用户明确授权合并指定 PR 时才执行下方第二条。先核对目标、最新提交、活动 Ruleset 指定的 App 与成功的同一检查。`HEAD_SHA` 来自刚核验的版本，必须在用户授权范围内。版本变化、未完成或 GitHub 拒绝时停止并报告。禁止修改保护规则重试。

```sh
python3 -B "$MERGE" review --repo "$REPO" --pr "$PR" --post-request
python3 -B "$MERGE" merge --repo "$REPO" --pr "$PR" --expected-head "$HEAD_SHA" --authorized
```

[安装 GitHub App、Actions 及 Ruleset](https://github.com/Mryan2005/GPT-Skill-Software-Development-Framework/wiki/Framework-Approvals)。启用 Skill 本身不会让 GitHub 阻止合并。
