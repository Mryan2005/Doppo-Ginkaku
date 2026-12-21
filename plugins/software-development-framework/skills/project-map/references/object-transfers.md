# 数据传输

在 3D、2D 或依赖表里右键单个箱子或名称，选「数据传输」。详情栏也有入口。接口主路径从 API 开始，按请求顺序从左向右阅读，例如 `POST /api/favorites → submit() → validate() → save_favorite()`。切换到响应类型时，可核实的调用顺序保持不变。响应对象、状态码和实际返回依据放在下方。点箭头查看传递位置，点文件行号跳到「相关代码」。分支、汇合分别成行，长链可横向滚动。

只有返回记录的接口也从 API 开始，例如 `GET /api/info → info()`。返回结果为 `HTTP 200` 及实际数据。有明确调用方时可从前端箱子查看完整链路。没有调用方证据时不加占位或提示，不借用其他分支的代码。

点击路径中的前端、API、函数、业务流程或数据表卡片，或聚焦卡片后按 Enter，在下方查看选中节点的名称、已有说明及相邻传输。上例中，`validate()` 从 `submit()` 接收对象，并把它传给 `save_favorite()`。只展示当前路径有依据的一侧或两侧。能唯一匹配函数定义时，可查看已有的签名和用途。同一模块内的不同方法、不同分支或重复出现的同一接口分别查看。点「在地图中定位」回到对应箱子。

L4 API 的「数据传输」按钮和「API 调试」并排。也可从调试窗口顶部打开传输图，关闭后继续编辑同一份草稿。打开静态传输图不会发送请求。

### 单个参数与返回结果

即使没有请求体，也要检查路径中的参数。以删除收藏为例，逐段核实后展示 `DELETE /favorites/{id} → Controller.remove() → Service.remove() → Repository.deleteById() → favorites`。下方单列返回结果。控制器明确返回 204 时显示 `HTTP 204 · 无响应体`。不要把状态码画成返回实体，也不要把 MVC 视图名当成实际的 HTTP 正文。

Python 扫描器在没有结构化对象传递的路由上匹配路径占位符和形参，跟踪可解析的直接传参。类型缺失时显示「未标注」。需要跨更多层或使用其他技术栈时，按实际调用位置分段补充。不能仅凭 DELETE 动词推断调用了哪个仓库、操作了哪张表或返回了哪个状态码。

确实只有定义的节点依然可以打开。面板展示单张卡片、已有的表字段与约束、源码位置和定位入口。没有传输证据就不画箭头。

## 证据范围

2D 与 3D 共用同一组传输记录。节点上的 L4、L3、L2、L1 取自箱子所在楼层。保存标注时按真实数据方向记录，响应仍由处理函数返回给 API。查看器将可核实的 API 链路按请求顺序排版，传入、传出与源码依据仍按数据方向解释。不能把响应对象当作请求参数，或凭楼层顺序串接分支。业务流程可根据步骤中明确链接的 API 或精确匹配的文件与行号作为关联入口，不能用整个房间或同文件内的其他方法代替。

- 以定义位置区分同名类型。只展示字段名和声明类型，表名取自明确映射。右键映射表或类所在箱子也可查看相关类型。映射本身不会凭空增加一条数据库读写箭头。
- Python 使用现有静态引用索引。识别有类型字段的类、数据类、模型和显式 ORM 映射，按可解析的路由形参、构造、函数与方法调用、返回值和已等待的异步调用确定方向。用箱子和函数共同标识节点。静态图表示某种对象可能经过哪些位置，不证明某个实例在一次执行中途经所有节点。
- 对 `.js`、`.jsx`、`.mjs`、`.ts`、`.tsx` 中直接使用 `fetch` 或 `axios.get/post/put/patch/delete` 的调用，核对站内字面量路径、HTTP 方法和唯一后端声明。请求体支持匹配 DTO 名的类型参数、字段完全匹配的对象字面量或紧邻的 `const` 对象。`fetch` 需要 `JSON.stringify` 请求体。前端响应依据表示接口约定的返回方向。单个前端文件超过 2 MiB 时跳过。
- 路由动态拼接、跨服务代理、自定义客户端、隐式转换和无法解开的调用可能缺失。先检查具体调用与序列化位置。不能以导入、标量、普通 SQL、外键、同名类或相似字段猜测传输。缺证据时说明缺口，不启动服务、不发请求。

## 补充已核实的路径

涉及 Angular、Spring 等通用扫描器未覆盖的组合时，核实前端的表单类型、客户端方法、基础路径、HTTP 方法、控制器类与方法路由、请求对象、服务调用和持久层声明。注意管理端和其他服务可能有同名路由。依据真实调用位置逐段连接。前端表单只发送部分字段时，在对应箭头的 `detail` 说明，区分接口契约和实际提供的字段。响应要另查返回分支。

手工整理时用 `data = project_map.graph(root)` 作为起点，按既有节点格式补充缺失的调用方和接口。前端调用方用 `kind="local"`、`layers=[0]`、`room="前端调用"`，接口放 API 区，服务和仓储放项目模块。保留文件、行号及各自的唯一 ID。用当前扫描的 `architecture.lines` 加上已核对的源文件行数。只在说明中记录核验范围，勿把对象传输重复写成包依赖。

通用地图用 `scan` 查 `architecture.stamp`、`architecture.lines`、`architecture.transferObjects` 和节点 ID。把以下键合入 [讲解文件](annotated-map.md) 后通过 `--notes` 加载。Android 等人工整理的地图先把核实过的源文件行数放入 `data["architecture"]["lines"]`，使用本次源集修订作为 `stamp`，在 `render` 前调用 `project_map.annotate(data, notes)`。核实每次传递的对象类型、来源与目标方法及其调用位置，转换为不同对象时另开类型。下面的路径、类型和行号仅示范格式。

```json
{
  "architecture": "当前扫描的 stamp",
  "transferObjects": [
    {"id": "models.Favorite", "name": "Favorite", "table": "favorites",
     "file": "Favorite.kt", "line": 3,
     "fields": [{"name": "wordId", "type": "Long"}]}
  ],
  "transfers": [
    {"objectId": "models.Favorite", "kind": "argument",
     "source": "local:MainActivity", "fromFunction": "onSave",
     "target": "local:Store", "toFunction": "save",
     "file": "MainActivity.kt", "line": 31}
  ]
}
```

用已有类型时仅引用 `objectId`。`table` 可省。单值使用 `{"id":"remove.id","name":"id","valueKind":"path","valueType":"Integer","file":"Controller.java","line":12}`，省略 `fields` 和 `table`。`valueKind` 取 `path`、`query`、`parameter`、`return` 或 `view`。

`kind` 可用 `request`、`response`、`argument`、`return`、`read`、`write`、`delete`、`view`。`delete` 必须指向表。`view` 仅用于处理端向 API 边界返回视图名，配合 `valueKind="view"`。按实际流向填写 `source` 和 `target`。同一箱子内传递必须填两个不同的函数名，API 边界不填函数名。不得嵌入默认值、请求内容、实例值、凭据和源码片段。过期标注停用，未解析的节点、类型或无效行号会阻止生成。

### 同一对象参与多个流程

给同一条业务路径的**每一段**加上相同的 `flowId`，值必须是地图中已有的 `kind="flow"` 节点 ID。例如新增收藏与取消收藏都使用 `Favorite` 时，逐段写入各自的流程 ID。共享的仓库方法确有两条调用路径时，分别标注。右键表或仓库后可按业务切换，避免把新增请求接到取消响应。没有可靠流程归属时省略 `flowId`，保留原有对象路径。`flowId` 只标示归属，传输端点仍由 `source`、`target` 和方法名确定。

手工地图中，未发现直接传递的节点可填 `transferHint`，用一句纯文本补充证据范围。验收时分别在 2D、3D 右键各层箱子，核对对象、单值、流程、传输方向、返回结果、源码定位及独立节点。确认 3D 右键拖动仍能平移。
