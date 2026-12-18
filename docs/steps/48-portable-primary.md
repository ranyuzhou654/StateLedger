# Step 48：把主评测逐题证据做成可独立重放的附件

- 日期：2026-12-19
- 对应计划：PROJECT_PROPOSAL.md §8、§11，发布可追溯的审计轨迹

## 目标

没有模型权重、密钥、原机器的缓存和运行目录，也能从合成评测逐轮还原账本，读取九个系统的真实回答并重建查看器。

## 做了什么

- `docs/report/evidence/primary-trace.jsonl.xz` 每行一段对话，仅含论文主实验的合成材料和逐题证据。保留抽取候选、复核决定、版本、来源、九种回答、自动判决和附加复核编号。不含模型缓存、密钥、外部基准原文和运行日志。由 Python 标准库 lzma 压缩，Git 按二进制保存。附件加入证据校验清单。
- `stateledger/ledgerdial/explorer.py` 提供同一数据在 HTML 与压缩 JSONL 间的转换。写入页面前转义可能影响脚本边界的内容。
- `scripts/export_trace.py` 在原实验机生成附件。`scripts/replay_trace.py` 默认读压缩证据，也接受已有的本地 HTML。逐项重放通过后，使用 `--html` 重建独立查看器。只检查指定题可直接用 `--probe`，原始轮号从 0 开始。

## 流程

在带原始缓存的实验机执行第一组命令。第二组命令只使用仓库的代码、数据和本轮附件。定稿后两组逐段计数与所有补充检验一并存入 `docs/report/evidence`，第二组的 `--evidence` 随即可省略。

```bash
f=docs/report/evidence/primary-trace.jsonl.xz
.venv/bin/python scripts/export_trace.py --archive "$f" --out results/report-build/trace-proof.html
folder=results/report-build/trial-evidence
mkdir -p "$folder"
cp "$f" "$folder"
.venv/bin/python scripts/export_evidence.py --dest "$folder" --splits test replication
```

```bash
python3.11 -S -m scripts.replay_trace --evidence "$folder" --html results/report-build/trace-rebuilt.html
python3.11 -S -m scripts.replay_trace --probe replication-01-p9 --through 18
cmp results/report-build/trace-proof.html results/report-build/trace-rebuilt.html
node scripts/check_trace.cjs results/report-build/trace-rebuilt.html
.venv/bin/pytest -q
```

最后两项测试分别需要 Node、Playwright、Chrome 及项目的 Python 测试环境。查看和重建页面均不需要 Node。

## 结果

- 附件 523,900 字节，SHA-256 为 `4f2bfe00df2484d50a7c784552ed1bb8a3c5213aaffe901059231ea09a09fe03`。检查解压内容未检出本机路径、API 密钥、外部网址和认证信息。
- A 与 R 的 120 段对话、2,118 个用户轮、27,844 个中间读数、183 次裁决、1,571 题、14,139 条回答的核对通过。由本机原缓存和压缩附件分别生成的 HTML 逐字节一致。
- `replication-01-p9` 末轮，按需版本保留 Cedar & Pine Studio，B3 改为 Lumen Analytics。查看器双语、移动布局、两组筛选和时间轴检查通过。102 项 pytest 通过。

## 踩坑记录

只有原实验机的缓存能提供抽取候选和真实的逐次裁决内容。仅给聚合表会让读者无法辨别错误来自哪轮。本步将研究所需的观测量抽出，原始缓存仍保留在本地。

## 遗留问题与下一步

重放检验的是已观测模型输出经过状态机及汇总程序后的结果。重新做模型推理需要原来的模型和提示，输出也可能随推理环境或在线服务改变。
