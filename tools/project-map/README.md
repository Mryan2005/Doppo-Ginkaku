# 项目地图的本地验证

在仓库根目录运行。使用 Python 3.10 或以上，并在独立环境里安装解析依赖。

```sh
python3 -m pip install -r plugins/software-development-framework/skills/project-map/scripts/requirements-map.txt
python3 -B -m unittest discover -s tests -p 'test_project_map*.py'
```

## 验证多项目地图

在子命令前为每个项目传入一次 `--project`。以下示例需要将三个变量设为要分析的项目目录。

```sh
python3 -B plugins/software-development-framework/skills/project-map/scripts/project_map.py --project "$WEB" --project "$API" --project "$LIB" html --view 2d
python3 -B tests/test_project_map_multi.py --demo > /tmp/multi-project-map.html
```

[多项目关系](../../plugins/software-development-framework/skills/project-map/references/multiple-projects.md)说明自动匹配和手动标注范围。合成示例覆盖词典前端、API 服务和本地公共组件。测试核对同名隔离、路由歧义、路径绑定、源码变化及旧标注失效。

## 软件体检

从可信环境运行以下命令，`ROOT` 设为目标项目根目录。体检只读已存在的源码，不写 HTML、缓存或项目文件。

```sh
python3 -B plugins/software-development-framework/skills/project-map/scripts/project_map.py --project "$ROOT" analyze --limit 5
```

`--path src` 可重复指定相对目录或文件，只检查选定范围内的依赖。`--start` 从 0 开始，`--limit` 为 1 到 30，分别限制 `risks` 和 `ideas` 的条数。每类线索轮流展示，每组最多列四处。`checks` 提供验证建议。用 `scanned`、`skipped` 和 `unreadableCount` 说明覆盖限制。无法解析的文件和缺少的运行数据不能当作通过。

## 查看器测试

查看器交互测试使用 Node、Playwright 和 Chrome 或 Chromium。可设置 `CHROME` 指向本机浏览器，`PYTHON` 指向已装解析依赖的 Python。测试会生成临时示例，并在本机启动模拟 API，结束时一并清理。

```sh
deps=$(mktemp -d)
npm install --prefix "$deps" --ignore-scripts --no-fund --no-audit playwright@1.56.1
NODE_PATH="$deps/node_modules" CHROME=/usr/bin/google-chrome node tools/project-map/test-viewer.cjs
NODE_PATH="$deps/node_modules" CHROME=/usr/bin/google-chrome node tools/project-map/test-reading.cjs
NODE_PATH="$deps/node_modules" CHROME=/usr/bin/google-chrome node tools/project-map/test-android.cjs
NODE_PATH="$deps/node_modules" CHROME=/usr/bin/google-chrome node tools/project-map/test-transfers.cjs
NODE_PATH="$deps/node_modules" CHROME=/usr/bin/google-chrome node tools/project-map/test-multi.cjs
```

`test-transfers.cjs` 验证词典收藏请求与响应、同箱函数、字段、映射表、源码跳转和右键平移。运行 `python3 -B tests/test_project_map_clients.py > /tmp/dictionary-map.html` 可生成离线示例。

`test-viewer.cjs` 先在示例项目中直接运行 `html`，离线打开生成的文件，核对三维视图、搜索、快速了解和依赖表。另验证 2D 直接打开、视图切换、无 WebGL 浏览、依赖线、缩放平移和重新导出的初始视图。再对带讲解的导出检查常驻搜索栏、按类型浏览、同名结果、接口与处理函数、类成员、嵌套函数源码、流程步骤、表字段和依赖版本。搜索阶段单独核对无外部请求，再用本地模拟 API 验证调试功能。

`test-reading.cjs` 生成 1,201 个 Python 文件，覆盖 1,200 个类、一个依赖大量模块的入口和被上百处调用的方法。检查「快速了解」子页面的直接访问、刷新、前进后退、重新导出、地图状态恢复和源码跳转，也覆盖分组、列表翻页、源码跨页定位和缺少 WebGL 的情况。另用独立项目核对函数引用、跨文件调用、同一入口的多条路径、候选测试分页和源码跳转。输出的 `bytes` 是不同命令返回的 UTF-8 数据量，无法据此推算扫描时长或完整会话的 token。

按[Android 项目架构地图标准](../../plugins/software-development-framework/skills/project-map/references/android-map.md)，`test-android.cjs` 用合成数据验证 L4 直达和刷新、离线图片、布局与语言切换、放大返回、窄屏和楼层筛选。Python 测试另外核对分层和缺少预览的原因。样例不含真实项目数据。

查看器使用已入库的 `three.min.js`，安装插件和生成网页无需 npm。更新 Three.js 或修改导出列表时运行 `tools/project-map/build.sh`，复核 MIT 许可声明及生成文件，然后重新跑交互测试。
