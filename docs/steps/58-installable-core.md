# Step 58：验证可独立安装的账本与完整提示词

- 日期：2026-12-19
- 对应计划：PROJECT_PROPOSAL.md §8，工程复现

## 目标

让复核者能在仓库之外导入九种记忆方法。在只安装 Python 包的情况下，读取全部实验提示词，将配置和推理缓存放在用户目录。

## 做了什么

- 在 `pyproject.toml` 声明构建方式与现有核心依赖，将 `prompts/*.txt` 作为包资源。完整本地模型环境沿用 `requirements.txt`。
- `stateledger/paths.py` 统一解析资源和工作路径。源码与可编辑安装保持原路径。普通安装使用 `~/.stateledger` 读取配置、存放数据和缓存。
- `scripts/check_install.py` 校验提示词字节、全部子模块、九种方法的空请求和缓存位置。加入遗漏文件与换行变化的回归测试。

## 流程

在不带密钥的源码副本中分别建立 Python 3.11.7 的普通安装与可编辑环境。以下命令以副本根目录为起点。联网首次安装可去掉 `--offline`。约束文件只适用于本次 Apple Silicon 环境。

```bash
uv build --wheel --offline --out-dir artifact
uv venv --python 3.11 install-test
uv venv --python 3.11 editable-test
uv pip install --offline --python install-test/bin/python -c constraints-macos-arm64-py311.txt artifact/*.whl
uv pip install --offline --python editable-test/bin/python -c constraints-macos-arm64-py311.txt -e .
uv pip check --python install-test/bin/python
uv pip check --python editable-test/bin/python
mkdir -p home
cd home
HOME="$PWD" ../install-test/bin/python -I ../scripts/check_install.py wheel
HOME="$PWD" ../editable-test/bin/python -I ../scripts/check_install.py editable
```

再在持有原始运行缓存的主仓库执行 `.venv/bin/python -m pytest -q` 和 `.venv/bin/python scripts/verify_memory.py`。

## 结果

`results/report-build/wheel-path` 记录本次构建副本路径。两种安装均通过依赖检查，均导入 26 个模块，核对 16 份提示词，初始化九种方法。当前工作目录 129 项测试通过。主仓库重放 `results/final_analysis/memory_parity.json`，两组共 14,139 个回答与原始输出一致。

## 踩坑记录

过去按模块文件上两级查找提示词，源码可用，默认 wheel 会遗漏资源。同时该路径可能把缓存写入第三方包所在目录。将包内提示词和运行目录分开解决。

## 遗留问题与下一步

核心包只包含库与提示词。运行本地模型还需要对应推理依赖及权重，生成报告需复现包中的证据与脚本。最终出包前从已提交的源码重建 wheel。
