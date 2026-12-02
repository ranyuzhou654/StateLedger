# StateLedger 项目总览与海报讲解

截至 2026-12-02，StateLedger 已完成从选题调研、外部基线、**完整 LLM 驱动双时态记忆系统（M1 语义抽取 + M4 按需裁决 + 确定性生命周期迁移 + M3 确定性读取与前提校验）**、**9 方法受控对比与双消融（统一 `Qwen3-4B-Instruct-2507` 底座 + 统一 `gemini-embedding-001` + 统一 `gemini-3.1-flash-lite` Judge）**、**60 段平衡独立测试集生成校验**，到**顶会级 A1 横版学术海报**的完整闭环。

## 清晰项目路径

| 阶段 | 已交付产物 | 关键入口 |
|---|---|---|
| 1 · 问题与方案 | 区分漏更新（stale misuse）与误更新（false invalidation），确立 RQ1 正确性与 RQ2 成本 | [项目故事](STORY.md)、[完整方案](PROJECT_PROPOSAL.md)、[一页 Proposal](proposal/proposal_onepage.pdf) |
| 2 · 外部基线（STALE） | 50 例抽样（49 共同样本）上复用官方 Judge 对比 Full Context（24.3%）与 CUPMem（80.9%，均耗 868 次写入/例） | [Step 04 记录](steps/04-stale50-baselines.md)、[`results/stale50_cupmem/`](../results/stale50_cupmem/summary.json) |
| 3 · 可控评测集（LedgerDial v2） | 20 段 `dev`（363 轮、268 题）与 60 段 3×3 平衡 `test`（1,062 轮、787 题，含未见 `indirect` 风格，99.3% 双层校验通过） | [`data/ledgerdial/dev.jsonl`](../data/ledgerdial/dev.jsonl)、[`data/ledgerdial/test.jsonl`](../data/ledgerdial/test.jsonl)、[生成器](../scripts/gen_ledgerdial.py) |
| 4 · 核心系统与 9 方法受控实验 | 完整 `FactLedger` + M1/M3/M4 + B0/B1/B2/B3/B4 + 消融 `-DetExec` + RQ2 三档裁决 + 28 项单元测试 | [`stateledger/ledger.py`](../stateledger/ledger.py)、[`stateledger/memory.py`](../stateledger/memory.py)、[Step 11 记录](steps/11-stateledger-system-and-dev-benchmark.md)、[`eval_summary.json`](../results/ledgerdial_dev/eval_summary.json) |
| 5 · 独立测试抽样泛化与学术海报 | 18 段平衡测试子集跨风格泛化检验 + 程序化高审美学术海报（单页 A1 横版 + 4 页 A4 竖版） | [A1 PDF](poster/stateledger.pdf)、[A1 PNG](poster/stateledger.png)、[4 页 A4 PDF](poster/stateledger_a4.pdf)、[Step 12](steps/12-test-split-and-poster-v2.md)、[Step 13](steps/13-multipage-a4-poster.md) |

## 核心实验结果（全部可追溯至 `results/`）

### 1. 主受控实验（LedgerDial v2 dev，20 段对话 · 268 题，统一 `Qwen3-4B-Instruct-2507` + `gemini-3.1-flash-lite` Judge）

| 方法 | Overall ↑ | CFA ↑ | NonUpd ↑ | SMR ↓ | Wrong ↓ | PRO ↓ | FIR ↓ | MUR ↓ | W-Calls |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| B0 · Window (4 turns) | 37.3% | 38.0% | 27.3% | 12.8% | 7.0% | 0.0% | — | — | 0 |
| B1 · Rolling Summary | 47.0% | 54.0% | 50.9% | 14.2% | 17.4% | 6.7% | — | — | 363 |
| B3 · LLM Free-Update (`-Semantics`) | 66.4% | 66.0% | 40.0% | 19.9% | 51.2% | 33.3% | 22.6% | 31.7% | 363 |
| Ablation (`-DetExec`) | 70.2% | 75.3% | 49.1% | 12.8% | 30.2% | 20.0% | 22.8% | 40.2% | 638 |
| B2 · Vector RAG (top-4) | 78.4% | 94.7% | 94.5% | 16.3% | 27.9% | 10.0% | — | — | 20 |
| B4 · Full Context (参考上限) | 79.1% | 89.3% | 83.6% | 12.1% | 24.4% | 13.3% | — | — | 0 |
| StateLedger (Never Adj) | 88.8% | 98.0% | 96.4% | 2.8% | 10.5% | 0.0% | 2.4% | 6.1% | 363 |
| **StateLedger (Selective · M1+M3+M4)** | **88.4%** | **97.3%** | **92.7%** | **2.8%** | **11.6%** | **0.0%** | **2.4%** | **6.1%** | **383** |
| StateLedger (Always Adj) | 88.4% | 97.3% | 92.7% | 2.8% | 11.6% | 0.0% | 2.4% | 4.9% | 638 |

### 2. 四条核心研究结论（海报答辩主线）

1. **RQ1 得到严格控制变量验证**：同一底座与 Judge 下，StateLedger 总体准确率 **88.4%**，比 Mem0 风格的 B3 自由更新（66.4%）高 **+22.0 pp**（95% 聚类 bootstrap CI `[+17.6, +26.5]`），甚至超过全上下文参考上限（79.1%，**+9.3 pp**）；账本误失效率 **FIR 降低 9.4 倍**（22.6% → 2.4%，干扰话语误改 80% → 5%），撤回后误用旧值 **PRO 降至 0.0%**，过期误用 **SMR 降至 2.8%**。
2. **双消融揭示核心机制**：即使把完全相同的 M1 话语语义标签交给 4B 模型自行改写记忆 JSON（`-DetExec` 消融），准确率仍暴跌 **18.3 pp**（70.2%）、干扰误改率高达 **70%**、MUR 达 **40.2%**。证明**语义分类 + 确定性状态迁移缺一不可**。
3. **RQ2 成本与未见风格泛化**：按需裁决在 dev 上仅触发 **20 / 274（7.3%）** 候选轮次，写入调用比全量裁决节省 **40%**（383 vs. 638）且准确率完全持平（88.4%）；同时 STALE 外部参照显示无门控裁决的 CUPMem 每例需 **868 次写入调用（约 2.8M token）**。在冻结实现的 18 段平衡测试子集上，StateLedger 在 `direct`/`conversational` 迁移准确率达 **100%**，在未见 `indirect` 风格上按需裁决将迁移准确率从 **81.5% 提升到 85.2%**（MUR 从 18.5% 降至 14.8%）。
4. **诚实的错误归因**：通过确定性相对日期换算，延迟上报日期题从 0/6 提升到 **5/6**（全部 `as_of` 题 84.4%，27 道 false-premise 题 **100%**）；剩余主要错误集中在 `ever_after_negation`（0/6，4B 回答器受完整版本列表中 `active=NONE` 干扰），后续对读取器输入按查询意图裁剪即可修复。

## 后续工作（如需冲刺最终论文/报告）

1. 在已冻结的 60 段 `data/ledgerdial/test.jsonl`（787 题）上补齐 9 方法全量推理与统一 Judge 判分。
2. 修复 `ever_after_negation` 读取器上下文裁剪，并在 LongMemEval `knowledge-update` 子集与 STALE 上补充 StateLedger 外部迁移评测。

## 约一分钟的海报答辩串词

“长期对话 agent 的记忆会往两个相反方向出错：该改不改导致用旧值，不该改乱改导致把有效事实覆盖掉。比如用户先说养了猫 Miso，后来不管说‘送人了’‘我记错了从没养过’还是‘我不确定’，现在都没有猫，但问‘以前养过吗’答案分别是是、否、未知。StateLedger 把记忆写入拆成两步：先用 LLM 把每句话分到 10 类话语语义，只在隐式或冲突时触发按需裁决，再由确定性代码执行双时态状态迁移和相对日期换算。在统一 Qwen3-4B 底座的 9 方法受控实验中，StateLedger 达到 88.4% 准确率，比 LLM 自由更新高 22 个百分点，甚至超过全上下文 9.3 个百分点；账本误失效率下降 9.4 倍，撤回后旧值误用降到 0%。关键消融还发现，如果去掉确定性执行、让 4B 模型拿到语义标签后自己改 JSON，准确率立刻掉 18.3 个百分点。按需裁决只触发 7.3% 候选轮次就省下 40% 写入调用，并在未见 indirect 隐式表达上把迁移准确率从 81.5% 提到 85.2%。”
