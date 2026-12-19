# Step 73：核对两款模型的日期恢复与原始对话适用范围

- 日期：2026-12-19
- 对应计划：PROJECT_PROPOSAL.md §4.4、§6.2，有效时间与受控测试

## 目标

按第 64 步固定的配对方案，测量将明确的相对时间交给日历运算的影响，并核对该规则能否影响主实验。

## 做了什么

- 使用提交 `1c4bd7b` 固定的 60 组、每组 8 个条件，每款模型分别推理 360 条唯一输入，共 720 份独立调用的候选结果。每个输入最多抽取一次，同一输入对应两种可能日期时复用候选。无复核、无问答。未改变冻结系统。
- 将候选压缩到 `docs/report/evidence/calendar-{qwen,phi}.jsonl.xz`，随附 `calendar.json`。检查同一输入改日期前后的实际当前值完全一致。增加对主实验 A、R 原始抽取逐条运行相同规则的检查及测试。此适用范围分析为事后补充。

## 流程

```bash
HF_HUB_OFFLINE=1 .venv/bin/python -u -m scripts.run_calendar_trial qwen --batch-size 12
HF_HUB_OFFLINE=1 .venv/bin/python -u -m scripts.run_calendar_trial phi --batch-size 12
python3.11 -S -m scripts.audit_calendar_trial --run results/calendar_trial
cp results/calendar_trial/calendar-*.jsonl.xz results/final_analysis/calendar.json docs/report/evidence/
python3.11 -S -m scripts.audit_calendar_trial
.venv/bin/python -m pytest -q
```

使用固定提示、温度 0 和第 66 步的本地模型快照。完整变更要求新旧值、来源轮次、旧值结束日与新值生效日都正确。60 组配对重采样 10,000 次，种子 0。

## 结果

每个模型与说法的分母均为 120。明细见 `results/final_analysis/calendar.csv`，汇总见同目录 `calendar.json`，原始输出见 `results/calendar_trial/`。

| 表达 | Qwen 原始 → 重算 | Phi 原始 → 重算 |
|---|---:|---:|
| 年月日 | 120 → 120 | 82 → 82 |
| 精确天数 | 28 → 120 | 7 → 109 |
| 大约几周前 | 14 → 14 | 0 → 0 |
| 最近 | 0 → 0 | 0 → 0 |

两模型各有 107 个精确天数候选被改写，分别多恢复 92 和 102 次完整变更，均无反向损失。百分点差与 95% 区间分别为 +76.67 [67.50, 85.83] 和 +85.00 [76.67, 91.67]。Phi 还剩的 11 例都未记对新城市。全部 960 个条件的当前值逐条相同。A 的 1,062 轮与 R 的 1,056 轮，能被该规则改变的原始候选均为零。离线测试 165 项通过。

## 踩坑记录

仅比较新值是否答对会遗漏由一个错误值改成另一错误值的情况。复算时改为直接比较两次执行的实际取值，结果一致。

## 遗留问题与下一步

同一句含糊描述在配对设计中对应两个可能日期，固定输出单日的命中率最高为 50%。应进一步评价区间或追问策略。直接陈述、旧值已知的对照不能代表自然对话，本次收益也不计入主实验。
