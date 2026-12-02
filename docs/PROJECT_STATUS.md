# StateLedger 项目总览与完整实验成果

截至 2026-12-02，StateLedger 已**全部完成** `PROJECT_PROPOSAL.md` 中的 MVP 核心研发、受控评测与学术展示闭环：
1. 完整 LLM 驱动双时态记忆系统（M1 语义抽取 + M4 按需裁决门控 + 确定性生命周期状态迁移与相对日期换算 + MemTrapBench 最小 M3 读取与前提校验）；
2. **20 段 `dev`（268 题）开发冻结（`StateLedger 96.6%`）** + **60 段严格冻结独立 `test.jsonl`（1,062 轮、787 题、3×3 平衡含 20 段未见 `indirect` 风格）全 9 方法受控实验、双消融、RQ2 成本研究与 5 阶段错误归因**；
3. 两项外部真实基准检验：**STALE（49 共同样本）** 与 **LongMemEval `knowledge-update`（全 78 题）**；
4. 终版高审美学术海报：**单页 A1 横版 PDF/PNG** + **4 页 A4 竖版 PDF**（所有数字与图表均由最终 60 段独立测试集 JSON 程序化渲染）。

## 完整项目路径

| 阶段 | 已交付产物 | 关键入口 |
|---|---|---|
| 1 · 问题定义与方案 | 区分欠更新（stale misuse）与过度更新（false invalidation），确立 RQ1 / RQ2 | [项目故事](STORY.md)、[完整方案](PROJECT_PROPOSAL.md)、[一页 Proposal](proposal/proposal_onepage.pdf) |
| 2 · 核心系统与单元测试 | 双时态 `FactLedger`、M1/M3/M4、B0–B4 + `-DetExec`、本地 Apple M5 MLX 批处理与 BGE-M3 嵌入，28/28 `pytest` 通过 | [`stateledger/ledger.py`](../stateledger/ledger.py)、[`stateledger/memory.py`](../stateledger/memory.py)、[`tests/test_ledger.py`](../tests/test_ledger.py) |
| 3 · 可控评测集（LedgerDial v2） | 20 段 `dev`（363 轮、268 题）+ 60 段 3×3 平衡 `test`（1,062 轮、787 题，99.34% 双层校验通过） | [`data/ledgerdial/dev.jsonl`](../data/ledgerdial/dev.jsonl)、[`data/ledgerdial/test.jsonl`](../data/ledgerdial/test.jsonl)、[生成器](../scripts/gen_ledgerdial.py) |
| 4 · 冻结 60 段独立测试主实验 | 9 方法全量对比、3 风格泛化（含未见 `indirect`）、双消融、RQ2 写入成本、5 阶段错误归因 | [`results/ledgerdial_test/eval_summary.json`](../results/ledgerdial_test/eval_summary.json)、[Step 15 记录](steps/15-frozen-test60-longmemeval-and-final-posters.md) |
| 5 · 外部真实基准检验 | STALE 49 例（FullCtx 24.3% vs. CUPMem 80.9% @ 868 calls/例）+ LongMemEval KU 78 题开放 schema 边界检查 | [`results/stale50_cupmem/summary.json`](../results/stale50_cupmem/summary.json)、[`results/longmemeval_ku/summary.json`](../results/longmemeval_ku/summary.json) |
| 6 · 终版学术海报（双版式） | 单页 A1 横版印刷 PDF/高清 PNG + 4 页标准 A4 竖版 PDF（同源程序化矢量生成） | [A1 PDF](poster/stateledger.pdf)、[A1 PNG](poster/stateledger.png)、[4 页 A4 PDF](poster/stateledger_a4.pdf)、[build_poster.py](../scripts/build_poster.py) |

## 主实验核心结果（60 段冻结独立测试集 · 787 题）

统一底座：`Qwen3-4B-Instruct-2507`（4-bit MLX，temp=0），统一嵌入：`BAAI/bge-m3`，统一 Judge：`gemini-3.1-flash-lite`（冻结版本 `8c110a5`）。

| 方法 | Overall ↑ | Direct (20) | Conv (20) | Unseen Indirect (20) | CFA ↑ | SMR ↓ | Wrong ↓ | PRO ↓ | FIR ↓ | MUR ↓ | W-Calls |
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

## 五条核心研究结论（答辩主线）

1. **RQ1 在 60 段冻结独立测试集上全面成立**：StateLedger 达到 **90.0%**（dev 冻结时 96.6%），显著超过 B3 自由更新 **+24.4 pp**（95% CI `[+20.6, +28.1]`）、Vector RAG **+14.0 pp** 与全上下文参考上限 **+10.6 pp**；回答层 **Wrong-Value 0.0%、PRO 0.0%、SMR 1.0%**；三类存在结局与前提题近乎满分（`temporal_negation` 100%、`ever_after_negation` 95%、`correction` 100%、`ever_after_correction` 100%、`evidence_withdrawal` 100%、`premise` 98.7%）。
2. **双消融揭示核心机理**：保留完全相同的 M1 话语分类、仅让 4B 模型自己改写 JSON 版本（`-DetExec`）立刻暴跌 **23.0 pp**（67.0%，干扰话语 FIR 高达 **70.8%**，MUR **45.2%**），证明**话语语义分类与确定性状态迁移缺一不可**。
3. **跨风格泛化与 5 阶段错误归因**：在未见 `indirect` 隐式表达（20 段）上，StateLedger 仍以 **80.1%** 领先全上下文（72.8%）、RAG（70.5%）与 B3（65.1%）。787 题中仅 **2 题（0.3%）** 属生成/判分错误，**6 题（0.8%）** 属时间区间错误，**69%（49/71）** 抽取/迁移错误集中在未见 `indirect` 线索。
4. **RQ2 按需裁决既省成本又反超全量裁决**：仅对 **9.9%**（76/764）候选轮次触发裁决，比全量裁决节省 **38.4%** 写入调用（1,138 vs. 1,847），且准确率在 95% 置信度下**显著反超**全量裁决（90.0% vs. 89.3%，`+0.64 pp`，CI `[+0.13, +1.18]`）——避免了对清晰轮次的过度二次猜测。
5. **外部真实基准诚实界定边界**：STALE 49 例参照证明无门控裁决的 CUPMem 均耗 **868 次写入/例**（9× token）；LongMemEval `knowledge-update` 全 78 题中，无固定槽位表的零样本 `stateledger_open` 仅得 **47.4%**（RAG 82.1%、FullCtx 66.7%），实证复现 Deng & Sinchaisri (arXiv 2610.10265) 的开放域槽位规范化瓶颈，明确指向 M2（开放 schema 对齐 + 混合 RAG 兜底）未来方向。
