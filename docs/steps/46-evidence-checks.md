# Step 46：把交叉统计和两类复核接入离线证据核验

- 日期：2026-12-19
- 对应计划：PROJECT_PROPOSAL.md §6.4、§8、§9，独立重算与逐题追溯

## 目标

让读者无需模型、在线密钥或原推理环境，便能复算新的对照和敏感性分析，并能定位与原判有分歧的回答。

## 做了什么

- 扩充 `scripts/export_evidence.py`、`scripts/verify_report.py`。导出和复算四格实验、等预算候选组合、专名与旧值复核、问题改写的逐题路径。重算部分只使用标准库，独立从各组整数计数恢复百分比与配对区间。
- `scripts/run_wording.py` 按问题和读法输出路由、前提拒绝及支持标记，用于核查同一问题能否同时答对相反前提。此前汇总结构不变。
- `stateledger/paired_stats.py` 和 `scripts/audit_stale_use.py` 支持抽取全部 60 个对话簇，同时保留仅对有机会发生错误的簇重采样的估计。
- `docs/report/trace-template.html` 和导出脚本展示 Selective、B3 的四分类复核，提供筛选。重放时从原题与回答重建 SHA-256，校验遮蔽时的标签及题目身份。追加浏览器和统计测试。

## 流程

```bash
.venv/bin/python scripts/audit_stale_use.py --score
.venv/bin/python scripts/export_evidence.py --dest results/report-build/trial-evidence --splits test replication test_gate replication_gate test_names replication_names test_misuse replication_misuse stale_historical lme_replay
cp docs/report/evidence/*names-audit.csv results/report-build/trial-evidence/
.venv/bin/python scripts/export_trace.py
node scripts/check_trace.cjs
.venv/bin/python -S -m scripts.replay_trace --evidence results/report-build/trial-evidence
.venv/bin/pytest -q tests
```

浏览器检查使用 Chrome 和本机 Playwright。按 Step 35–36 的配置重新运行问题路由后，`results/ledgerdial_wording/route_checks.jsonl` 共 2,352 条，每种读法 784 条。

## 结果

- 目前已验证每组主评测与交叉实验的 720 行计数和 29 组差异，等预算对照共 2,118 轮，专名判决 3,015 条、旧值判决 1,586 条。浏览器检查通过。核对日志在 `results/report-build/midexport.log`。工作区测试通过 100 项，含当前开发中的其他实验测试。
- Step 45 的纠错和撤回子集只有 A 的 50 段和 R 的 46 段含合格题，原区间按这些对话重采样。按 Step 44 的 60 段框架重算，在无对应题目的对话上分子、分母均为 0，A 的区间变为 [−56.72, −30.67]，R 为 [−53.13, −26.39]，差值仍为 −43.21、−39.47 个百分点。最终报告采用 60 段结果，另存条件结果。

## 踩坑记录

分组程序若仅接收合格题，会自动排除没有这类题的对话，导致重采样总体改变。明确提供完整对话列表，测试同时覆盖抽到分母为 0 的整次重采样。两种方案的点估计相同。

## 遗留问题与下一步

在操作对照、改写和外部实验完成后重建正式证据目录，验证最终数据和打包文件。当前中间目录不作交付。
