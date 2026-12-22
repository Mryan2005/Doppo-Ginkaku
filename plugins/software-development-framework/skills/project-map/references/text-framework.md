# 从项目资料提取设计依据

## 记录项目知识

`--notes` 的 JSON 对象可增加 `knowledge` 数组。每条摘要单独指定 `scope`，分别为 `architecture`、`modules`、`contracts`。所有条目绑定本次扫描的 `architecture`。以下为结构示例，替换为核实过的相对位置、原始文件字节 SHA-256 和项目事实。

```json
{
  "architecture": "<当前图修订>",
  "knowledge": [
    {
      "scope": "contracts",
      "kind": "design",
      "confirmed": true,
      "file": "docs/design.md",
      "line": 17,
      "sha256": "<设计文档摘要>",
      "text": "已确认的取消操作返回 HTTP 200 和处理结果。",
      "difference": {
        "file": "orders.py",
        "line": 42,
        "text": "处理函数返回 HTTP 204，无响应体。"
      }
    }
  ]
}
```

- `document` 引用项目内普通文档，`design` 另需明确的确认依据和 `confirmed: true`。支持 `.md`、`.mdx`、`.rst`、`.txt`。`map` 引用已核对的业务说明及其实际相对源码位置，无需文档摘要。说明最多 400 字。`difference` 只在存在差异时给出，包含现有源码位置及可观察行为。来源变更时重新核对，不能仅更新摘要。
- 脚本额外检查 README.md 与 docs 下普通 Markdown 中同一行明确的单条路由和单个 HTTP 状态码。只比对精确且唯一的方法与路径，忽略未识别的接口和业务码，不擅自确认设计。只有说明材料的目标、没有对应实现时列入待核对项，不注册成现有接口。
