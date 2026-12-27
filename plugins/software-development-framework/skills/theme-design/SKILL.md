---
name: theme-design
description: "Doppo-Ginkaku · /theme 查看、预览、设置或重置当前项目界面的主题、明暗模式、配色和组件风格，不更改编辑器或系统外观。"
---

# 项目主题设计

更改主题时按[影响范围](../software-development-framework/references/intake.md#影响范围)核对默认值、页面例外、已有选择和需要回看的状态。局部选择不覆盖其他页面或项目。

定位用户指定的项目根目录 `ROOT`，与 Framework 的需求清单使用同一目录。`SCRIPTS` 指本插件内相对本文件的 [../software-development-framework/scripts](../software-development-framework/scripts) 的绝对路径。

## 识别意图

- `/theme show` 或查看主题时只读并说明当前名称、修订、默认模式和主要样式。`theme: null` 表示没有本地偏好，项目自己的样式仍有效。
- `/theme preview`、咨询、仅限本次的要求或 `no-save` 只展示候选和校验结果。`no-save` 在组合请求的所有阶段生效。
- `/theme set` 或明确要求设置、修改项目默认主题时保存本地偏好。`/theme reset` 仅清除此偏好。用户要查看、更正、停用或清除历史取舍时按[设计经验](../software-development-framework/references/design-experience.md)操作，使用 `theme` 范围。
- 要求设计界面时按[设计](../design/SKILL.md)写明作用范围，要求实际改界面时按[开发](../dev/SKILL.md)执行。设置偏好本身不改项目文件、已批准的设计或运行时配置。

## 生成与设置

1. 读取当前值。查找现有样式入口、组件库和品牌规范。以本轮要求为准，局部修改保留未提及的字段和模式。硬性要求冲突时指出受影响项，避免擅自改品牌色或替用户确定范围。
2. 按[主题格式与组件映射](../software-development-framework/references/design-theme.md)把自然语言转成完整配置。有取舍时按[设计经验](../software-development-framework/references/design-experience.md)比较可行方案。用项目里一个典型界面说明主次、控件状态和窄屏表现。不要给不同项目默认套用示例配色。
3. 选择对应命令。`REV` 是刚读取的 `revision`。预览、设置都从标准输入传入完整的 UTF-8 JSON 对象，去掉 Markdown 围栏和外层修订信息。

| 意图 | 命令 |
| --- | --- |
| 查看 | `python3 -B "$SCRIPTS/project_theme.py" --project "$ROOT" show` |
| 预览校验 | `python3 -B "$SCRIPTS/check_design_syntax.py" --format theme -` |
| 明确设置 | `python3 -B "$SCRIPTS/project_theme.py" --project "$ROOT" set "$REV"` |
| 明确重置 | `python3 -B "$SCRIPTS/project_theme.py" --project "$ROOT" reset "$REV"` |

`set` 内置同一校验。失败时报告具体字段并保留原值。遇到修订冲突，重读后对照用户原话合并，避免覆盖并发修改。写后用 `show` 核对内容和修订，说明哪些值来自本次推断。仅在有明确反馈时按[记录规则](../software-development-framework/references/experience-records.md)补齐来源、适用范围和实际结果。
