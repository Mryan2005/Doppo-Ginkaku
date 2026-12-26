# 生成与检查

通过[生成器](../../software-development-framework/scripts/generate_test_data.py)把构造好的场景从标准输入一次交给 Python 3.10 或以上。`GEN` 是该脚本绝对路径。使用 `python3 -B`，将原文作为数据传入，避免 shell 插值。脚本离线展开样例、校验结构和伪代码，判断标准的业务正确性由你按用户规则复核。

| 产物 | 参数 | 顶层数组 | 文件 |
| --- | --- | --- | --- |
| 测试用例 | `--kind cases` | `cases` | `test-cases.md` |
| 训练集 | `--kind dataset` | `samples` | `train.jsonl` |
| 两者 | `--kind both` | 两个数组 | 两类文件 |

用户要求每条测试配一条训练样例时加 `--paired`。两组记录数量相等、顺序对应、输入一致。测试有 `expected_output` 时两边的结果也要相同。默认两组输入互不重复。

上表为默认格式。明确要求统一为 JSONL 时加 `--format jsonl`，测试用例也会生成 `test-cases.jsonl`。人员练习加 `--format markdown`，训练集改出 `exercises.md` 和 `answers.md`。只传所需数组。

用户给定条数时加 `--case-count N` 或 `--sample-count N` 限制展开后的总数。预览用 `--no-save`，解开输出中 `files` 的文本展示给用户。需落盘时改用 `--project "$ROOT" --out "outputs/test-data/本次主题"`，只写全新目录。输出包含计数和相对路径。已有目标保持原样。

- 两类记录都有唯一的 `id` 和 `input`。单个输入可以是任意 JSON 值。测试名用合法标识符，动作以 `input_data` 引用输入。可选的 `given` 和必填的 `when` 是逐行语句数组。
- 测试预期二选一。返回值明确时优先用 `expected_output`，让 `when` 以 `result = check(input_data)` 一类的赋值结束。生成器自动生成断言，JSONL 保留原值和类型。需核对副作用、异常或多个观察点时改用 `then` 数组，每行用 `assert` 或「验证」。
- 训练记录另有 `expected_output` 和非空字符串数组 `criteria`。保持原始类型。人员练习把任务写进 `input`，不要把答案写进题号。实际数据、凭据和隐藏试题不作为样本来源。
- 相同操作和预期可用 `inputs` 替代 `input` 批量生成，自动追加 `_1`、`_2` 等。可用 `fields` 指定列名，每行按相同顺序给值。不同预期分开写。数组本身是一个输入时用 `input`。

例如用户说「一次只能借 1 至 5 本书，给两个越界测试和两条允许借阅的训练数据，数量字段叫 count」。

```sh
python3 -B "$GEN" --kind both --case-count 2 --sample-count 2 --no-save <<'JSON'
{
  "cases": [
    {"id":"reject_count","fields":["count"],"inputs":[[0],[6]],"when":["allowed = can_borrow(input_data)"],"expected_output":false}
  ],
  "samples": [
    {"id":"Q","fields":["count"],"inputs":[[1],[5]],"expected_output":true,"criteria":["数量是整数且在 1 至 5 之间，两个端点都允许。"]}
  ]
}
JSON
```
