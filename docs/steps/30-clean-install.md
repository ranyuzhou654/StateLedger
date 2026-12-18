# Step 30：在空项目副本中验证安装、测试与数据复算

- 日期：2026-12-18
- 对应计划：PROJECT_PROPOSAL.md §8、第 10 周，工程复现

## 目标

在没有项目的模型缓存、密钥和既有 results 目录的源码副本中，用 Python 3.11 启动离线核查。避免依赖当前已安装的可编辑包或某一种测试入口。

## 做了什么

- 在 `pyproject.toml` 设置 pytest 的测试目录和仓库根路径。修复三个可以作为首条命令的脚本创建嵌套目录失败的问题。为首次数据核对增加回归测试。
- 将 `o200k_base` 的加载移至使用它的 STALE 历史裁剪函数内。读取原始数据和当前评测无需为此下载编码表。
- 固定数据、提示和证据文件在检出时的 LF 换行。记录本机 Python 3.11.7 的 57 个第三方包版本至 `constraints-macos-arm64-py311.txt`，仅适用于对应平台，无本机路径或密钥。

## 流程

用 `git archive` 取已跟踪的 Python 源码、输入、提示和测试，叠加本步变更，另建空目录。验证环境为本机 Apple Silicon 与 uv 0.9.5。以下命令在副本根目录执行。安装时本机有包缓存，使用了 `--offline`。新机器首次联网安装时省略该选项。历史裁剪的两项测试使用 tiktoken 首次联网下载的官方 o200k_base 表，本次复用系统临时目录中已核对的表。

```bash
uv venv --python 3.11 .venv
uv pip install --offline -r requirements.txt -c constraints-macos-arm64-py311.txt -e .
uv pip check
.venv/bin/python scripts/check_ledgerdial_splits.py
.venv/bin/python scripts/check_query_templates.py
.venv/bin/python scripts/check_query_templates.py --repeat
.venv/bin/python scripts/build_contrasts.py
.venv/bin/python scripts/run_ledgerdial_rules.py
.venv/bin/python scripts/score_ledgerdial_rules.py
.venv/bin/pytest -q
.venv/bin/python -m pytest -q
```

## 结果

两种 pytest 入口在副本中均通过该提交的 66 项测试。依赖自检通过。副本输出 `results/final_analysis/{splits,routing}.json`、`results/ledgerdial_contrast/contrast.jsonl` 与原项目文件经 cmp 比较逐字节一致。再次校验 A、R 的 SHA-256 分别以 `d4f76799` 和 `66dbedf9` 开头。

## 踩坑记录

- 最初直接运行 pytest 有 8 个模块因无法找到 scripts 而未能收集。另一入口在解释器启动时已带入当前目录，掩盖了问题。
- 首次运行数据复核时抛出 FileNotFoundError。已有的 results 目录掩盖了父目录未创建的问题，现已修复。

## 遗留问题与下一步

本步只验证纯本地的数据、诊断和测试。全量重新推理另需模型与判分接口。大模型的并行算子、托管模型快照和采样可能造成重跑差异，交付时另保留可直接核查的计数。
