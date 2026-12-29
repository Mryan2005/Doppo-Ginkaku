# 按需读取定义

从 `context` 或 `read` 取得项目相对路径和符号名。用类、方法、函数或嵌套函数的限定名。支持 Python、TypeScript 和 TSX。首轮省略 `--body`。

```sh
python3 -B "$MAP/scripts/project_map.py" --project "$ROOT" symbol --path src/orders.py --name Order.create --no-save
```

`selected.line` 是声明行，`startLine` 至 `endLine` 含装饰器。签名省略默认值等细节。Python 的 `sites` 只列地图已识别的静态引用，类的 `via` 指向构造方法。遇到 `candidates`，先按限定名或声明行消歧。候选和引用均按 `total` 分页，`--start` 从 0 开始，`--limit` 默认 4，最大 50。

核对实现、边界或失败分支时才加 `--body`。它和 `--line` 均需 `--expect`，取上一次 `symbol` 的 `revision` 或 `context` 的 `project_context.revision`。保持额外的 `--file` 一致。修订变化时重新定位，勿沿用旧行号。

```sh
python3 -B "$MAP/scripts/project_map.py" --project "$ROOT" symbol --path src/orders.py --name Order.create --expect "$REV" --body --no-save
```

TS 和 TSX 使用已有的 tree-sitter-typescript 定位类方法、静态箭头函数和生成器等定义。可按命名空间限定名（如 `Orders.Shop.save`）定位成员，单独的命名空间名不作为查询目标。`candidateCallLines` 仅列同文件的同名调用，须用语言工具核实绑定与跨文件引用。缺少解析器、文件大于 2 MiB 或语法树不完整时按 `gap` 回查。

允许保存时可用 `--index` 复用 `context` 的 Python 索引。展开 Python 正文只解析目标文件，前后仍核对整个项目版本，不改索引。正文只在本次输出，可能包含敏感值。其他语言、解析失败或引用不全时，用语言工具查定义和引用，并核对导入、动态注册、配置及测试。未命中不能证明没有调用方。
