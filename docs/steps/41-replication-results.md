# Step 41：复验九种方法并交叉核对自动评分

- 日期：2026-12-18
- 对应计划：PROJECT_PROPOSAL.md §6.2–6.6，RQ1、RQ2 和评分稳定性

## 目标

执行 Step 16 锁定的同分布复验。分开检验整套方法和按需复核策略，把所有题和未通过自动校验的对话都保留在主分析里。

## 做了什么

- 用 Step 17 的 60 段新对话、1,056 个用户轮和 784 题，完成九种方法的本地推理和 7,056 条回答的统一判分。写入、读取和其中的复核开销分别保存。
- 沿用 Step 20 的复核方式。Codex 按提示的判分规则，在看不到方法名和原判决的条件下，对每种方法抽取的 20 条回答及三种策略有分歧的所有回答进行复核。复核者知道部分汇总信息。保存 [180 条抽样标签](../report/evidence/replication-audit.csv) 和 [24 条针对性复核标签](../report/evidence/replication-changes-audit.csv)。两批不合并，不修改主结果。
- 重放账本、抽取、错误阶段和只在属性可识别但无任何版本可查时回读原文的方案。

## 流程

使用 Python 3.11、MLX 上的 Qwen3-4B-Instruct-2507-4bit、BGE-M3 和 Gemini 3.1 Flash Lite。使用已有的本地模型和同条件缓存。限定 MLX 分配器缓存并将推理批量降至 12，判分批量保持 24。脚本入口如下。

```bash
.venv/bin/python -u scripts/run_ledgerdial_batch.py --data data/ledgerdial/replication.jsonl --out results/ledgerdial_replication --embed BAAI/bge-m3 --batch-size 12
.venv/bin/python -u scripts/eval_ledgerdial.py --data data/ledgerdial/replication.jsonl --run results/ledgerdial_replication --judge gemini-3.1-flash-lite --batch-size 24 --workers 1
.venv/bin/python scripts/analyze_ledgerdial.py replication
.venv/bin/python scripts/audit_extraction.py replication
.venv/bin/python scripts/replay_guarded_read.py replication
.venv/bin/python scripts/error_attribution_ledgerdial.py --data data/ledgerdial/replication.jsonl --run results/ledgerdial_replication --method stateledger
.venv/bin/python scripts/check_judge.py replication
.venv/bin/python scripts/check_judge.py replication --changes
.venv/bin/python scripts/check_judge.py replication --score
.venv/bin/python scripts/check_judge.py replication --changes --score
```

## 结果

主运行见 `results/ledgerdial_replication/`，配对统计见 `results/final_analysis/replication.json`，复核见 `results/final_analysis/judge_replication*.json`。按对话整簇配对自助法，重复 10,000 次，seed 0。差值为 Selective 减参照，区间均为百分位 95% 区间，单位为百分点。

| 指标 | Selective | B3 自由改写 | 差值 [区间] |
|---|---:|---:|---:|
| 有效事实检查错误 | 259/2,042 | 511/2,042 | −12.34 [−17.13, −7.34] |
| 旧值误用 | 8/394 | 74/394 | −16.75 [−19.58, −14.00] |
| 回答正确 | 705/784 | 521/784 | +23.47 [19.54, 27.32] |

排除自动告警后，三个差值分别为 −12.43、−16.80、+23.92。间接表达子组的检查错误差为 −1.03 [−10.09, 7.77]。检查错误包含未记入的事实，不能直接解读为事实被删除。

- Never、Selective、Always 分别答对 703、705、705 题，逻辑写调用 1,056、1,163、1,837 次。Selective 相对 Never 改对 4 题、改错 2 题，差 +0.26 [−0.26, 0.90]。相对 Always 各 1 题，差 0.00 [−0.38, 0.39]。未设非劣界。其余五种方法中，全文答对 608 题，检索 600，去确定性执行 536，滚动摘要 410，窗口 323。
- 抽样涉及 163 个不同问题。正确性一致 168/180，κ = 0.814，仅原判正确 8 条，仅复核正确 4 条。旧值误用一致 79/82，干扰值误用一致 58/58。三种策略有不同文本的 12 题上，24 条不同回答中 23 条正确性判决相同。按复核结果计，三者在这 12 题中分别答对 4、5、5 题。
- `results/ledgerdial_replication_guard/summary.json` 显示 Selective 对 37 题回读，改对 18 题且改错 4 题，增至 719 题，但旧值误用从 8 增到 11。Never 回读 36 题，净增 13 题至 716。该探索方案有准确率与旧值风险之间的取舍。

## 踩坑记录

本机并行推理时遇到统一内存压力，恢复后单进程分批运行。相同判分输入在不同批次中会得到不同标签。R 的 4,181 种可见输入中，908 种重复，8 种发生不一致，影响 22 行。保留全部原判，按 Step 32 追加敏感性分析。

## 遗留问题与下一步

复核只反映另一位 AI 的判断。继续完成专名回答核查、统一读取器及同候选操作对照，区分保留信息、读出方式和回答评分的影响。
