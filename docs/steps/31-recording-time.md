# Step 31：按写入时间还原账本并逐前缀核对

- 日期：2026-12-18
- 对应计划：PROJECT_PROPOSAL.md §5、§6 双时态事实账本和证据追溯

## 目标

对固定的有效日期，允许查询系统在不同写入轮次结束时知道的事实。要求还原出的所有非空用户版本及其字段与从头重放相同前缀一致。保持原评测模型和最终回答不变。

## 做了什么

- 在 `stateledger/history.py` 增加 `records_at` 和 `evidence_at`。按从零开始的截止轮次移除未来写入和确认，并消除未来关闭状态、关闭轮次与失效时间的泄漏。−1 表示写入前。
- 用 `scripts/check_history.py` 逐前缀重跑 Selective，复用已缓存的 M1 和裁决输出，对照最终记录反推的快照。
- 在 `scripts/export_trace.py` 及查看器模板中加入双语时间滑块。滑块控制相同问题的 M3 读数，原文、最终回答和评分仍可用于对照。新增晚报更新、纠错前的证据、撤回、确认和拷贝隔离测试。

## 流程

在已有三组轨迹和本地缓存的环境中运行以下命令。导出单组只需要对应的预测、判分与轨迹。

```bash
.venv/bin/python -m pytest -q tests/test_history.py
for s in dev test replication; do .venv/bin/python scripts/check_history.py "$s"; done
.venv/bin/python scripts/export_trace.py --splits test --out results/report-build/trace.html
```

用 Chrome 无头模式打开导出文件，在 `test-02-p6` 使用键盘从第 14 轮切换至第 15 轮，核实读数变化。检查语言切换、空搜索、重置、错题筛选和 390 像素视口布局。

## 结果

两个测试通过。三个 `results/final_analysis/*_snapshots.json` 记录的匹配数依次为 363/363、1,062/1,062、1,056/1,056。晚报前后相同日期的读数发生变化的次数依次为 4/6、7/13、5/13，变化本身不代表更准确。787 题页面在上述操作中没有外部请求或脚本报错。示例读数从 Lumen Analytics 变为 Northwind Labs。

## 踩坑记录

复验中 20 个前缀含无版本的空键。撤回时可能生成占位键，但该键没有创建时间。比较及导出均忽略空键，同时保留所有带版本的字段。模型任意改写并可丢弃早期版本的账本不适用于这类还原。

## 遗留问题与下一步

前缀检查证明快照还原的一致性。原始抽取和时间判断仍可能出错。待复验判分完成后导出双样本查看器，并在报告中分别呈现还原一致率与时间题正确率。
