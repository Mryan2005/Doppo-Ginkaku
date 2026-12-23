# Android 项目架构地图标准

适用于 Android 应用、库和混合仓库中的 Android 模块。先核对 Gradle 的 Android 插件、源集、Manifest 和界面入口。明确模块、变体、修订及未覆盖范围。单独出现 Java、Kotlin 或 XML 文件不足以判定 Android。混合项目保留其他模块原有语义，用边连接边界。

## 从源码到四层

按职责给对象选择**唯一主层**。层号从上向下为 L4 到 L1，查看器 `layers` 的索引依次为 0 到 3。房间按功能或数据归属组织。类、资源和操作可以互相引用，引用位置不额外生成文件节点。

| 楼层 | 放什么 | 如何核对 |
| --- | --- | --- |
| L4 界面与导航 | Activity、Fragment、Compose 页面、控件、界面适配器、布局、菜单、导航入口 | 从 Manifest、路由或事件追到实际展示的页面。保留承载界面的 Java/Kotlin 类。每个界面对象都能从详情查看预览或明确的缺口。 |
| L3 业务逻辑 | 只放用户操作和系统事件触发的流程图 | 每步写触发、动作、条件、结果和源码位置。标出返回、失败、重试及终止，连到真实界面、数据和实现。禁止把 `.java`、`.kt`、类或目录摆成节点。证据不足时留空并说明。 |
| L2 数据与存储 | SQLite/Room 表、JSON 数据集、持久化键组、**多语言资源** | 展示结构、生命周期和读写依据。建表 SQL 可定位到 Java/Kotlin 源码。帮助类、DAO、实体实现和解析器本身归 L1。 |
| L1 基础设施 | 非界面的 Java/Kotlin 实现、模型、存储助手、解析、算法、网络与同步实现、依赖、构建、测试和发布 | 按用途分房间，链接实际使用方。区分仅声明的依赖、已调用的实现和测试候选。 |

例如 `MainActivity.java` 和 `activity_main.xml` 在 L4。一次收藏操作的判断与结果在 L3。收藏表、种子 JSON 和翻译资源在 L2。建表类和 JSON 读取器在 L1。从 L2 点建表依据应能到达 L1 的实现位置。只在项目确实存在对应对象时使用这个例子。

## L2 数据详情

- **SQLite / Room** 按库分组，标明库名、版本、表、字段类型、可空性、主外键、约束及索引。优先使用真实 DDL，区分实体推导与实际 SQL。追踪建表、升级、查询、写入和事务失败路径。不同库的同名表分别标识。
- **JSON** 分清打包资源、下载来源、私有快照和内存对象。列出根结构、关键字段、类型与用途。沿代码核对读取顺序、校验、覆盖或原子写入、损坏回退和最后可用版本。未发现某项时标明未知。不要内嵌原始词库、用户记录或凭据。
- **多语言** 按默认资源和实际限定符分组。核对 `values*/` 中的字符串、数组和复数资源，排除明确不可翻译的键。检查缺键、多余键、格式参数和回退来源。默认资源语言需核实。语言选择界面归 L4，资源内容归 L2，切换实现按职责归类。用户输入和业务数据不冒充译文。
- 每个对象给出来源、消费方和相对路径，有依据才标行号。区分静态现状、推断与提案。若用户还要求设计同步，在独立设计区说明账号边界、本地与远端权威、离线队列、删除与冲突处理。不得把计划中的表或服务计入当前实现。

## L4 侧栏预览

1. 从地图、2D 平面、依赖表或搜索选择对象，在同一详情页按“标题和分层 → 界面预览 → 类成员、引用和相关代码”排列。窄屏将详情移到地图下方，选中后滚动到详情。保留返回和关闭。
2. 依照 `setContentView`、Binding、inflate、导航图、Compose 调用或宿主关系绑定界面。一个宿主有多个页面时可切换，默认显示实际入口。菜单、列表项和自绘控件展示自身或标明“关联布局”的宿主。无法定位时说明缺少的依据，禁止套用无关首页。
3. 保留原有布局、层级、颜色、字号、图标与导航顺序。优先用项目资源静态还原，标注布局文件或 Composable、预览来源和动态示例。区分 XML 模拟、关联布局、控件示意与已核实截图。禁止声称模拟图是运行结果。
4. 预览可滚动和放大，支持关闭与 Esc。关闭放大层后保留页面、语言与选中对象。语言选项来自 L2，显示缺失翻译的回退情况。预览内的页面切换仅作用于本地展示，不触发真实业务。
5. 支持 `#L4/local:MainActivity` 这样的直达链接，刷新仍打开对应侧栏。ID 唯一且稳定，重名用模块和包名消歧。层链接如 `#L3` 单独筛选。不要固定示例项目名、入口、语言数、修订参数或域名。

## 生成与交付

通用 `project_map.py html` 不提取 Android UI。由执行 Skill 的代理静态读取源码和资源，在项目外整理经过核对的图数据和预览。不要运行目标代码、加载目标脚本、访问真实接口或修改 App。遵循入口的 `no-save`、输出路径和视图选择。只问设计或某层时按需回答。

使用内置查看器时，以 [project_map.py](../scripts/project_map.py) 的 `graph` 结果为基础，按所选范围补齐或替换节点、边、文件统计和导读。使用 [pm_android.py](../scripts/pm_android.py) 的 `LAYERS` 及 `KINDS`，通过 `project_map.render(data, view="3d")` 或 `view="2d"` 生成独立 HTML。不要把 Android 图数据传给通用的 `--notes`。每个节点包含 `id/name/kind/room/layers/files/summary` 与 `declarations`、`evidence` 列表。L3 使用 `flow`，把步骤引用文件的实际行数补入 `data["architecture"]["lines"]`，用 [chart_steps](../scripts/pm_arch.py) 校验[流程步骤](notes.md)，将返回的列表放在 `evidence`。各步 `next` 为带目标序号及标签的列表，终点为空列表。L2 表用 `table`，资源用 `source`，翻译和 JSON 数据分别标 `resourceType=locale`、`resourceType=json`。源码类用 `local`。边的 `source/target` 使用实际节点 ID。

以本次实际核对的版本为准。仅从可信 Skill 的 `scripts/` 导入模块。用 `data = project_map.graph(Path(ROOT))` 初始化后整理数据，再执行下面的渲染步骤。

以下 Python 片段演示如何把已核对的节点与预览关联。图片由代理按资源生成或取自用户提供的脱敏材料。图片只接收内嵌 PNG、JPEG、WebP。通知列表还可使用下方的结构化预览。复用同一页面时共享键。无法还原的 L4 对象在 `missing` 中逐一注明原因。

```python
import pm_android, project_map

data["layers"] = pm_android.LAYERS
data["kinds"].update(pm_android.KINDS)
data["android"] = {
    "maps": {"local:MainActivity": ["home", "search"]},
    "screens": {
        "home": {"title": "主页", "source": "res/layout/activity_main.xml",
                 "note": "XML 模拟，列表使用示例数据", "images": home_by_locale},
        "search": {"title": "搜索", "source": "res/layout/search.xml",
                   "note": "关联布局，搜索结果为示例", "images": search_by_locale},
    },
    "missing": {},
}
# home_by_locale 等是 {语言或限定符: "data:image/png;base64,..."}，默认项排第一。
page = project_map.render(data, view="2d")
```

## 通知列表预览

发现通知列表时，从页面追到 RecyclerView、ListView 或 Compose 列表的行布局与绑定逻辑。核对未读标记、计数、清空操作、空状态和本地化。不能只展示控件名。已有可靠手机截图时优先使用。需要模拟时，把下列结构放到 `project_map.render` 调用前。将示例键、相对路径、语言和文案换为当前项目核实的内容。页面和实际承载该页面的类可复用同一份预览。保留其他布局与已有预览。

```python
android = data["android"]
android["screens"]["inbox-demo"] = {
    "title": "通知列表", "source": "res/layout/feed.xml", "note": "按绑定逻辑模拟，样式近似",
    "inbox": {
        "itemSource": "res/layout/row.xml", "bindingSource": "FeedAdapter.kt:42",
        "accent": "#1767C4",
        "locales": {
            "简体中文": {
                "count": "{count} 条未读", "empty": "没有新消息", "unreadLabel": "未读", "clear": "清空",
                "rows": [
                    {"title": "导出完成", "body": "示例文档已生成", "unread": True},
                    {"title": "同步完成", "body": "已同步示例项目", "unread": False},
                ],
            },
        },
    },
}
node_id = "source:layout/feed"
android["maps"].setdefault(node_id, []).insert(0, "inbox-demo")
android.get("missing", {}).pop(node_id, None)
```

- 按实际资源为每种语言提供一组 `locales`，默认语言排首位。每组至少有一条未读的虚构消息。禁止读取或内嵌用户收件箱、账号或令牌。只展示本地静态模拟，不运行应用或触发清空操作。
- `accent` 和内嵌图片 `icon` 可选，无清空操作时省略 `clear`。查看器由 `unread` 计算计数，在已读状态隐藏未读点，在空列表隐藏行和清空文案。预览可切换语言与状态。与这些行为不符时，改用单独的静态布局图片。缺少绑定依据时说明缺口。
- `inbox` 与 `images` 互斥。保留 XML 层级图时单独设为次选布局。核对断网、切换语言、放大再关闭和三个列表状态。

## 验收

- 有实体、DTO 或 Kotlin 数据类在界面、API 和处理方法间传递时，按[对象传输](object-transfers.md)填写字段、可核实的表名和每段源码依据。同一实现箱内的方法也要分开。右键核对方向与字段，缺少调用依据时保留缺口。

- 对照实际源集检查节点数量和遗漏原因。L3 只有流程，L2 不摆源码类，多语言归 L2。沿一条真实路径从页面追到流程、数据、实现和失败分支，核对读写方向与源码行号。
- 断网打开导出文件，检查 3D、2D、依赖表和搜索定位同一对象。无 WebGL 时仍可查看预览。检查入口直达、刷新、返回、切换布局和语言、放大关闭、窄屏滚动与重新导出。不存在的 ID 应安全回到地图。
- 分别报告可预览的 L4 对象数、关联或示意情况、缺失原因、未解析动态关系和实际验证范围。未做的检查明确写出。只验证静态预览时不声称 App 已通过运行测试。
