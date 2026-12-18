# Step 54：直接从随附观测量重建学术报告图表

- 日期：2026-12-19
- 对应计划：PROJECT_PROPOSAL.md §6.3、§6.4、§11，结果复查与复现脚本

## 目标

使报告表格和主要差异图不依赖推理机上被忽略的结果目录。保留一套能在空白 Python 环境复算的读者入口。

## 做了什么

- `scripts/report_inputs.py` 读取逐对话计数、逐题归档、分题型表和配对清单，重新聚合总体、三种风格和排除规则下的计数。保留各对话的题数权重，按对话配对重采样 10,000 次，种子为 0。由实际回答判决计算裁决策略改对和改错的题数。
- `scripts/build_report_data.py` 从可分发文件排出中英共用的表格和图。生成器允许向临时目录输出评测子集，正式目录需要完整输入。
- `scripts/export_evidence.py` 补齐分支实验的两类单题、外部 token 和缓存时间材料。`scripts/verify_report.py` 重新计算各方法自身的置信区间，检查成对增失、分子和分母、提取重试、向量批次数及热缓存中位数。
- `tests/test_report_evidence.py` 增加错误区间、不同分母、错误配对、重复计费及缓存数据异常的检查。

## 流程

在推理机上从已有运行导出临时目录。为交叉检查，改写读取程序之前另从详细分析 JSON 直接输出了一份 `results/report-build/pre-refactor/`。完整发布版将使用随附证据直接运行，无需先执行导出。

```bash
set -e
p=results/report-build/trial-evidence
.venv/bin/python scripts/export_evidence.py --dest "$p" --splits test replication test_gate replication_gate test_names replication_names test_misuse replication_misuse stale_historical lme_replay
python3.11 -S -m scripts.replay_trace --evidence "$p"
python3.11 -S scripts/build_report_data.py --partial --evidence "$p" --dest results/report-build/tables
.venv/bin/python -m pytest -q tests
```

## 结果

- `results/report-build/tables/` 下 20 个排版元素与本步生成的原始结果版逐字节一致。对比时原评测已有两个四操作控制条件，复验这两个条件仍在生成，因此还没有这张专表。
- `results/report-build/trial-evidence/` 中的 LongMemEval 三条件重放、STALE 历史对照、两组专名与风险复核的 25 个分组估计均通过新校验。主试验逐题重放通过。全套 122 项测试通过。

## 踩坑记录

原配对差值表不能单独恢复“改对 / 改错”。例如双方均改对和改错一题时，净差为零。最终使用逐题归档确定这两列。自动检查已覆盖对净差没有影响的计数错误。

## 遗留问题与下一步

等外部扩展与缓存实测完成，再输出完整图表并从干净检出副本复建两种语言的报告。
