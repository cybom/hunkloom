# Hunkloom

为 AI 代码审查整理上下文。选择一个 Git 基线，工具会在给定预算内挑选改动、调用方、相关测试和文档。你可以逐项检查选择理由，调整内容，再复制给模型。

[**在线体验 →**](https://cybom.github.io/hunkloom/#zh) · [English](README.md) · [下载离线演示](https://github.com/cybom/hunkloom/raw/refs/heads/main/docs/index.html) · [算法说明](docs/planner.md) · [MIT](LICENSE)

![退款边界条件示例](docs/workspace.png)

## 两分钟体验

使用 Python 3.10 或更高版本。内置样例是虚构的火车票退款服务，默认只依赖标准库。

```sh
git clone https://github.com/cybom/hunkloom.git
cd hunkloom
python -m hunkloom demo --html review.pack.html --out review.pack.md
```

双击 `review.pack.html`，点击右上角的「中文」。示例中，一次时区修复把 `>=` 改成了 `>`。正好提前 24 小时申请退款的旅客会被拒绝。检查测试文件和政策文档，看看原有约定。拖动预算条，点击「重选」，再看提示词保留了哪些证据。

## 在自己的 Git 项目里使用

```sh
python -m pip install .
hunkloom pack /path/to/repo --base HEAD~1 --query "检查退款边界" --budget 4000 --require-patches --html review.pack.html --out review.pack.md
```

- 默认对比 `HEAD` 和工作区，包括暂存和未暂存的改动。工作区无改动时可用 `--focus src/main.py`、有命中的 `--query` 或更早的提交。
- `--require-patches` 要求已扫描、符合条件的改动全部包含补丁。放不下会退出。超出扫描限制、被排除、被遮盖后差异消失的内容不计入保证。
- `--pin` 至少保留指定文件的一个版本。`--focus` 提升优先级。路径以仓库根目录为准，用正斜线。`--exclude 'internal/*'` 可重复使用。
- `--untracked` 纳入尚未跟踪且未被 Git 忽略的文件。`--manifest review.pack.json` 导出路径、分值和选择理由。
- 已存在的输出默认保留。确认可以覆盖时加 `--force`。省略 `--out` 将 Markdown 写到标准输出。
- 默认按文本估算。`--encoding bytes` 按 UTF-8 字节限制。在本项目目录执行 `python -m pip install ".[tokens]"` 后可指定 `--encoding o200k_base` 或 `cl100k_base`。分词器首次运行可能联网下载词表。命令行会对完整结果重新计数，网页手动改选后按各块相加。请为聊天模板和回答留余量。

## 适用范围

Python 使用语法树解析导入。JS、TS 解析相对路径。路径别名、复杂构建规则和动态依赖可能导致遗漏。其他文本文件通过改动或关键词参与选取。MCP 配置见 [英文说明](README.md#connect-an-mcp-client)。

**请只在可信仓库中运行。** HTML 内含未选中的代码，适合本地查看。JSON 仍有文件名和查询内容。工具不会主动调用语言模型，MCP 客户端可能将结果发送给模型。自动遮盖存在误报和漏报，请先检查最终 Markdown。

运行 `python -m unittest discover -s tests -v` 可验证 Git 扫描、选择算法、隐私处理和 MCP 协议。
