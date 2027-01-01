# 导图与设计稿共用的页面数据

`FLOW` 为本技能绝对路径。转换由当前 Agent 完成，不要求用户填写 JSON。脚本只读取、校验和展示，所有命令从项目根目录运行，附件仅在本地处理。

## 读取附件

对可访问的现代 `.xmind` 运行 `python3 -I -B "$FLOW/scripts/read_xmind.py" -- "$FILE"`。按工作表读 `rootTopic`、含浮动主题的 `children`、备注、标签和内部引用。用 `relationships` 两端的 ID 回查主题，结合操作语义、显式箭头和工作表默认样式看方向。端点编号不代表先后。加密、旧版 XML、过大或损坏时说明具体缺口，可用已有截图或文字继续。不要声称已读不可见内容。

## 在对话中交付

先将有依据的内容归一为以下结构，第一页是初始查看项。每个值用非空单行文本，未知可选字段省略。`id` 以英文字母开头，后接字母、数字或下划线。页面和操作的 `source` 指明依据。显示项保留层级路径。每个 `on` 分支只填一种结果，`to` 引用页 ID，`effect` 记录本页变化，`ask` 保留问题。只有 `to` 可带 `carry` 和 `back`。

```json
{"pages":[
  {"id":"search","name":"查词页","source":"图一 / 查词","show":["搜索框","结果列表 › 词条、粤拼、简释"],"actions":[
    {"on":"点词条","to":"detail","carry":"词条 ID","back":"保留搜索词与列表位置"},
    {"on":"点星标","when":"已登录","effect":"切换收藏"},
    {"on":"点星标","when":"未登录","ask":"提示登录还是跳转？"}]},
  {"id":"detail","name":"词条详情页","source":"图一 / 词条详情","show":["释义","例句"]}
]}
```

使用 Node.js 20+。将数据通过标准输入传给以下命令，不把附件文字拼入命令。每次只生成需要的形式。

- 交互草图用 `node "$FLOW/scripts/page_flow.mjs" --inline-dir "$VIS_DIR"`。`VIS_DIR` 取宿主为本线程列出的项目外可视化目录。按宿主 `visualize` 约定把返回的 `inline` 对象嵌入最终回复。无宿主支持、`no-save` 或只要文字时不要生成交互文件。
- 仅查看跳转用 `node "$FLOW/scripts/page_flow.mjs" --no-save`。有原图时按下方命令加 `--no-save`，在回复中同时展示原图转写和跳转。缺 Node 时按相同字段直接给 Markdown 与 Mermaid。遵守[文档格式](../software-development-framework/references/planning.md#文档格式)，正文保留转写层级，不嵌入 JSON、图片或交互文件。
- 导图中的「上一步」只回到先前查看的节点。编辑后点「应用到导图」，跳转设计和各页入口立即重算。这些是本轮草稿。「将修改带回 /design」只在用户操作后交回变更。宿主不支持时可复制相同内容，也可直接用自然语言修改。

## 合入设计文稿

用[索引](../software-development-framework/references/requirement-drafts.md)找到所属需求。核对任务、修订和小节。导图随该需求的 `design.md` 一起修订。命令只向标准输出给候审 Markdown，不得把输出重定向到原稿或另存独立导图。

```sh
node "$FLOW/scripts/page_flow.mjs" --section "$SECTION" --document "$DESIGN" --map "$FILE"
```

- 标准输入仍传 `pages`。稳定的 `SECTION` 用需求 ID 或小节标识，字母、数字和下划线可用点或短横线连接。新稿省略 `--document`，把结果嵌进同一份完整候审稿。已有稿只替换匹配的生成段，首次追加。人工已有同义小节时核对归并，避免重复。标记异常、人工改动或来源冲突时不强行覆盖。
- XMind 用 `--map` 指向原附件。截图、文本导图省略该参数，在输入顶层与 `pages` 并列加入 `"sheets":[{"id":"s1","title":"图一","rootTopic":{"id":"a","title":"查词","children":{"attached":[{"id":"b","title":"列表","evidence":"右上"}]}}}]`。连线按工作表 `relationships` 记录 `id,title,end1Id,end2Id,evidence`，不确定处加 `uncertain`。原图只转写实际看到的内容，推断放在设计和待确认项。只改跳转时不再传导图，原文层级保留。局部新图先合并未变枝再交完整转写。
- 核对同一修订的原图层级、页面、跳转、界面语句、伪代码和验收。按[保存前核对回执](../software-development-framework/references/syntax-review.md#保存前核对回执)审查全文。已建档的完整详细稿用 `verify_design_receipts.py` 的 `--save-design` 保存并回读，检查原文分支和页面小节都在同一份 `.md` 里。保留旧修订，报告实际路径和待确认项。缺少生成环境时手工整理相同 Markdown，审查要求不变。

## 接收修改

把回传的 `edits` 与**当前设计稿中可核实的最新** `pages` 同放在输入对象中。每项 `before`、`after` 是同 ID 的整页，新增时前者为 null，移除时后者为 null。自然语言修改和新图修改也按此生成差异。缺最新稿先回查原文和本轮上下文，不拿回传的旧页充当最新稿。

`--json` 仅预览修改结果。合稿时把同一份 **修改前的 pages 和 edits** 直接传给 `--section "$SECTION" --document "$DESIGN"`，保留基线核对。冲突时保留原稿，逐页核对差异后重算。修改标为本轮编辑，原图出处只供追溯。合稿后用新稿重新生成视图。
