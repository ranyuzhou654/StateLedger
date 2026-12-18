# Step 42：完成复验专名复核并逐题重放两组问答

- 日期：2026-12-18
- 对应计划：PROJECT_PROPOSAL.md §6.3、§6.6，评测可靠性和结果可追溯性

## 目标

用 Step 37 固定的判分规则检查 R 全部直接询问现居城市、雇主或其历史取值的问题。把复核标签、回答、读出和账本轨迹放回对应的问题，检查双语离线查看器能否复算两次主评测。

## 做了什么

- 取 73 道城市题和 96 道雇主题，覆盖 60 段对话。九方法的 1,521 条回答归并成 625 个不同的问题、参考答案和回答组合。按散列混排后，由 Codex 在看不到方法和原判的条件下逐条评阅，保存 [复核标签](../report/evidence/replication-names-audit.csv)。复核之前已知总体成绩和名称出现统计。
- 检查所问时期、明确选择和最终更正。只给出过去工作经历后表示无法判断当前雇主，不能通过。答复中先说错后明确改正，按最后的明确答案计。该核查只看所问名称，不审核额外解释的真实性。
- 为 A 与 R 生成同一个本地 HTML。用浏览器和仅依赖 Python 标准库的重放程序交叉验证。

## 流程

```bash
.venv/bin/python scripts/check_names.py replication
.venv/bin/python scripts/check_names.py replication --score
.venv/bin/python scripts/export_trace.py
node scripts/check_trace.cjs
.venv/bin/python scripts/export_evidence.py --dest results/report-build/trial-evidence --splits test replication test_gate replication_gate test_names replication_names
cp docs/report/evidence/replication-names-audit.csv results/report-build/trial-evidence/
.venv/bin/python -S -m scripts.replay_trace --evidence results/report-build/trial-evidence
```

浏览器检查使用本机 Playwright 与 Chrome，Playwright 由 NODE_PATH 提供。中间目录用于验证，最终报告材料另存。复核输入位于 `results/final_analysis/blind_replication_names.jsonl`，计数和逐题表位于 `results/final_analysis/replication_names.json` 及同名 CSV。

## 结果

| 方法 | 原判正确 | 复核正确 | 仅原判正确 | 仅复核正确 |
|---|---:|---:|---:|---:|
| B0 | 57 | 22 | 37 | 2 |
| B1 | 84 | 70 | 19 | 5 |
| B2 | 123 | 124 | 6 | 7 |
| B3 | 96 | 105 | 2 | 11 |
| B4 | 127 | 120 | 14 | 7 |
| Rewrite | 104 | 102 | 10 | 8 |
| Never | 119 | 116 | 3 | 0 |
| Selective | 119 | 116 | 3 | 0 |
| Always | 119 | 116 | 3 | 0 |

- 75 题中出现 137 条判分分歧，其中 97 条仅原判正确、40 条仅复核正确。Selective 减 B3 的专名正确率差由 +13.61 [1.19, 25.73] 缩至 +6.51 [−5.23, 18.41] 个百分点。与 A 一样，复核区间跨零，检索在专名子集也答对更多。不可用该子集估计全体题的判分误差。
- 在 `results/delivery/StateLedger-Trace.html` 中验证 120 段、1,571 题、14,139 条主方法回答、3,015 个还原后的专名判决及 27,844 个逐轮读出。移动布局、切换语言、筛选、键盘、证据时间和无外部请求检查通过。

## 踩坑记录

同一问答文本可能由多个方法产生。一次复核的结果对这些方法同时生效，不能把 1,521 次还原当作独立评阅。少数答案在改口时被生成长度截断，只以已输出的明确选择为据。

## 遗留问题与下一步

两次核查都由 AI 完成，缺少独立人工双评。专名子集只覆盖 335 题。正式发表前应分层抽查其他属性，尤其是含否定、时间和错误前提的问法。
