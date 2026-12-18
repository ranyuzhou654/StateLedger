# Step 55：把全部检查点错误分为起点失误与后续损失

- 日期：2026-12-19
- 对应计划：PROJECT_PROPOSAL.md §6.3、§6.6，RQ1 的事后机制诊断

## 目标

同一个错误可能在多个检查点重复出现。回答两个问题。第一，全部 FIR 错误中有多少来自原本记对、随后出错的事实。第二，给每个版本相同的权重，保留优势是否还存在。

## 做了什么

- `scripts/audit_lifetimes.py` 从金标打开、替代与撤销操作还原每个用户版本。起点是要求写入的轮次，终点为关闭前一轮或最后一轮。两者均按消息到达顺序。后来才被纠错的版本也保留，明确否定作为一个值。
- 所有检查点按该方法自己在起点的取值是否正确分组。分别按原匹配和归一化字符串相等重算。起点与检查点之间的过程不必持续正确或持续错误。
- 另在全部金标版本上只比较起点和终点。相同对话的所有版本及检查点按整段对话有放回配对重采样，10,000 次，种子 0。分母固定为相应观察口径的全部位置。
- `scripts/export_evidence.py` 将估计加入诊断附件，`scripts/replay_diagnostics.py` 可从合成数据和逐题归档逐项重建。图表入口为 `scripts/build_report_data.py` 和 `docs/report/sections/versions.tex`。

## 流程

```bash
python3.11 -S -m scripts.audit_lifetimes
p=results/report-build/trial-evidence
.venv/bin/python scripts/export_evidence.py --dest "$p" --splits test replication test_gate replication_gate test_names replication_names test_misuse replication_misuse stale_historical lme_replay
python3.11 -S -m scripts.replay_trace --evidence "$p"
python3.11 -S scripts/build_report_data.py --partial --evidence "$p" --dest results/report-build/tables
.venv/bin/python -m pytest -q tests
```

## 结果

来源为 `results/final_analysis/{test,replication}_versions.{csv,json}`。a 为 Selective，b 为 B3。按方法内起点状态拆分后，逐对话加总与原报告中 FIR 完全一致。

| 集合 | 观察口径 | Selective | B3 | 差值及 95% 区间（百分点） |
|---|---|---:|---:|---|
| 原评测 | 起点对、检查时错 | 12/1,998 | 354/1,998 | −17.12 [−19.82, −14.50] |
| 原评测 | 起点错、检查时也错 | 257/1,998 | 181/1,998 | +3.80 [0.05, 7.62] |
| 原评测 | 每个版本的终点错误 | 72/677 | 162/677 | −13.29 [−16.15, −10.34] |
| 复验 | 起点对、检查时错 | 8/2,042 | 333/2,042 | −15.92 [−18.17, −13.64] |
| 复验 | 起点错、检查时也错 | 251/2,042 | 178/2,042 | +3.58 [−0.79, 8.05] |
| 复验 | 每个版本的终点错误 | 71/665 | 155/665 | −12.63 [−15.69, −9.39] |

复验的 665 个版本中有 577 个被 FIR 检查过。以全部版本为分母，起点对且终点错有 3 和 99 个，严格匹配下有 3 和 96 个。同样的核算覆盖原评测的 677 个版本，其中 601 个进入 FIR。全部 124 项测试通过。

## 踩坑记录

若只用对话结束时仍活动的版本，会丢失后来被替代或纠正的版本。按金标写入与关闭轮次构造区间，补上无检查点的短版本。所有检查都只要求取值匹配；来源匹配由第 34 步单独处理。

## 遗留问题与下一步

起点错误既可能源于抽取漏记，也可能源于写入决策、错误归属或匹配规则。这里是错误总数的加法分解，无法单独识别因果。
