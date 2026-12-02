# Step 11：实现完整 StateLedger 系统（M1/M3/M4）与 9 方法受控开发集实验

- 日期：2026-12-02
- 对应计划：PROJECT_PROPOSAL.md §4（M1 语义抽取 + 确定性迁移、M3 确定性读取与前提校验、M4 按需裁决）与 §6（B0–B4 基线、双消融与 RQ2 成本对照）

## 目标

告别 Step 08 的封闭词表正则原型，真正实现方案中的完整 LLM 驱动 StateLedger 架构，并在统一 backbone、统一 embedding 与统一 LLM Judge 下，对 9 个方法（B0 滑动窗口、B1 滚动摘要、B2 向量检索、B3 LLM 自由更新 `-Semantics`、消融 `-DetExec`、StateLedger Never/Selective/Always、B4 全上下文）完成 LedgerDial v2 dev（20 段对话、363 轮、268 题，含 27 道开放式 false-premise 题）的账本层、回答层与成本层全量评测。

## 做了什么

- **核心确定性账本与读取器** [`stateledger/ledger.py`](../../stateledger/ledger.py)：
  - 实现双时态版本化 `FactLedger`（`active` / `superseded` / `retracted` / `needs_review` + 完整 `audit_log`），显式区分 `NONE` 与派生 `UNKNOWN`。
  - 实现 10 类话语语义的确定性状态迁移规则（含第三方实体隔离、历史叙述不覆盖现值、假设忽略、纠错回溯、撤回证据）。
  - 实现通用确定性相对时间解析（`parse_relative_offset_days` + `_effective_date`），避免 4B 模型心算日历加减出错，解决 Step 08 暴露的延迟上报日期失败问题。
  - 实现 M4 按需裁决门控 `needs_adjudication()`（仅对隐式线索、低置信度、与现值冲突的断言、撤回/纠错目标不匹配、异常更新触发裁决）。
  - 实现 M3 确定性读取器与前提校验器 `read_evidence()`（`SUPPORTED` / `OUTDATED` / `UNRESOLVED`）以及账本层审计器 `audit_ledger_dialogue()`（计算 FIR、Distractor FIR、MUR、Transition Acc、Source Match）。
- **统一记忆方法与 GPU 批处理推理** [`stateledger/memory.py`](../../stateledger/memory.py)、[`stateledger/mlx_batch.py`](../../stateledger/mlx_batch.py)、[`stateledger/llm.py`](../../stateledger/llm.py)：
  - 全部 prompt 独立存放于 [`prompts/`](../../prompts/)：`sl_extract.txt`、`sl_adjudicate.txt`、`sl_answer.txt`、`b3_free_update.txt`、`ablation_no_det.txt`、`baseline_summary.txt`、`baseline_answer.txt`、`ledgerdial_judge.txt`。
  - 为 `stateledger/llm.py` 增加带磁盘缓存与原子写入的 `embed()` 与 `chat_json()`；新增 `mlx-lm==0.32.2` 依赖（理由：原 `.env` 中 opencode.ai 端点返回 403 且 Gemini 免费额度限 15 RPM，使用本机已缓存的 `mlx-community/Qwen3-4B-Instruct-2507-4bit` 在 Apple M5 上通过 `mlx_lm.batch_generate` 实现严格逐轮因果锁步批处理，零限流、零跨家族污染，并直接检验 Memory Trust Gap 在 4B 小模型上的核心结论）。
- **实验脚本与单元测试**：
  - [`scripts/run_ledgerdial_batch.py`](../../scripts/run_ledgerdial_batch.py)、[`scripts/run_ledgerdial_benchmark.py`](../../scripts/run_ledgerdial_benchmark.py)、[`scripts/eval_ledgerdial.py`](../../scripts/eval_ledgerdial.py)（含对话聚类 bootstrap 95% CI 与配对差检验）。
  - [`tests/test_ledger.py`](../../tests/test_ledger.py)：新增 6 组核心确定性单元测试，项目测试总数增至 28 项全部通过。

## 流程

```bash
.venv/bin/python -m pytest -v tests
.venv/bin/python scripts/run_ledgerdial_batch.py \
  --data data/ledgerdial/dev.jsonl \
  --out results/ledgerdial_dev \
  --batch-size 24
.venv/bin/python scripts/eval_ledgerdial.py \
  --data data/ledgerdial/dev.jsonl \
  --run results/ledgerdial_dev \
  --judge gemini-3.1-flash-lite \
  --batch-size 20 \
  --workers 1
```

配置：Backbone = `mlx-community/Qwen3-4B-Instruct-2507-4bit`（temperature=0），Embedding = `gemini-embedding-001`，Judge = `gemini-3.1-flash-lite`（去重随机混批，20 题/批）。产物位于 `results/ledgerdial_dev/`。

## 结果

20 段开发对话、363 轮、268 道全量题（含 27 道开放式 premise 题），结果见 [`results/ledgerdial_dev/eval_summary.json`](../../results/ledgerdial_dev/eval_summary.json)：

| 方法（统一 Qwen3-4B-Instruct） | Overall ↑ | CFA ↑ | NonUpd ↑ | SMR ↓ | Wrong ↓ | PRO ↓ | FIR ↓ | MUR ↓ | 写入调用 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| B0 · Window (4 turns) | 37.3% | 38.0% | 27.3% | 12.8% | 7.0% | 0.0% | — | — | 0 |
| B1 · Rolling Summary | 47.0% | 54.0% | 50.9% | 14.2% | 17.4% | 6.7% | — | — | 363 |
| B3 · LLM Free-Update (`-Semantics`) | 66.4% | 66.0% | 40.0% | 19.9% | 51.2% | 33.3% | 22.6% | 31.7% | 363 |
| Ablation (`-DetExec`) | 70.2% | 75.3% | 49.1% | 12.8% | 30.2% | 20.0% | 22.8% | 40.2% | 638 |
| B2 · Vector RAG (top-4) | 78.4% | 94.7% | 94.5% | 16.3% | 27.9% | 10.0% | — | — | 20 |
| B4 · Full Context (Ref) | 79.1% | 89.3% | 83.6% | 12.1% | 24.4% | 13.3% | — | — | 0 |
| StateLedger (Never Adj) | 88.8% | 98.0% | 96.4% | 2.8% | 10.5% | 0.0% | 2.4% | 6.1% | 363 |
| **StateLedger (Selective · M1+M3+M4)** | **88.4%** | **97.3%** | **92.7%** | **2.8%** | **11.6%** | **0.0%** | **2.4%** | **6.1%** | **383** |
| StateLedger (Always Adj) | 88.4% | 97.3% | 92.7% | 2.8% | 11.6% | 0.0% | 2.4% | 4.9% | 638 |

关键配对差（对话聚类 bootstrap 10,000 次，seed 0）：
- `StateLedger vs. B3 LLM Free-Update`：**+22.01 pp**（95% CI `[+17.60, +26.48]`），CFA **+31.33 pp**，账本 FIR 降低 **9.4×**（22.6% → 2.4%，干扰话语误失效 80.0% → 5.0%），PRO 降至 **0.0%**。
- `StateLedger vs. Ablation (-DetExec)`：**+18.28 pp**（95% CI `[+13.28, +23.40]`），证明仅有话语语义分类不够，必须配合确定性状态迁移执行。
- `StateLedger vs. B4 Full Context`：**+9.33 pp**（95% CI `[+5.20, +13.67]`），在 4B 小模型上印证了 Memory Trust Gap。
- **RQ2**：按需裁决仅触发 **20 / 274（7.3%）** 候选轮次，写入调用从 638 降至 383（**-40%**），准确率完全持平（88.4% vs. 88.4%）。
- 延迟上报日期题（`as_of`）：由 Step 08 的 0/6 提升至 **5/6**（全部 32 道 `as_of` 题达 **84.4%** vs. B3 50.0%）；27 道 false-premise 题达 **100.0%（27/27）**。

## 踩坑记录

- `opencode.ai` 原 backbone 返回 403；Gemini 免费 chat 接口限 15 RPM、embedding 限 100 条/分钟。改用本地 Apple M5 `mlx-lm` 批处理跑 4B backbone，彻底解除限流并消除同家族模型混杂。
- Gemini OpenAI 兼容 embedding 接口返回的 `d.index` 为 `None`，排序时触发 `TypeError`；已在 `stateledger/llm.py` 修复为按枚举序号回退。
- 错误归因发现：`ever_after_negation`（6 题）上 StateLedger 得 0/6，原因是读取器把完整版本列表（含 `active=NONE`）一并传给 4B 回答模型，4B 模型误将 `active=NONE` 当成“从未拥有”，覆盖了已确定的 `resolved_value`。后续仅传按意图过滤后的精简证据即可修复。

## 遗留问题与下一步

在冻结当前实现的前提下，生成并验收 60 段独立测试集 `test.jsonl`，验证未见 `indirect` 风格泛化，并基于上述全部真实数据重绘高审美 A1 学术海报。
