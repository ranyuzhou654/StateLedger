# Step 84：核算换一种问法造成的损失和恢复

- 日期：2026-12-19
- 对应计划：PROJECT_PROPOSAL.md §4.5、§6.2，落实第 35、36 步

## 目标

把记忆不变、只改问题表述时的损失，与检索辅助理解问题能挽回的部分分开量化。核对过期前提与正确前提两个方向。

## 做了什么

按锁定规则给 R 的 784 道问题分配 69 种新表述，完成四种方法共 3,136 条回答判分，合并相同回答后处理 2,438 项。保留主实验原判，逐题配对。把结果写入报告表 19。

## 流程

按第 35–36 步准备输入，使用同一 Qwen3-4B、BGE-M3、固定问句、原记忆和原判分器。对 60 段对话做 10,000 次配对重采样，种子 0。

```bash
HF_HUB_OFFLINE=1 .venv/bin/python scripts/run_wording.py predict --batch-size 12
run=results/ledgerdial_wording
.venv/bin/python scripts/eval_ledgerdial.py --data "$run/wording.jsonl" --run "$run" --judge gemini-3.1-flash-lite --batch-size 24 --workers 1 --min-interval 4.2
.venv/bin/python scripts/analyze_wording.py
.venv/bin/python -m pytest -q tests/test_query_templates.py tests/test_wording.py tests/test_report_evidence.py
```

## 结果

见 `results/final_analysis/wording.{csv,json}` 与 `results/ledgerdial_wording/{premise_check.json,route_checks.jsonl,eval_summary.json}`。102 批全部完成，26 项针对性测试通过。下表最后一行的差值对照改写后的 Selective，其他行对照各自原题。区间为配对 95% 区间，单位为百分点。

| 方法 | 原题 /784 | 新表述 /784 | 差值及区间 | 无疑点新题 /494 | 新题旧值误用 /394 |
|---|---:|---:|---:|---:|---:|
| B3 | 521 | 518 | −0.38 [−2.96, 2.27] | 322 | 78 |
| 全文 | 608 | 577 | −3.95 [−7.06, −0.90] | 379 | 70 |
| Selective | 705 | 622 | −10.59 [−13.05, −8.12] | 398 | 10 |
| 检索辅助 | — | 697 | +9.57 [7.41, 11.79] | 440 | 8 |

- Selective 原题到改写，8 题改对、91 题改错。再用检索辅助，77 题改对、2 题改错。无疑点子集也净多答对 42 题，差 8.50 点 [5.84, 11.34]。
- 属性、意图和日期三者都匹配的题数依次为 784、606、771。正反前提都判断正确的分别为 77、0、74 组，分母为 78。仅取带过期前提的 78 个原任务，最终回答正确的分别为 78、66、76 题。两种统计测量的环节不同。
- 例 `replication-00-p7`，把请求中的周五 11 点换成周三 9 点才符合当前例会时间。改写后的问题不再以 Since 开头，原解析器未识别为前提核查，辅助后两种状态都正确。

## 踩坑记录

原任务的前提全都过期，单看原问题无法排除一概反驳也得分。增加成对的正确前提，仅在读取层核对两种状态。检查了逐题回答、裁决记录与改写前的属性和时间。

## 遗留问题与下一步

改写和盲查仍有 AI 参与。290 题所在表述存在语义或范围疑点。剔除这些题改变题型构成。按对话得到的区间不反映模板抽样误差。检索辅助是附加实验，没有替换主方法。
