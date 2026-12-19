# Step 82：让同题同文原判优先于跨题缓存

- 日期：2026-12-19
- 对应计划：PROJECT_PROPOSAL.md §6.4，落实第 70 步的判分约束

## 目标

原判分器按同一对话和题号合并完全相同的回答。为了在不同实验之间复用判决，跨题缓存只比较判分器可见的字段。第 32、41 步已发现部分重复输入在不同批次得到不同判决。第 70 步要求 B3-P 对同题同文沿用原九种方法的判决，不能悄悄换成别的一段对话的判决。

## 做了什么

- `scripts/eval_ledgerdial.py --match-primary` 对照 `primary-trace.jsonl.xz`。锁定判分器、提示内容、对话、题号、题干、属性、题型、原始评分提示类别、参考与风险列表和回答。所有同题同文的三个标记必须一致，否则报错。新文本仍走原判分流程。仅在本次判分的内存表内应用，不回写任何已存在的缓存。
- 在评测摘要保存原始轨迹的 SHA-256、匹配数、同题原判与跨题缓存冲突的题号、文本、两方标签。`scripts/audit_policy.py` 在证据包内重新检查每个替代标签是否也能追溯到其他题中相同的可见输入，计算改用该标签对计数的影响。原有一致性检查保留。
- 本次只给第 70 步的补充条件加此开关。两组补读与四组记录视图中的同题同文现有判决均未发现这种差异。

## 流程

在 B3-P 新判分之前执行。预检不提交请求。

```bash
.venv/bin/python -m pytest -q tests/test_primary_reuse.py tests/test_policy_control.py tests/test_quota.py
.venv/bin/python -m pytest -q
.venv/bin/python scripts/eval_ledgerdial.py --data data/ledgerdial/replication.jsonl --run results/ledgerdial_replication_policy --judge gemini-3.1-flash-lite --batch-size 24 --workers 1 --check-cache --match-primary
```

后续正式判分将 `--check-cache` 替换为 `--min-interval 4.2`，保留 `--match-primary`。复核时保留原始输出，重新执行 `python3.11 -S -m scripts.audit_policy --check-runs`。

## 结果

`results/ledgerdial_replication_policy/cache_plan.log` 预检包含 784 条回答，441 条已有有效判决，365 条在本题九个方法中有相同回答，余下需 343 次逐题判定，可合为 15 批。发生跨题冲突的两条均能追溯。

- `replication-22-p7` 与 `replication-16-p9`、`replication-50-p13` 都出现把攀岩答作当前爱好、参考为国际象棋的情况。同题原判没有标记干扰值误用，跨题缓存标记了误用。
- `replication-51-p10` 与 `replication-09-p7` 的同文都说以前跳萨尔萨舞，后来改为攀岩。前者原判正确，后者判错且标记干扰值误用。

使用两条跨题判决将使 B3-P 总体答对数少 1，干扰值误用多 2，过期误用不变。三项差值都能在剩余新判决到来前确定。主评测、写入结果保持不变。10 项针对性测试、197 项全量离线测试均通过。

## 踩坑记录

直接用跨题缓存会让“同题相同回答却得到不同判决”的校验失败。保留该校验，修复判分前的判决来源选择，并保留另一种口径供敏感性分析。

## 遗留问题与下一步

这种冲突处理只提高给定题号内的可比性。它不决定两种判决哪一种在语义上更正确，不能消除模型判分偏差。
