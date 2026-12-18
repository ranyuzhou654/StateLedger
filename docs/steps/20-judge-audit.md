# Step 20：在隐藏方法与原判决后复核自动评分

- 日期：2026-12-18
- 对应计划：PROJECT_PROPOSAL.md §6.3–6.6，评分误差与裁决比较

## 目标

估计另一位 AI 评阅者在相同问题上的判分一致性，核查三种裁决策略间的小差距是否来自对不同回答的误判。保留全部原判决。

## 做了什么

- `scripts/check_judge.py` 用稳定哈希排序，从每个方法的所有预测中抽取 20 条，再用第二次排序隐藏方法。抽样不使用判决。另枚举三种裁决策略产生不同文本的所有题，每个回答文本在该题内只复核一次。
- 当前 Codex 助手按 `prompts/ledgerdial_judge.txt` 的规则阅读混排序号、问题、金标、无效值和回答，记录正确、使用过期值、使用干扰值三个二元结论。逐条判断时没有显示方法名或原判决。已知总体成绩，行文风格和先前看过的个别错误也可能提示来源。这是 AI 交叉检查，不能充当独立人工标注。
- 保留原测试的 [180 条抽样标签](../report/evidence/test-audit.csv)和[裁决文本变化标签](../report/evidence/test-changes-audit.csv)。程序在复核完成后验证抽样未改变，计算混淆矩阵、一致率和 Cohen 的 κ。无对应参考列表时不计入该类错误标记的一致率。
- 根据 Step 19 固定方案回放原测试的两个读出策略。

## 流程

```bash
.venv/bin/python scripts/replay_guarded_read.py test
.venv/bin/python scripts/check_judge.py test
.venv/bin/python scripts/check_judge.py test --changes
# 标签保存后，重新核验全部序号并对照原判决
.venv/bin/python scripts/check_judge.py test --score
.venv/bin/python scripts/check_judge.py test --changes --score
.venv/bin/python -m pytest -q tests
```

原输出位于 `results/ledgerdial_test/`。复核输入为 `results/final_analysis/blind_test*.jsonl`，输出为 `results/final_analysis/judge_test*.json`，回读结果位于 `results/ledgerdial_test_guard/`。

## 结果

- 180 条抽样涉及 162 个不同问题。正确性一致 166/180，κ = 0.809。其中 9 条仅原判正确，5 条仅复核判正确。过期值标记一致 83/86，κ = 0.805。干扰值标记一致 56/62，κ = 0.578。原评分可能接受对已知事实的弃答，也可能将历史题中对新旧两值的正确区分算成误用。
- 787 题中 11 题的三种策略产生不同文本。22 个不同回答的正确性判决全部一致，这 11 题中 Never、Selective、Always 分别答对 9、7、2 题。该针对性复核与随机样本独立汇报。
- 原测试中两种回读方案均有 31 题走原文，净增 18 题，未出现由对转错。Selective 从 708 到 726 题，Never 从 710 到 728 题，差值均为 +2.29 个百分点，配对区间 [1.12, 3.78]。前者读取输入从 338,053 到 372,724 token。未增加调用次数。该设想来自原测试的错误分析。
- 46 项测试通过。

## 踩坑记录

题目内对过期值的否定、提及和实际采用需要区分。四舍五入和多数类均会影响一致率的观感，故同时保留原始标签、分歧方向和 κ。只评价回答是否给出了要求的事实，并未审核回答中无关建议的真实性。

## 遗留问题与下一步

在新样本做同一复核。少数方法可能重复回答同一个问题，不能假设 180 个判决相互独立。若用于正式发表，仍需另行组织独立人类标注。
