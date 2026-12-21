# 四组评测的公开校准

本目录是[评测流程](../../plugins/software-development-framework/skills/software-development-framework/references/eval.md)的可执行样例。三道题均为原创小程序，全部在本地工作。用例公开，`hidden` 只用于核对隐藏断言的分母。校准结果无法证明任何模型、插件或大型项目的质量或 Token 收益。

从仓库根目录运行以下命令即可校准，无需访问模型或安装额外依赖。

```sh
python3 -B -m unittest discover -s tests -p 'test_eval_benchmark.py' -v
```

测试在临时目录中使用模拟的宿主登记和版本目录，实际运行外置评分器。首次验收、返工、未测值和变动检测均由受控输入验证。三个起点都会触发功能失败，原有行为的回归用例应全部通过。

| 题目 | 关注的行为 |
| --- | --- |
| [词典收藏](favorites/starter/favorites.py) | 词条清理、Unicode 去重、一次性迭代器 |
| [离线采集](retry/starter/collector.py) | 仅超时重试、调用上限、保留返回值与错误 |
| [平台承重](platform/starter/deck.py) | 总重量上限、满载边界、超载短路 |

[套件清单](suite.json) 指定题面、需求与检查标签。[评分器](grade.py) 以被测项目为工作目录，接收检查目录和 JUnit 文件路径两个参数。创建自己的盲测时，另建未公开的套件，独立出题并保留真实宿主日志。
