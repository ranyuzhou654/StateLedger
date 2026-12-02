# Step 14：基于 MemTrapBench 原则修复 M3 读取器证据裁剪并冻结开发集

- 日期：2026-12-02
- 对应计划：PROJECT_PROPOSAL.md §2.5（MemTrapBench 最小读取上下文原则）、§4.5（M3 读取器）与 §6.4（打开独立 test 前冻结实现）

## 目标

修复 Step 11 暴露的生成阶段上下文干扰问题（74% 的 StateLedger 剩余错误来自把含 `active=NONE` / 现值在内的完整版本列表传给 4B 回答模型），补充本地 `BAAI/bge-m3` 向量嵌入与逐题判分缓存，在 dev 上复测并**永久冻结**系统代码与 prompt，再进入 60 段独立 `test.jsonl` 正式评测。

## 做了什么

- **M3 最小意图裁剪证据** [`stateledger/ledger.py`](../../stateledger/ledger.py) 与 [`prompts/sl_answer.txt`](../../prompts/sl_answer.txt)：
  - `FactLedger.read_evidence()` 不再将槽位的完整 `versions` 列表全部交给回答模型，而是只传递与当前查询意图（`current` / `past` / `ever` / `as_of` / `premise`）严格对应的单个确定性支撑记录 `supporting_record` 与 `resolved_value`。
  - 在 [`tests/test_ledger.py`](../../tests/test_ledger.py) 增加回归测试，验证 `ever_after_negation` 查询不再暴露干扰性的 `active=NONE` 记录（全部 28 项测试通过）。
- **基础设施加固**：
  - [`stateledger/llm.py`](../../stateledger/llm.py)：为 OpenAI 客户端显式配置 `timeout=60.0` 防止静默断连挂死；增加基于已缓存本地模型 `BAAI/bge-m3`（Apple MPS，无需新增依赖）的本地 `embed()` 路径，规避 Gemini 免费嵌入 1,000 条/日上限。
  - [`scripts/eval_ledgerdial.py`](../../scripts/eval_ledgerdial.py)：增加 `.cache/judge/` 逐题（`(judge_model, probe, answer)`）持久化判分缓存，避免跨批次重判浪费 API 额度。

## 流程

```bash
.venv/bin/python -m pytest -q tests
.venv/bin/python scripts/run_ledgerdial_batch.py \
  --data data/ledgerdial/dev.jsonl --out results/ledgerdial_dev --batch-size 24
.venv/bin/python scripts/eval_ledgerdial.py \
  --data data/ledgerdial/dev.jsonl --run results/ledgerdial_dev \
  --judge gemini-3.1-flash-lite --batch-size 24 --workers 1
```

## 结果

仅改变 M3 读取器证据裁剪（写入侧 0 改动、100% 命中缓存），`StateLedger` 在 20 段 dev（268 题）上的表现大幅跃升（见 [`results/ledgerdial_dev/eval_summary.json`](../../results/ledgerdial_dev/eval_summary.json)）：

| 指标（`StateLedger Selective`） | 修复前（完整版本表） | 修复后（最小意图证据） | 变化 |
|---|---:|---:|---:|
| Overall Accuracy ↑ | 88.4% | **96.6%** | **+8.2 pp** |
| CFA ↑ | 97.3% | **98.0%** | +0.7 pp |
| Non-Updating ↑ | 92.7% | **94.5%** | +1.8 pp |
| SMR（过期误用）↓ | 2.8% | **0.7%** | **-2.1 pp（降 4×）** |
| Wrong-Value（误采纳）↓ | 11.6% | **1.2%** | **-10.4 pp（降 9.7×）** |
| PRO（撤回后旧值）↓ | 0.0% | **0.0%** | 保持 0.0% |

与基线的配对增益扩大至：vs. B3 自由更新 **+30.2 pp**（96.6% vs. 66.4%），vs. 消融 `-DetExec` **+26.4 pp**（96.6% vs. 70.2%），vs. B4 全上下文 **+17.5 pp**（96.6% vs. 79.1%）。

## 踩坑记录

- Gemini 免费嵌入额度每日上限 1,000 条，60 段 test（约 1,850 条文本）会触发日限额；切换至本机已缓存的 `BAAI/bge-m3`（1024 维，Apple MPS 实测 0.9s）彻底解除限制。
- 未设 `timeout` 的 HTTP 请求在网络抖动时可能无限挂起；加上 `timeout=60.0` 后稳定收尾。

## 遗留问题与下一步

**至此冻结全部模型代码与 prompt**，立即在 60 段独立测试集 `data/ledgerdial/test.jsonl`（787 题，含 20 段未见 `indirect` 风格）上运行全 9 方法受控评测与统一 Judge 判分。
