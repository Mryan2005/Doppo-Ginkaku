# 项目三维架构的本地验证

在仓库根目录运行。使用 Python 3.10 或以上，并在独立环境里安装解析依赖。

```sh
python3 -m pip install -r plugins/software-development-framework/skills/project-map/scripts/requirements-map.txt
python3 -B -m unittest discover -s tests -p test_project_map.py
```

查看器交互测试使用 Node、Playwright 和 Chrome 或 Chromium。可设置 `CHROME` 指向本机浏览器，`PYTHON` 指向已装解析依赖的 Python。测试会生成临时示例，并在本机启动模拟 API，结束时一并清理。

```sh
deps=$(mktemp -d)
npm install --prefix "$deps" --ignore-scripts --no-fund --no-audit playwright@1.56.1
NODE_PATH="$deps/node_modules" CHROME=/usr/bin/google-chrome node tools/project-map/test-viewer.cjs
```

查看器使用已入库的 `three.min.js`，安装插件和生成网页无需 npm。更新 Three.js 或修改导出列表时运行 `tools/project-map/build.sh`，复核 MIT 许可声明及生成文件，然后重新跑交互测试。
