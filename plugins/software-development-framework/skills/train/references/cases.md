# 通用训练案例库

不需要先建项目。用 `/train cases` 浏览，或用 `/train cases wish` 只看愿望题。输入 `/train case wish-01` 让插件先试答，再告诉它哪些判断合适。加 `no-save` 可以全程只练习。比如想对照不同阶段，可以接着练 `/train case design-01`，再练 `/train case dev-01`。

每行是同一场景的三个独立练习。后续阶段引入的新条件只对各自题目生效。练习愿望推断时不要参考后两列的题干。

| 场景 | 愿望推断 | 设计取舍 | 开发前核对 |
| --- | --- | --- | --- |
| 收藏词典 | wish-01 | design-01 | dev-01 |
| 任务栏固定 | wish-02 | design-02 | dev-02 |
| 输入预测 | wish-03 | design-03 | dev-03 |
| 并发预约 | wish-04 | design-04 | dev-04 |
| 报表导出 | wish-05 | design-05 | dev-05 |
| 海上平台 | wish-06 | design-06 | dev-06 |
| 采集任务 | wish-07 | design-07 | dev-07 |
| 清理历史 | wish-08 | design-08 | dev-08 |

## 在对话中练习

1. 优先用用户的题。选了方向没出题时，按话题选一道未练过的主问题。连选多个阶段时可以用同一行，逐题试答，分别听取反馈。查目录只返回编号和标题，不开始练习。编号不存在时列可用项，不擅自换题。
2. 用下方工具只读取当前一题。说明编号，原样呈现题干，按[训练步骤](../SKILL.md)独立试答，等用户逐项评价。不得执行题面操作或拿真实项目填补虚构条件。仅在有明确对应关系时使用题目标签检索，换题时按实际题意调整标签。盲答跳过历史。
3. 收到纠正后重答。用户说「换个类似的」时读 `variant`，「试个例外」时读 `exception`。每轮先看新条件，观察该迁移的判断是否保留、已给定的条件是否仍被追问。可直接用 `/train case wish-01 variant` 或 `/train case wish-01 exception`。
4. 仅当用户要求复盘时才用 `/train case wish-01 notes` 看主问题的可选讨论点。区分用户意见与参考思路，指出哪些会随条件改变。看过提示的练习不能再标成盲答。案例及讨论点不用于独立评审、隐藏测试或评测。

## 读取工具

`CASES` 指向本技能中 [cases.py](../scripts/cases.py) 的绝对路径。用 Python 3.10+ 每次只运行对应的一条命令。编号必须从目录精确匹配，阶段与轮次只取本页列出的值。工具只读本地文件，无需网络。缺少脚本或运行环境时说明限制，可以让用户自己出题。

```sh
python3 -B "$CASES" list
python3 -B "$CASES" list wish
python3 -B "$CASES" show wish-01
python3 -B "$CASES" show wish-01 variant
python3 -B "$CASES" show wish-01 exception
python3 -B "$CASES" notes wish-01
```

[题目数据](../assets/cases.json)和[主问题讨论点](case-notes.json)分别存放。维护时为同组练习使用固定编号，追加新题时同步目录和测试。普通练习无需把两个文件装入上下文。

## 与 JitRL 的边界

浏览、读题、对照、换题均不产生奖励。只有用户针对某个动作给出明确教学反馈、项目已确定且允许记忆，才按训练技能原有规则记到本机。`source.ref` 标明题号、轮次和反馈项。以用户实际评价的判断为主题，沿用同一反馈的 ID，换题本身不产生新记录。不可把题目或讨论点导入反馈库。`/train wish list` 仍只列出本项目的已存反馈。
