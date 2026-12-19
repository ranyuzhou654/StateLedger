# Step 88：追踪补充说明缩小了哪类问题的差距

- 日期：2026-12-19
- 对应计划：PROJECT_PROPOSAL.md §6.2，第 60、86 步的事后分解

## 目标

B3 改为 B3-P 后多答对 93 题，与 Selective 仍差 91 题。判断哪类问题贡献了这两段差距，避免把总体正确率当成普通当前题的收益。

## 做了什么

复用第 60 步的 13 种题型和五组划分。按同一对话逐题连接 B3、B3-P 和 Selective 的原始判决。`scripts/audit_policy.py` 现在同时验证各方法的分组总数、三方题型一致性和答对计数加和。报告附录 L 新增表 L3，并保留另外两张表。

## 流程

使用第 86 步相同的输入、写入轨迹和判决。10,000 次重采样按同一组 60 个对话 ID 抽取，种子 0。无新增模型请求。

```bash
python3.11 -S -m scripts.audit_policy --export
cp results/final_analysis/policy.json docs/report/evidence/
python3.11 -S -m scripts.audit_policy --check-runs
.venv/bin/python -m pytest -q tests/test_policy_control.py tests/test_primary_reuse.py tests/test_question_mix.py
```

## 结果

见 `results/final_analysis/policy.json` 中 `result.qa.effects` 与 `result.qa.totals`。10 项测试通过。

| 组别 | 题数 | B3 | B3-P | Selective | B3-P 减 B3 | Selective 减 B3-P |
|---|---:|---:|---:|---:|---:|---:|
| 普通当前 | 250 | 240 | 241 | 236 | +1 | −5 |
| 历史与指定日期 | 220 | 122 | 135 | 190 | +13 | +55 |
| 干扰 | 120 | 24 | 79 | 93 | +55 | +14 |
| 终止、纠错与撤回 | 116 | 62 | 86 | 108 | +24 | +22 |
| 过期前提 | 78 | 73 | 73 | 78 | 0 | +5 |
| 合计 | 784 | 521 | 614 | 705 | +93 | +91 |

补充说明对干扰题净增 55 题，差 45.83 点 [34.17, 56.67]。Selective 进一步获得的 91 题净增中，有 55 题来自历史和日期，组内差 25.00 点 [16.44, 33.48]。普通当前题差 −2.00 点 [−4.49, 0.41]。

## 踩坑记录

“当前事实正确率”的 446 题含部分干扰、修订题，与这里 250 道常规当前题口径不同。五组按原题型互斥计数，覆盖 784 题。两列差值都为净差，不能当成逐题由错改对的毛数。

## 遗留问题与下一步

按题型分解是在总体差距可见后进行。各组区间为逐项估计。本结果没有测量真实应用的查询频率。
