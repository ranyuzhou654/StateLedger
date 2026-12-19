# Step 91：评估空候选补读带来的答题收益与误用风险

- 日期：2026-12-19
- 对应计划：PROJECT_PROPOSAL.md §4、§6.2，第 77、80、81 步的扩展

## 目标

验证首次抽取为空时补读能否让模型多答对问题，同时披露额外写入、过期误用和误填。先前只核查写入。本次完成第 77 步的问答对照。

## 做了什么

完成 A 和 R 两组完整判分，用存档候选重放两种模型的 180 段写入。将 1,571 个 Qwen 回答与 Never、Selective 同题配对。附录 N 将成本、版本、误用和问答并列，附录 O 给出第 78、81 步固定的限制与错误权重分析。

## 流程

按第 77–80 步生成空候选补读预测。用与主实验同一判分器、回答提示和输入集合。每组 60 段对话、10,000 次配对重采样，种子 0。

```bash
for s in test replication; do
  .venv/bin/python scripts/eval_ledgerdial.py --data "data/ledgerdial/$s.jsonl" --run "results/ledgerdial_${s}_recovery" --judge gemini-3.1-flash-lite --batch-size 24 --workers 1 --min-interval 4.2
done
python3.11 -S -m scripts.audit_recovery --export
cp results/final_analysis/recovery.json results/final_analysis/recovery.jsonl.xz results/final_analysis/recovery_costs.json docs/report/evidence/
python3.11 -S -m scripts.audit_recovery --check-runs
python3.11 -S -m scripts.recovery_costs
.venv/bin/python -m pytest -q tests/test_store_views.py tests/test_audit_recovery.py tests/test_recovery*.py
```

## 结果

见 `results/ledgerdial_{test,replication}_recovery/eval_summary.json`、`results/final_analysis/recovery.json`。A 和 R 新判 10、19 个回答，其余由相同输入复用。两组同题同文对照均无判决冲突。与第 80 步核对，写入与费用分析完全一致。联合测试 20 项通过。

| 比较 | A | R |
|---|---:|---:|
| Never → Retry 答对数 | 710 → 756 /787 | 703 → 746 /784 |
| 改对、改错 | 46、0 | 44、1 |
| 正确率差及 95% 区间，百分点 | +5.85 [4.02, 7.77] | +5.49 [3.81, 7.31] |
| 旧值误用 | 5 → 8 /399 | 9 → 15 /394 |
| 活动错误 | 265 → 64 /1,998 | 267 → 84 /2,042 |
| 空属性误填 | 3 → 61 /1,162 | 2 → 100 /1,166 |
| Retry 写入调用 | 1,360 | 1,358 |

## 踩坑记录

R 旧值误用净增 6 次，差 +1.52 点 [0.25, 3.20]，但只有 4 段对话有净变化。精确交换对话级标签得到双侧 p=0.125。只报百分位区间会使小样本证据显得过强。题目也没有逐个查询错误填充的空属性。

## 遗留问题与下一步

本次限定版仅保留既定的写入重放。若另测限制版问答，需单列为事后实验，逐段独立执行受限方法、重新查询和核验，保留相同判分与缓存约束。不得拼接其他条件的正确率。
