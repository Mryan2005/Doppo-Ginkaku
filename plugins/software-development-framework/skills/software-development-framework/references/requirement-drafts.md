# 按需求保存与检索

每条需求一个目录。任务 UUID 隔离同号需求。小任务省略模块层，大任务先按已知功能分组。

```text
docs/requirements/
  INDEX.md
  product.md
  <任务UUID>/
    B001/
      business.md
    收藏/
      R001/
        wish.md
        design.md
```

已有项目用 [`/init`](../../init/references/as-built.md#反推业务建模) 反推时，每条业务流程在任务下独立保存一次。`B001/business.md` 的「关联需求」可以含多个 R 编号，`wish.md` 通过「业务流程」引用一个或多个 B 编号。跨模块共用，不在各需求中复制流程。业务稿保留送审时的关联，后续增改需求从当前 `wish.md` 的索引反查共用流程，不改原流程。保存时核对同一任务的流程文件与索引，失效引用先修正。旧两稿结构仍可读。

## 按需找稿

[产品定义](../../product/SKILL.md)由项目共享。优先沿用项目约定，默认直接读 `docs/requirements/product.md`，无需遍历任务。单独获准保存时只修订这份原稿，按下文用 `reindex` 更新索引，保留人工修改。完整初始化随双审稿一次保存。产品定义不占用 B、R 编号。

`DRAFTS` 指向 [requirement_drafts.py](../scripts/requirement_drafts.py)，`ROOT` 为项目根目录。知道任务时加 `--task "$TASK"`。只有功能名时先查关键词，确定 ID 后查同一目录的两稿。

```sh
python3 "$DRAFTS" --project "$ROOT" search 收藏
python3 "$DRAFTS" --project "$ROOT" search R001 --task "$TASK" --stage business
python3 "$DRAFTS" --project "$ROOT" search B001 --task "$TASK" --stage wish
python3 "$DRAFTS" --project "$ROOT" search R001 --task "$TASK" --stage design
```

默认只查可点击的 Markdown 索引。按编号、模块、标题、业务流程、关联需求、需求摘要、初步方案、模型、小节和用例名定位。最多返回 3 条短摘录。按需传 `--module 收藏`、`--limit 1` 或按 `next_offset` 传 `--offset`。仅索引不足时缩小范围后加 `--text` 查正文。查跨模块的业务流程时不加模块过滤。只打开命中行所在小节、对应约束、依赖和验收。不要把整份索引或全部文稿发给模型。

索引只作定位。核对任务、修订、原文和授权。跨任务重号先消歧，`outdated` 或无修订的稿件不能直接实施。目录缺失、冲突、人工改动或查询无结果时按已知路径回查，不能断定需求不存在。授权重建时用 `reindex`，只整理标准目录中的稿件，不覆盖正文。新发现或已手改的文件不自动获得审批。

## 保存与修订

- `/business-model` 单独保存业务稿时，沿用任务与流程编号。文件标题写明编号和业务名称，标明事实或拟议目标及其来源。先核对索引与原稿，写后用 `reindex` 登记标准路径，按任务和流程编号回读。单独登记不构成批准。`/init` 已在同一批次写入索引，无需再重建。
- `/wish` 获准保存且清单核齐后运行下方第一条。用 [清单](intake.md) 的 `text` 写完整业务场景、边界和可验收结果。保留原话、状态与关联 ID。在 `wish.md` 先写需求分析，再写 `preliminary` 的总体流程、模块分工和取舍。仅分析或旧稿无方案时不补空节，不建空 `design.md`。大任务首次存稿时，`save-wish`、`--save-design` 或 `init_design.py` 可重复传 `--module 收藏=R001,R002`。同一需求只放一个模块，跨模块通过 ID 关联。
- 补充或更正同一目标用原 ID 和 [update](intake.md#本地记录入口)。仅详细设计改变且已有已审稿时，用第二条推进一次修订，拿返回的新修订重新送审。已有新修订不重复推进。只有新方案需要独立展开时才另编 ID，保留与原需求的关系。
- `/design` 只用[保存入口](syntax-review.md)或[快速开发交接](handoff.md)。按 `coverage` 明确每个需求的小节和测试。按[建模与详细设计](planning.md#设计小节)分清模型与实现细节，专属内容置于对应小节内，公共条款放独立公共节，联合设计明确列出共同承担的 ID。双审整份候审原文后，按映射将实际小节和共享内容保存到各自的 `design.md`。直接设计可按清单补齐缺失的 `wish.md`。分节交付只处理已审且获准的范围。
- 默认在原目录修订，更新索引，不按日期或修订号复制文件。未变更的稿件不重写。人工修改和不同内容的同版写入会被拦住，先核对差异，保留原文，必要时再请用户决定如何合并。只有明确要求额外导出时才指定完整稿路径。
- 讨论、预览、只读评审和 `no-save` 不建目录、不升版、不重建索引。设计片段、伪代码与源码骨架仍须独立审查，不能通过清单绕过。

```sh
python3 "$DRAFTS" --project "$ROOT" save-wish "$TASK" "$REV"
python3 "$INTAKE" --project "$ROOT" revise-design "$TASK" "$REV"
```

## 拆分指定旧稿

只有用户明确要求拆分并选定文件后，先按下方命令核对映射，再去掉 `--no-save` 执行。仅复制指定稿到独立的 `legacy-…` 目录，保留原文，不创建任务、批准或开发交接。

```sh
python3 "$DRAFTS" --project "$ROOT" split docs/design.md --no-save
```

识别围栏外的 `## 需求分析（/wish）` 和 `## 建模与详细设计（/design）`，按 `- R001 · …` 条目和带对应编号的设计标题拆分。合稿中的产品定义仅指回原文，避免复制到每个业务和需求下。编号缺失、歧义或格式不符时按[旧稿编号](intake.md#旧稿需求编号)核对，不擅自补号、分派内容或改写。需要对照源码重新建模时另走[反推](../../init/references/as-built.md)。
