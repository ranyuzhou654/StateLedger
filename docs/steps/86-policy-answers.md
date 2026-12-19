# Step 86：量化写入提示对最终问答与旧值误用的影响

- 日期：2026-12-19
- 对应计划：PROJECT_PROPOSAL.md §6.2、§6.4，第 70、75、82 步的补充对照

## 目标

对同一批 Qwen 回答核实，在 B3 保持四个动作、存储结构和读取程序不变的条件下，补充写入说明能缩小多少差异。分开报告 Qwen 的问答与两个模型的写入。

## 做了什么

对 784 题沿用主实验的判分器和提示，锁定同题相同回答的原判。归档补充写入、回答与复用核查，重算配对区间。检查导出的写入汇总与第 75 步完全相符。生成附录 L 两张表及相关解释。

## 流程

先按第 75 步生成原始写入与问答记录。原实验和该条件均使用 R。按对话同时抽取三个条件，共 60 段，10,000 次，种子 0。

```bash
run=results/ledgerdial_replication_policy
.venv/bin/python scripts/eval_ledgerdial.py --data data/ledgerdial/replication.jsonl --run "$run" --judge gemini-3.1-flash-lite --batch-size 24 --workers 1 --min-interval 4.2 --match-primary
python3.11 -S -m scripts.audit_policy --export
cp results/final_analysis/policy.json results/final_analysis/policy.jsonl.xz docs/report/evidence/
python3.11 -S -m scripts.audit_policy --check-runs
.venv/bin/python -m pytest -q tests/test_policy_control.py tests/test_primary_reuse.py tests/test_quota.py
```

## 结果

见 `results/ledgerdial_replication_policy/eval_summary.json`、`results/final_analysis/policy.json` 和 `docs/report/evidence/policy.jsonl.xz`。10 项测试通过。

| 指标 | B3 | B3-P | Selective | B3-P 减 B3，百分点 | Selective 减 B3-P，百分点 |
|---|---:|---:|---:|---|---|
| 答对 /784 | 521 | 614 | 705 | +11.86 [8.66, 14.88] | +11.61 [8.46, 14.67] |
| 当前事实答对 /446 | 306 | 379 | 402 | +16.37 [12.28, 20.23] | +5.16 [2.20, 8.30] |
| 旧值误用 /394 | 74 | 45 | 8 | −7.36 [−10.49, −4.22] | −9.39 [−11.99, −6.97] |
| 撤回或纠错后旧值误用 /76 | 31 | 10 | 2 | −27.63 [−40.28, −16.05] | −10.53 [−20.78, −1.39] |
| 干扰值误用 /253 | 114 | 35 | 1 | −31.23 [−36.51, −25.91] | −13.44 [−17.51, −9.45] |

B3-P 将 184 题的差距缩至 91 题。Qwen 写入 1,058 次，含 2 次重试，输入输出合计 618,142 token。读取 784 次，输入输出合计 574,440 token。Phi 只测写入。

## 踩坑记录

第 82 步预检后，其他补充条件又产生一个可用判决。实际缓存 442 项、剩余 342 项，15 批判完。同题原判复用 365 项，两处跨题冲突未变。若取跨题判决，答对 613 题、干扰误用 37 次、旧值误用 45 次。

## 遗留问题与下一步

B3-P 在主结果可见后设计，仍只是一段额外说明。比较既不能代表最优提示，也不隔离所有写入或读取因素。Phi 的写入变化与 Qwen 相反，问答差距仅在 Qwen 上得到验证。
