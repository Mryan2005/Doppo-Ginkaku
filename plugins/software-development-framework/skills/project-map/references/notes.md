# 解释文件

UTF-8 JSON 对象。将尖括号字段换成扫描结果或当前项目的真实说明。

```json
{
  "architecture": "<business 返回的 architecture>",
  "notes": [
    {
      "id": "<explain 的 id>",
      "stamp": "<同一条记录的 stamp>",
      "what": "<是什么，解决什么问题>",
      "role": "<在项目中的实际用途、依据或尚未确认的部分>",
      "classes": {
        "<同一个包的 classes[].id>": "<该类承担的职责、调用位置和关键行为>"
      },
      "members": {
        "<scan 中同包的 attributes[].id>": "<这个属性保存什么，谁需要这些信息，如何改变>",
        "<scan 中同包的 methods[].id>": "<这个方法解决什么问题，返回什么，产生哪些关键副作用>"
      }
    }
  ],
  "business": [
    {
      "room": "<功能区>",
      "name": "<简短的动作名称>",
      "summary": "<触发条件和结果>",
      "steps": [
        {
          "text": "<实际行为和关键分支>",
          "file": "<相对项目根目录的 POSIX 文件名>",
          "line": 1,
          "links": ["<business.targets 中的对象 ID>"]
        }
      ]
    }
  ]
}
```

- 每个扫描对象一条 `notes`，`what` 和 `role` 各不超过 400 字。表可另带 `room` 分组名。流程由 `business` 提供，勿在 `notes` 重复添加。
- 有自研类时，在对应的包说明中用 `classes` 逐个记录用途，每条 1 到 400 字。键取自 `explain` 的 `classes[].id`，保留完整相对路径和定义行号。同名类按 ID 区分，无类时省略此字段。`explain` 每个类最多预览 12 个属性名和 12 个方法名，`attributeCount` 与 `methodCount` 给出总数。用 `scan` 查看全量成员、签名和位置。`check` 的 `missingClasses` 列出缺少用途说明的类。
- `members` 按 `scan` 中同一包的 `classes[].attributes[].id` 和 `classes[].methods[].id` 写说明，每条 1 到 400 字，完整保留路径、行号和名称。无成员时可省略。`check` 的 `members` 为总数，`missingMembers` 列出仍需说明的成员 ID。缺少说明或说明过期时仍可查看当前扫描的使用位置。
- 成员的 `uses` 由扫描器生成。按 `file`、`line` 和 `who` 核实使用点。`call` 是调用，`reference` 是函数引用（可包含回调注册），`read`、`write`、`mutate` 分别是读取、写入和修改内容。`callerId` 可指向另一个成员。解释文件只写用途，不要手写引用关系或把一次注册算作调用。
- 步骤行号从 1 开始，按真实执行顺序记录。仅链接该步有依据的目标，没有直接关系时使用空数组。路由和外部句柄接口指向流程，流程指向使用的其他对象。句柄入口沿用扫描所得的 ID，`handle.mode` 的 `window` 表示窗口消息，`object` 表示以句柄为参数的导出操作。不能生成有依据的业务流程时使用空数组。
- `check` 会列出未解释对象和分析警告。扫描给出的是静态证据，需要 Codex 阅读源码核对语义。不能把推导的 SQL 称为数据库原始定义。多个项目的修订与说明不可混用。
