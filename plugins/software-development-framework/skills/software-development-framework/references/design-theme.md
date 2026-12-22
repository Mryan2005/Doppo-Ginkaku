# 从主题偏好到界面设计

用 [主题 Skill](../../theme-design/SKILL.md) 的 `show` 读取本项目偏好。当前要求和已确认的设计约束优先，已有组件能满足要求就复用。局部覆盖只作用于指定页面或任务。没有偏好时沿用项目规范，项目也没有时从阅读、录入或浏览等核心任务出发。涉及未定取舍时可查[主题经验](design-experience.md)。

## 配置格式

用 `theme` 围栏保存一个严格 JSON 对象。示例面向长时间阅读的词典，浅色用暖底，暗色降低大面积亮度，强调色区分主操作。

```theme
{
  "name": "纸墨青",
  "default": "system",
  "modes": {
    "light": {
      "background": "#FAF8F2", "surface": "#FFFFFF",
      "text": "#1D2830", "muted": "#455866",
      "accent": "#005F62", "onAccent": "#FFFFFF"
    },
    "dark": {
      "background": "#101D22", "surface": "#192D32",
      "text": "#F4FAFA", "muted": "#B7CBCE",
      "accent": "#70E0CC", "onAccent": "#0D2625"
    }
  },
  "tokens": {"font.body":"system-ui, sans-serif", "line.body":"1.65", "space.unit":"4px", "radius.control":"6px"}
}
```

复用示例结构，按项目扩展 `focus`、`danger` 等角色。`tokens` 可用于排版、间距、圆角和动效。按目标属性验证后再映射，禁止直接执行或拼接成任意样式、脚本。

[主题校验器](../scripts/design_theme.py)检查配置和[普通文字对比度](https://www.w3.org/WAI/WCAG22/Understanding/contrast-minimum.html)。透明叠层、图片、额外颜色、其他文字组合及实际组件状态另行验证。

## 映射与交接

1. `/wish` 在初稿中保留用户的视觉目标与范围。`/design` 若采用主题，把实际生效的完整配置写入设计一次，旁注来源、偏好修订（如有）及局部覆盖。其他小节引用它。复用现有设计系统时列出对应变量和组件位置，避免平行维护第二套样式。
2. [界面语句](design-ui.md)中的 `<按钮 类型="提交" 绑定样式 primary>查询</按钮>` 通过 `primary` 样式将背景和文字分别绑定到 `accent` 和 `onAccent`，正文与注释分别用 `text` 和 `muted`。把角色映射到现有 CSS 变量或平台主题 API，写清字号层级、行距、留白和主操作位置。按实际需求处理悬停、聚焦、按下、禁用和错误，不只靠颜色传意。
3. 设计验收写出默认模式、系统外观变化或固定模式下的预期结果。切换控件和偏好持久化按需求单独决定。用长文本、窄屏、键盘焦点、减弱动画等场景验证相关组件。主题块不替代行为、骨架和测试，设计落盘仍走[独立审查](syntax-review.md)。
