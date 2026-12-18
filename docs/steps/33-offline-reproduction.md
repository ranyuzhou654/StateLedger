# Step 33：让读者仅用 Python 标准库复算配对结果

- 日期：2026-12-18
- 对应计划：PROJECT_PROPOSAL.md §6.4、§6.6，可复现性与报告附件

## 目标

在没有 Apple GPU、联网权限、模型和外部原始语料的环境中，从精简计数重新计算报告的主要效应量、配对区间和精确检验。

## 做了什么

- `scripts/export_evidence.py` 从 `results/final_analysis/` 导出每段对话的计数、配对比较、题型分解与原始判分文件指纹。外部评测仅导出样例标识、分组、检索标记和判决等统计所需字段。
- `scripts/verify_report.py` 只依赖 Python 3.11 标准库。检查附件 SHA-256、配对成员、逐段分母与结果。独立实现对话簇重采样及绝对差子集和枚举。复算成对续写时要求整组都正确，外部检查使用共用历史分组并核对 STALE 六格宏平均。
- 附件采用 LF，加入换行改变、空抽样、极端稀疏差值、重复分支及微宏平均区别的测试。

## 流程

先对已经完成的报告输入执行局部检查，避免生成不完整的正式附件。

```bash
.venv/bin/pytest -q tests/test_report_evidence.py
.venv/bin/python scripts/export_evidence.py --splits test lme_replay stale_historical --dest results/report-build/trial-evidence
```

全部实验结束后执行 `python3 scripts/export_evidence.py` 导出完整附件。读者只需 `python3 scripts/verify_report.py`。附件相对路径为 `docs/report/evidence/`，也可用 `--evidence` 指向另一个完整副本。

## 结果

四项测试通过。见 `results/report-build/trial-evidence/`。在原九种方法的 540 行计数上重新得到全部 21 项配对差值、95% 区间和双侧交换概率。LongMemEval 的 78 题与 72 道可回答题分别按 70 簇复算，历史 STALE 共用的 147 题按 49 簇复算。均与原分析相符。

## 踩坑记录

仅凭两种方法的总体比例无法还原同一段对话中错误的相关性。附件保留每段的分子和分母。零分母指标跳过对应抽样，配对方法分母不同则报错。

## 遗留问题与下一步

该工具核对计数到统计结论这一步，不能验证原文、抽取与判分的语义。完整回答与所依据的事实另用离线查看器提供。完整附件将在复验、补充控制与外部迁移结果齐备后随报告生成。
