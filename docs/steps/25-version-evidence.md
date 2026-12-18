# Step 25：追查开放账本错题的证据位置

- 日期：2026-12-18
- 对应计划：PROJECT_PROPOSAL.md §5.2、§6.5，迁移和失败分析

## 目标

区分原 LongMemEval 开放适配器答错时，参考值线索是否可见、是否被筛掉，以及即使读取所有版本也没有找到完整线索的情况。用反事实读取对照检查观察到的模式。

## 做了什么

- Codex 在已知原判分的情况下，对全部 41 道错题逐条检查问题、参考答案、模型回答、按主题排列的版本、实际送入回答器的索引。这是探索性的 AI 注释，未经独立人工验证。仅把题号、类别和指针保存至 `docs/report/evidence/lme-failures.csv`。
- `direct` 表示相关属性下出现目标值或等价表达，允许缺失附加限定词或并存冲突值。`derived` 需要组合两条记录、比较或简单计算。`partial` 只有部分答案或值出现在相关但不同的属性。`absent` 没找到目标值。指针是按 JSON 键顺序展开各主题版本得到的从零开始的下标。对多条线索以全部可见为准。
- `scripts/audit_open_failures.py` 核对题号和下标，并机械定位线索。调整 Step 23 对原数据标注来源的描述。
- 给 `scripts/run_transfer.py` 和 `scripts/analyze_transfer.py` 增加 LongMemEval 的两种探索性读取方式。保留前十条的原顺序，再附加所有剩余活动事实，最后另设一组追加带状态和日期的非活动记录。两者都无原文、无新抽取，保持相同的初始排序成本。新增回归测试覆盖索引换算和提示前缀。

## 流程

```bash
HF_HUB_OFFLINE=1 .venv/bin/python scripts/run_transfer.py lme --phase replay
.venv/bin/python scripts/audit_open_failures.py
.venv/bin/python -m pytest -q tests
```

使用 `results/longmemeval_ku/judged_stateledger_open.jsonl` 和 `judged_rag.jsonl`，读取 `results/transfer_lme_replay/{ledgers,retrieval}.json`。新增读取实验随该脚本的 pilot 和 main 阶段执行，全部 78 题上比较 all_active 与原开放适配器，以及 all_versions 与 all_active。分析采用 Step 23 的 70 组配对重采样。

## 结果

`results/final_analysis/lme_failures.{csv,json}` 显示，18 题存在可见线索，其中 15 题有直接线索；7 题需要读到非活动版本；3 题只有部分线索；另 13 题未找到相应目标值。没有一题只能靠取回前十条之外的活动事实来补齐已标出的线索。对应四组中，直接检索原话分别答对 15、5、1、11 题。测试通过 60 项。

## 踩坑记录

检索索引只对活动事实编号，不能直接作为全部版本的下标。例如历史个人纪录已经被更新，读取当前值会错过用户问的上一项纪录。另有问法需要比较过去与现在，单看新值不能作答。

## 遗留问题与下一步

线索出现不保证足以作答，未找到也不等于原话没有证据。需要检查增加可见版本后实际改变哪些答案，并统计原先答对、增加上下文后答错的题目。
