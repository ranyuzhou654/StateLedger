# Step 15：60 段冻结独立测试集全 9 方法评测、LongMemEval 迁移检查与终版海报刷新

- 日期：2026-12-02
- 对应计划：PROJECT_PROPOSAL.md §5.1–5.2、§6（P0 60 段独立测试集 + P2 LongMemEval 泛化检查 + 5 阶段错误归因）

## 目标

1. 在 commit `8c110a5` 严格冻结系统实现与 prompt 的前提下，于 60 段 3×3 平衡独立测试集 `data/ledgerdial/test.jsonl`（1,062 轮、787 题，含 20 段未见 `indirect` 风格）上运行全部 9 个方法并完成统一 Judge 判分、对话聚类 95% Bootstrap CI、RQ2 成本分析与 EvalMem 式错误归因。
2. 在真实多会话分布外数据集 LongMemEval `knowledge-update` 全部 78 题上测试开放 schema 迁移边界。
3. 将全部最终独立测试与外部迁移结果同步刷新至单页 A1 横版与 4 页 A4 竖版学术海报。

## 做了什么

- **60 段冻结独立测试集全量实验**（[`results/ledgerdial_test/eval_summary.json`](../../results/ledgerdial_test/eval_summary.json)）：
  - 统一底座 `mlx-community/Qwen3-4B-Instruct-2507-4bit`（temp=0）、统一嵌入 `BAAI/bge-m3`、统一 Judge `gemini-3.1-flash-lite`，运行并判分全部 9 方法（B0/B1/B2/B3/B4 + `-DetExec` + StateLedger Never/Selective/Always），产出逐题判决与账本审计轨迹。
  - 新增 [`scripts/error_attribution_ledgerdial.py`](../../scripts/error_attribution_ledgerdial.py)，产出 [`results/ledgerdial_test/error_attribution_stateledger.json`](../../results/ledgerdial_test/error_attribution_stateledger.json)。
- **LongMemEval `knowledge-update`（全 78 题）开放 schema 迁移检查**：
  - 新增 [`scripts/run_longmemeval_ku.py`](../../scripts/run_longmemeval_ku.py)、[`prompts/open_ledger_extract.txt`](../../prompts/open_ledger_extract.txt)、[`prompts/longmemeval_judge.txt`](../../prompts/longmemeval_judge.txt)，对比同一 4B 底座与 `BAAI/bge-m3` 下的 `full_context`、`rag` 与无固定槽位表的 `stateledger_open`，结果存至 [`results/longmemeval_ku/summary.json`](../../results/longmemeval_ku/summary.json)。
- **终版学术海报同步升级**：更新 [`scripts/build_poster.py`](../../scripts/build_poster.py) 与 [`scripts/build_poster_a4.py`](../../scripts/build_poster_a4.py)，以 60 段冻结独立测试集作为核心主实验，新增 3 风格泛化图、5 阶段错误归因与 LongMemEval/STALE 外部对照，重出 A1 PDF/PNG 与 4 页 A4 PDF 并逐页视觉核验。

## 流程

```bash
.venv/bin/python -u scripts/run_ledgerdial_batch.py \
  --data data/ledgerdial/test.jsonl --out results/ledgerdial_test \
  --embed BAAI/bge-m3 --batch-size 30
.venv/bin/python -u scripts/eval_ledgerdial.py \
  --data data/ledgerdial/test.jsonl --run results/ledgerdial_test \
  --judge gemini-3.1-flash-lite --batch-size 24 --workers 1
.venv/bin/python scripts/error_attribution_ledgerdial.py \
  --data data/ledgerdial/test.jsonl --run results/ledgerdial_test --method stateledger
.venv/bin/python -u scripts/run_longmemeval_ku.py \
  --data data/raw/longmemeval/longmemeval_oracle.json \
  --out results/longmemeval_ku --batch-size 6
.venv/bin/python scripts/build_poster.py && .venv/bin/python scripts/build_poster_a4.py
```

## 结果

### 1. LedgerDial v2 冻结 60 段独立测试集（1,062 轮、787 题）

| 方法（统一 `Qwen3-4B-Instruct` + `BAAI/bge-m3`） | Overall ↑ | Direct (20) | Conv (20) | Unseen Indirect (20) | CFA ↑ | SMR ↓ | Wrong ↓ | PRO ↓ | FIR ↓ | MUR ↓ | W-Calls |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| B0 · Window (4t) | 51.2% | 54.2% | 47.0% | 52.5% | 50.3% | 9.3% | 5.1% | 2.5% | — | — | 0 |
| B1 · Rolling Summary | 51.3% | 52.6% | 54.2% | 47.1% | 59.9% | 18.8% | 15.8% | 7.4% | — | — | 1,062 |
| B3 · LLM Free-Update (`-Semantics`) | 65.6% | 65.2% | 66.4% | 65.1% | 68.8% | 17.5% | 49.0% | 43.2% | 26.8% | 37.1% | 1,062 |
| Ablation (`-DetExec`) | 67.0% | 70.5% | 67.9% | 62.5% | 73.5% | 12.3% | 33.2% | 8.6% | 26.4% | 45.2% | 1,847 |
| B2 · Vector RAG (`BAAI/bge-m3`) | 76.0% | 80.3% | 77.1% | 70.5% | 86.4% | 17.0% | 13.4% | 7.4% | — | — | 60 |
| B4 · Full Context (参考上限) | 79.4% | 81.8% | 83.6% | 72.8% | 88.0% | 13.0% | 16.6% | 8.6% | — | — | 0 |
| StateLedger (Never Adj) | 90.2% | 98.5% | 91.6% | 80.5% | 90.7% | 1.2% | 0.0% | 0.0% | 13.3% | 11.3% | 1,062 |
| **StateLedger (Selective · M1+M3+M4)** | **90.0%** | **98.5%** | **91.2%** | **80.1%** | **90.4%** | **1.0%** | **0.0%** | **0.0%** | **13.5%** | **11.3%** | **1,138** |
| StateLedger (Always Adj) | 89.3% | 98.1% | 90.8% | 78.9% | 89.5% | 1.0% | 0.8% | 0.0% | 14.4% | 11.7% | 1,847 |

- **配对 95% 聚类 Bootstrap 差异**：vs. B3 **`+24.40 pp` `[+20.64, +28.10]`**；vs. `-DetExec` **`+23.00 pp` `[+19.82, +26.18]`**；vs. RAG **`+13.98 pp` `[+10.47, +17.61]`**；vs. Full Context **`+10.55 pp` `[+6.60, +14.43]`**；**Selective vs. Always `+0.64 pp` `[+0.13, +1.18]`（显著反超且省 38.4% 写入调用）**。
- **错误归因（79 / 787）**：生成/判分仅 **2 题（0.3%）**，时间区间 **6 题（0.8%）**，抽取/迁移 **71 题（9.0%）**，其中 **69%（49/71）** 落在未见 `indirect` 表达、`direct` 仅 2 题。

### 2. LongMemEval `knowledge-update`（全 78 题真实多会话开放 schema 检查）

- `rag` (`BAAI/bge-m3`)：**64 / 78（82.1%）**
- `full_context`（oracle 会话）：**52 / 78（66.7%）**
- `stateledger_open`（无固定槽位表的零样本蛇形键抽取）：**37 / 78（47.4%）**
- 结论：实证复现 Deng & Sinchaisri（arXiv 2610.10265）的开放域槽位规范化瓶颈——受控 schema 下 StateLedger 压倒性领先（90.0%），无固定 schema 时瓶颈转移至开放键对齐与抽取召回，明确指向 M2（开放 schema 规范化 + RAG 兜底混合检索）未来方向。

## 踩坑记录

- LongMemEval 首批用 `batch_size=26` 跑 14k 字符长会话触发 Apple Metal OOM；调至 `batch_size=6` 后 4 分钟稳过。
- 终版海报视觉审查发现安全边界散点图 `StateLedger` 标签轻微贴近 `B0 Window` 圆点及 RQ2 右标题尾部截断，已微调坐标与短标题后重新导出验收。

## 遗留问题与下一步

PROJECT_PROPOSAL.md 规划的 MVP 全部核心实验（LedgerDial 20 dev + 60 冻结 test 全 9 方法 + 双消融 + RQ2 成本 + STALE 49 例对照 + LongMemEval 78 题迁移检查 + A1/A4 双版学术海报）均已闭环完成。M2 开放 schema 规范化与 M5 GRPO 写入策略按方案留作 Future Work。
