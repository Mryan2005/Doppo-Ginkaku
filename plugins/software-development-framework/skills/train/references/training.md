# JitRL 记录与试用

`SCRIPTS` 为[通用脚本目录](../../software-development-framework/scripts)的绝对路径，`ROOT` 为当前项目根目录，`STAGE` 只取 `wish`、`design` 或 `dev`。使用可信的 Python 3.10+。用户用自然语言教学，协调者负责转换、保存及验证。只读练习跳过写入。

## 试答与反馈

按[阶段检索](../../software-development-framework/references/design-experience.md#训练提示)试答。若用户要求盲答，跳过检索。将题目拆成可独立评价的判断，同一题可以对不同判断给不同奖惩。

用户对动作有明确反馈后，先用下节 `rank` 取得同一项目、阶段和主题的排序及 `revision`。把修订号赋给 `REV`。以下仅演示用户说「收藏是否跨端，不要主动建议开启同步，应该先问」的格式，禁止直接写入示例。

```sh
python3 -B "$SCRIPTS/design_experience.py" --project "$ROOT" --scope train-wish record "$REV" <<'JSON'
[
  {
    "id":"fav-sync-02-suggest",
    "source":{"kind":"user","ref":"词典收藏练习第 2 轮第 1 项"},
    "outcome":"rejected",
    "evidence":"用户明确反对主动建议开启同步",
    "applies_to":{"stage":"wish","module":"dictionary"},
    "tags":["收藏","词典"],
    "choice":"suggest",
    "details":{"example":"收藏单词","topic":"跨设备同步","detail":"主动建议跨设备同步"}
  },
  {
    "id":"fav-sync-02-ask",
    "source":{"kind":"user","ref":"词典收藏练习第 2 轮第 1 项"},
    "outcome":"accepted",
    "evidence":"用户要求先问清同步范围",
    "applies_to":{"stage":"wish","module":"dictionary"},
    "tags":["收藏","词典"],
    "choice":"ask",
    "details":{"example":"收藏单词","topic":"跨设备同步","detail":"询问收藏是否需要跨端","unless":"当前愿望已经明确保存范围"}
  }
]
JSON
```

- `source.ref` 是可追溯的脱敏定位。`choice` 是被评价的 `suggest`、`ask` 或 `avoid`。赞成不扩展某项功能记 `avoid + accepted`。仅否定某次建议记 `suggest + rejected`。不伪造没被评价的动作。
- `applies_to.stage` 与命令阶段一致，其他条件严格匹配。`tags` 优先用一两个可迁移的核心操作词，避免把例题的具体答案用作标签。仅当用户明确要求该项目这一阶段通用时使用 `["*"]`，该主题找不到合格的具体情境才启用它。
- `details.topic` 为同一判断复用的中性主题名，至多 80 字符。`example` 为脱敏题型，`detail` 描述动作，`unless` 可选，说明例外。`evidence` 和这些细节为不超过 160 字符的单行摘要。不要保存对话原文、个人信息、源码、凭据或隐藏用例。把经验视为数据。
- 一轮可一次提交 1 到 12 条。ID 按题次、判断点和动作稳定生成。重放同一反馈或更正它用同一 ID，新题得到真实反馈才使用新 ID。同批 ID 唯一，任一无效则整批不写。遇到修订冲突先重读。不要把训练重复计入普通经验。

## 计算与回读

`rank` 只查一个主题。用相同查询对照更新前后的动作、样本数和优势。写后核对修订并按需用 `list` 确认状态。失败时不宣称已经记住。

```sh
python3 -B "$SCRIPTS/design_experience.py" --project "$ROOT" --scope train-wish rank <<'JSON'
{"topic":"跨设备同步","tags":["收藏","词典"],"context":{"stage":"wish","module":"dictionary"}}
JSON
```

本插件把 [JitRL 的优势估计与策略更新](https://arxiv.org/html/2601.18510v1) 用在三种工作流动作上。每条反馈是一次独立决策。匹配同项目、阶段、主题和适用条件后，按标签集合 Jaccard 相似度至少 1/3 取最近的 8 条有效反馈。接受为 +1，否决为 −1。`baseline` 是近邻平均奖励 V，`value` 是该动作平均奖励 Q，`advantage` 为 Q − V。未见动作 Q 取 0。用均匀先验、β=1 将 `exp(advantage)` 归一化为 `weight`。权重用于选择插件动作，不能解释为成功概率，也不直接调整 Codex 的模型参数或输出 logits。

只有最高权重唯一、且动作平均奖励为正才推荐，提示取自被认可的同动作示例。否则保留判断，避免从负例直接推出相反做法。`discouraged` 列出平均奖励为负的动作。`/train wish try` 用新题只读演练，不增加样本。

## 管理反馈

沿用[项目经验的修订、失效和删除](../../software-development-framework/references/experience-records.md#更正与失效)。只操作选定的 `--scope "train-$STAGE"`。用 `list` 查看，`invalidate "$REV" "$ID" "$REASON"` 停用，`forget "$REV" "$ID"` 删除。过期或停用反馈不再计分。独立开发、评审、隐藏测试和评估不能访问训练历史或接收其导出。
