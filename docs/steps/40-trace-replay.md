# Step 40：从离线查看器逐轮重建账本和主要成绩

- 日期：2026-12-18
- 对应计划：PROJECT_PROPOSAL.md §6.3、周 9–10，过程展示与可复现性

## 目标

没有模型、密钥或原机器缓存时，读者可以从已导出的逐题证据重新执行 Selective 状态迁移、检验历史版本、复算论文中的主要分子和分母。

## 做了什么

- 查看器加入同轮 Selective、B3 当前值与用户原话对照。显示四种其他结构化方法的版本、九种系统各自的整段写入及读取请求与 token 数。日期和历史问题仍单独显示 M3 按意图读出的值。
- 新增 `scripts/replay_trace.py`。只用 Python 3.11 标准库和仓库内确定性模块，从 HTML 的 JSON 数据中取回候选和原始裁决。每轮先核验门控选择再执行，对照逆向还原的版本。核验标准数据、问题、各时刻的读数、最终证据以及有条件回读分支。
- 复算五种结构化存储的活动错误、更新错误及来源计数。逐题重计九种方法的回答、当前题、过期、纠错撤回及干扰值标记，逐项对照报告计数和用量字段。按专名三元组哈希检查复核编号。测试覆盖单轮多候选执行顺序、拒绝裁决、错误引用及不符合条件的误用标记。
- 浏览器自检增加两种方法在同一历史干扰前后的读数核验，待两组判分均完成时执行。

## 流程

```bash
.venv/bin/python -m pytest -q tests/test_trace.py
.venv/bin/python scripts/export_trace.py --splits test --out results/report-build/trace-reviewed.html
.venv/bin/python -S -m scripts.replay_trace --trace results/report-build/trace-reviewed.html --evidence results/report-build/trial-evidence
.venv/bin/python -S -m scripts.replay_trace --trace results/report-build/trace-reviewed.html --probe test-02-p6 --through 14
node scripts/check_trace.cjs results/report-build/trace-reviewed.html
```

本步的临时证据使用 Step 33 的原评测计数文件与 Step 38 的标签。正式归档后可使用默认目录，直接执行 `python3 -S -m scripts.replay_trace`。运行位置为项目根目录。

## 结果

3 项测试通过。原评测 60 段共 1,062 轮、76 次复核、13,986 个问题与轮次组合、787 题、7,083 个回答、1,494 条专名复核标签全部匹配。指定问题第 14 轮读出 Lumen Analytics。浏览器 787 题检查通过。

## 踩坑记录

账本审计只输出出现过的计数键，完美的一段可能缺少错误数字段。对这类稀疏计数按零处理，问题缺失、字段错位或裁决错配则停止。

## 遗留问题与下一步

重放从保存的候选、复核结果和回答出发，不能替代重新推理或人工判分。控制台的 `--probe` 只展示选定问题的一个时刻，整批完整性检查需不带该参数运行。
