# Framework Approvals 部署

这是独立运行的 GitHub.com App 服务。使用受信的 Framework 发布版本，在开发者工作区和被评审仓库之外部署。更新服务需单独审查和部署。开发插件只调用 [merge.py](../../plugins/software-development-framework/skills/software-development-framework/scripts/merge.py)，不需要 App 的凭据。

## 1. 准备目标分支

- 在需要接入的项目中运行 [`/init`](../../plugins/software-development-framework/skills/init/SKILL.md)。按[初始化说明](../../plugins/software-development-framework/skills/software-development-framework/references/merge.md#初始化目标项目)选择[团队](../../plugins/software-development-framework/skills/software-development-framework/assets/approvals/team.yml)或[个人](../../plugins/software-development-framework/skills/software-development-framework/assets/approvals/personal.yml)模式，生成 `.github/framework/approvals.yml`。Doppo-Ginkaku 源码库只分发模板。完成项目文件准备后，再在目标仓库启用独立服务和必要检查。
- 核对目标项目的测试入口，把根据[工作流模板](../../plugins/software-development-framework/skills/software-development-framework/assets/approvals/framework-tests.yml.in)生成的 `.github/workflows/framework-tests.yml` 放到默认分支和每个受保护的目标分支。保留文件名、`workflow_dispatch` 输入、`Framework tests` 任务及 `Framework result 通过数/总数` 汇总任务。测试失败时返回非零，空套件、跳过、报告缺失、作业失败均不能判通过。
- App 通过 [工作流调度 API](https://docs.github.com/en/rest/actions/workflows#create-a-workflow-dispatch-event) 从目标分支启动一次运行，核对返回的运行 ID、目标 SHA、工作流路径、首次运行、全部作业和结果。只在临时 GitHub 托管运行器检出 `refs/pull/N/head` 并核对输入 SHA。禁止向 PR 测试暴露私钥、模型密钥、生产数据、可写令牌或持久化检出凭据。不要在有权限的工作流中运行不可信代码。参见 [Actions 安全说明](https://docs.github.com/en/actions/reference/security/secure-use)。
- 由维护者在目标分支准备 `.github/framework/requests/<PR号>.json`。可直接使用已批准的 Framework 候审包，或包含 `reviewed_packet` 的交接包。只向评审提供已确认条目、设计、覆盖映射和选定的上下文文件。以下为最小结构。

```json
{
  "requirements": [
    {"id": "R008", "source": "刷新后收藏还在", "text": "重新打开页面后仍展示收藏", "status": "confirmed"}
  ],
  "design": "提交成功后写入用户收藏。页面重新加载时读取该用户的持久化记录。",
  "coverage": {"R008": {"section": "favorites", "tests": ["reload_keeps_favorite"]}},
  "context_files": ["src/favorites.py", "tests/test_favorites.py"]
}
```

`context_files` 可选，指向候选提交内需要一起核实的入口、调用方和断言。缺少目标版本的需求或设计、存在待定项时不会自动信任 PR 作者的说明。纯文档、可识别的纯注释、单独的审批配置或契约元数据走自动检查和对应的人工规则，三项不适用的 AI 检查在页面标明。工作流、服务和其余可执行代码仍需独立审查。调整审批策略、工作流、审核服务或需求契约都按规则变更处理。需要先补契约时用单独的治理 PR，合入后同步开发分支。

## 2. 注册 App

在 GitHub 设置中创建 GitHub App，配置 HTTPS webhook 地址 `https://<host>/webhook` 和独立随机 secret。只安装到选定仓库。保存 App 的数字 ID 与 RSA 私钥。订阅 `pull_request`、`pull_request_review`、`check_run`、`issue_comment` 和 `push`。

| 仓库权限 | 用途 |
| --- | --- |
| Checks 读写 | 由独立服务写入唯一的 Merge Gate 与交互按钮。 |
| Actions 读写 | 调度固定工作流并读取本轮作业。 |
| Pull requests 只读 | 获取实际目标、提交、审核与 PR 评论事件。 |
| Contents 只读、Metadata 只读 | 拉取 Git 对象、核对仓库和用户权限。 |

App 使用短期[安装令牌](https://docs.github.com/en/apps/creating-github-apps/authenticating-with-a-github-app/generating-an-installation-access-token-for-a-github-app)，没有写源码或合并的接口。按钮只接受本 App 的[已验签事件](https://docs.github.com/en/webhooks/using-webhooks/validating-webhook-deliveries)。开发者、测试任务和独立审查会话不持有 App 私钥。

## 3. 运行服务

在独立 Linux 主机上准备 Git、Python 3.10+、受信任的 Codex CLI 与专用服务账号。在本仓库根目录创建虚拟环境，放在工作副本之外。配置环境变量由服务管理器或密钥服务注入。

| 环境变量 | 值 |
| --- | --- |
| `FRAMEWORK_APP_ID` | GitHub App 数字 ID，不是安装 ID。 |
| `FRAMEWORK_TARGETS` | 目标白名单，例如 `{"owner/project":["main","stable"]}`。只选择由维护者保护的分支。 |
| `FRAMEWORK_DATABASE` | 可持久化 SQLite 的绝对文件名。提前建好私有父目录，web 与 worker 共用。 |
| `FRAMEWORK_WEBHOOK_SECRET` | 与 GitHub 相同的随机 secret，仅 web 使用。 |
| `FRAMEWORK_KEY_FILE` | PEM 私钥的受限文件路径，仅 worker 可读。 |
| `CODEX_HOME` 或 `OPENAI_API_KEY` | 仅 worker 使用的专用 Codex 登录目录或模型凭据。 |

```sh
umask 077
python3 -m venv /opt/framework-approvals/venv
. /opt/framework-approvals/venv/bin/activate
python3 -m pip install -r tools/framework-approvals/requirements.txt
gunicorn --chdir tools/framework-approvals --bind 127.0.0.1:8080 app:application
```

另一个受监管进程从同一受信发布目录执行，使用同一虚拟环境。

```sh
umask 077
/opt/framework-approvals/venv/bin/python -B tools/framework-approvals/app.py
```

反向代理终止 TLS 并原样转发签名头和请求体。web 验签、去重、入队后返回 202。每份数据库仅运行一个 worker，避免多个写入者竞相更新同一提交。开发者不能修改数据库。用受限目录、服务账号及日志保留策略保护审查摘要和确认记录。监控异常、积压、死信和投递失败。服务失联时不能依靠它及时撤销已有检查，需暂停受影响合并并在恢复后重审。

worker 从 GitHub 重新拉取目标分支与 PR，在临时裸仓库中比较完整 Git 树。不会加载项目脚本或检出候选源码。Python 静态导入分析复用项目地图。两名只读 Codex 审查员分别使用独立临时目录、会话和工具禁用设置，只接收服务采集的原始材料。变更和选定源码会发给配置的模型，启用前应确认数据处理范围。测试结果是证据之一，未能证明业务行为的断言不能靠 CI 绿灯替代。

隐私检查和安全检查默认且必须为 `required`。源码审查员分别核对数据用途与去向、角色与资源权限，缺少依据不得通过。送审前先在本地检查选定材料，发现疑似个人联系方式或明文凭据时停止发送，检查摘要不显示原值。仅自动检查的变更保留本地静态检查并注明范围。它只能识别部分明文格式。升级后遇到缺少这两项的缓存，重新核验当前提交。

## 4. 绑定真正的合并限制

先用一个测试 PR 检查服务投递、App 名称和 Checks 输出。让仓库管理员检查以下脚本打印的规则。脚本不会调用 GitHub 或修改设置。

```sh
python3 tools/framework-approvals/ruleset.py --app-id "$FRAMEWORK_APP_ID" --branch main
```

在目标仓库 Settings → Rules → Rulesets 使用等效规则，或由管理员通过 [Rulesets API](https://docs.github.com/en/rest/repos/rules#create-a-repository-ruleset) 提交审核后的 JSON。要求 PR、最新目标版本、必要状态检查 `Framework Approvals / Merge Gate`，并指定本 App 为预期来源。不要给开发身份或 App 配置绕过权限。模板中的固定审批人数为 0，动态人数由 App 检查，保留项目已存在的更严格保护。配置后用测试 PR 核对一次失败拦截、一次新提交失效和一次成功，确认预期来源正确。[GitHub Rulesets 说明](https://docs.github.com/en/repositories/configuring-branches-and-merges-in-your-repository/managing-rulesets/available-rules-for-rulesets)

## 5. 运行边界

- 当前实现面向 GitHub.com 单 PR、常规合并，不支持合并队列或 Enterprise Server。相同提交关联多个开放 PR 时阻止放行。目标分支推进后先把最新目标同步到 PR。改投另一分支、更新提交或发起重审会重建检查，旧个人确认失效。
- 超出 380,000 字节的差异、440,000 字节的审查包、超大单个源码文件、Git 子模块或符号链接本身的变化、二进制及无法完整读取的变更均会阻塞。应拆分或由维护者扩展验证适配器，不可只送部分差异。
- 静态检查比较 Python 导入环和函数体，动态调用、跨语言边界和业务复用还需独立源码审查。路径及签名只能辅助判级。用 `paths` 为项目重要目录提高风险级别。
- 公开的 `/framework review <当前完整 SHA>` PR 评论只能请求重审。App 会检查发起者的写权限。个人作者确认只来自当前版本的 GitHub Checks 按钮。重复请求、旧提交、其他 App 或伪造事件不计票。仅在测试和评审完成后等待人工确认，自动阶段超时不允许放行。
