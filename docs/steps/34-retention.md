# Step 34：定位干扰前后的反转并核查问题对应的来源轮次

- 日期：2026-12-18
- 对应计划：PROJECT_PROPOSAL.md §6.3，过度更新和来源可信度

## 目标

检查干扰前双方的起点是否相似，区分原有错误和新增损失。对每个有明确标准值的问题，核对最终读取时提供给模型的版本与原始消息。

## 做了什么

`scripts/audit_preservation.py` 在每次回忆、假设或转述前后分别还原活动值，记录两者是否都在干扰前正确、期间丢失、纠正或持续错误。对原匹配和仅允许归一化后文本相同的严格匹配重复计算。对每道非 UNKNOWN 题确认存在唯一一个未撤销且值等于金标的来源，检查 Selective 读出的值、轮次及底层记录的证据是否为原文的非空逐字子串。将两类明细加入报告证据导出，并与原配对计数交叉验证。

## 流程

```bash
for s in dev test replication; do .venv/bin/python scripts/audit_preservation.py "$s"; done
.venv/bin/python scripts/run_operation_control.py replication --check
.venv/bin/python scripts/export_evidence.py --splits test --dest results/report-build/trial-evidence
.venv/bin/pytest -q tests/test_report_evidence.py tests/test_preservation.py
```

读取 `results/ledgerdial_<split>/traces_{stateledger,llm_free}.jsonl`，核对配置中的输入散列。每个评测集合按 60 个对话簇重采样 10,000 次，seed 0。无需读取回答判分。

## 结果

详见 `results/final_analysis/{dev,test,replication}_{preservation.json,retention.csv,provenance.csv}`。6 项针对性测试通过。复验原 B3 的 60 份账本和 784 条回答均从缓存重现。

| 位置与匹配口径 | 原评测 Selective / B3 | 复验 Selective / B3 |
|---|---:|---:|
| 干扰前，120 处中值正确 | 93 / 115 | 92 / 111 |
| 干扰后，120 处中值正确 | 91 / 28 | 91 / 25 |
| 双方先前正确时又丢失 | 2 / 73（90 处） | 1 / 73（89 处） |
| 严格匹配后同一统计 | 2 / 71（88 处） | 1 / 71（87 处） |

复验中，干扰前正确率差值为 −15.83 个百分点，95% 区间 [−25.00, −7.50]，干扰后为 +55.00，区间 [41.67, 66.67]。在 42 个双方此前都正确的回忆位置中，Selective 丢失 1 个，B3 丢失 38 个。假设为 0 和 29（共 38），转述为 0 和 6（共 9）。

A 中 767 道非 UNKNOWN 题有 703 道提供支持记录，其中值正确 685 道，值与来源均正确 684 道，证据还逐字匹配 683 道。R 的对应计数为 764、703、680、678、676。条件来源匹配率和覆盖全部有答案问题的联合匹配率需要同时说明。

## 踩坑记录

按干扰后的错误数判断新损失，会把已经错的事实再计一次。复验 Selective 干扰后错的 29 处中有 28 处此前已错。UNKNOWN 表示没有足够证据，不具备唯一肯定来源，单独排除。证据逐字匹配只检查可定位性，记录本身仍可能误读用户的意思。

## 遗留问题与下一步

这是看过写入轨迹后的机制诊断。干扰类型和表述风格可能同时影响两种写入器，双方此前都正确的样本也有选择性。结合固定前文的分支实验与不筛选样本的主要指标解释。
