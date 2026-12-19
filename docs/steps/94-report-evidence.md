# Step 94：从逐题证据生成双语图表与离线查看器

- 日期：2026-12-19
- 对应计划：PROJECT_PROPOSAL.md §6.3–6.4，可复现性与补充实验

## 目标

将主实验、补充对照与外部检验的分母、方法和统计口径与原始运行绑定。读者可以从一张表追到逐题证据，并区分主比较与后续探索。

## 做了什么

通过 `scripts/export_evidence.py` 保存逐段计数、判决、输入清单和哈希。扩充 `scripts/verify_report.py`、`scripts/build_report_data.py` 与 `scripts/report_inputs.py`，核对组内成员、成本与统计量。查看器在九个主条件外另列补读、加强写入指令、改问和历史可见性对照。保留时间轴、抽样复核分歧、旧值风险与按题定位。

## 流程

由本地全套 `results/` 原始记录执行前两行。无需重新调用模型。以下命令均在项目根目录运行。浏览器检查使用 Node、Playwright 与本地 Chrome。

```bash
python3.11 -S scripts/export_evidence.py
python3.11 -S scripts/build_report_data.py
python3.11 -S scripts/verify_report.py --check-runs
python3.11 -S -m scripts.replay_trace --check-runs
python3.11 -S scripts/build_report_data.py --check
python3.11 -S -m scripts.replay_trace --html
node scripts/check_trace.cjs
(cd docs/report/evidence && shasum -a 256 -c SHA256SUMS)
```

## 结果

`docs/report/evidence/SHA256SUMS` 共 81 个证据文件，`docs/report/generated/` 共 49 个可重建片段。`results/delivery/StateLedger-Trace.html` 覆盖 A、R 的 120 段对话、2,118 轮、1,571 题和 14,139 条主方法回答。两组均可对照两个补读条件。R 另有 784 题的写入说明、记录视图和改问对照。离线检查通过。R 的补读正误变化筛出 45 题，所问属性曾从闲聊补写 21 题。另三种筛选分别得到 189、99、212 题。各组存在交集。

## 踩坑记录

同题改问会更换问句，补读可能使不同问题的证据同时发生变化。按对话和题号检查唯一性，保留题型和各自的原始问句。独立验证分数后再把补充条件加入查看器，避免对九个主方法重新计数。

## 遗留问题与下一步

查看器覆盖两组合成评测的逐题回答。外部数据只保存可分发的统计和审计信息。证据可用于重放和复算，无法替代独立人工判断。
