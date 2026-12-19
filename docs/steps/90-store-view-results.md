# Step 90：分离记录组织和展示历史的影响

- 日期：2026-12-19
- 对应计划：PROJECT_PROPOSAL.md §4、§6.2，第 74 步四条件对照

## 目标

在相同问题、固定通用回答程序下，比较固定属性与开放主题各自展示全部活动记录或再附加历史版本的变化。外部评测同时改变了任务和实现。在 R 上可以固定数据。

## 做了什么

完成 Qwen 四种输入各 784 个回答。按对话联合重采样 10,000 次，种子 0。除总体正确和过期误用外，分别计算时间题与其他题，估计固定账本新增历史的变化减开放账本相同变化。附录 M 使用两张可重算的表格。

## 流程

```bash
HF_HUB_OFFLINE=1 .venv/bin/python -u -m scripts.run_store_views
HF_HUB_OFFLINE=1 .venv/bin/python -m scripts.run_store_views --replay
.venv/bin/python scripts/eval_ledgerdial.py --data data/ledgerdial/replication.jsonl --run results/ledgerdial_replication_views --judge gemini-3.1-flash-lite --batch-size 24 --workers 1 --min-interval 4.2
python3.11 -S -m scripts.audit_store_views --export
cp results/final_analysis/views.json results/final_analysis/views.jsonl.xz docs/report/evidence/
python3.11 -S -m scripts.audit_store_views --check-runs
.venv/bin/python -m pytest -q tests/test_store_views.py tests/test_audit_recovery.py tests/test_recovery*.py
```

## 结果

见 `results/ledgerdial_replication_views/` 及 `results/final_analysis/views.json`。3,136 个回答合并为 2,309 项判分任务，479 项有缓存，余下 1,830 项分 77 批处理。没有回答触及上限。20 项联合测试通过。

| 写入与记录范围 | 答对 /784 | 时间 /220 | 其余 /564 | 旧值误用 /394 | 读 token |
|---|---:|---:|---:|---:|---:|
| 固定，只看活动 | 528 | 33 | 495 | 64 | 256,254 |
| 固定，附历史 | 628 | 117 | 511 | 59 | 352,869 |
| 开放，只看活动 | 390 | 38 | 352 | 92 | 272,229 |
| 开放，附历史 | 404 | 56 | 348 | 92 | 387,501 |

- 追加历史带来的正确率变化为 +12.76 点 [10.47, 15.11] 和 +1.79 点 [−0.64, 4.15]。差中差 +10.97 点 [7.93, 13.96]。只看时间题，差中差 +30.00 点 [21.76, 38.43]。
- 旧值误用变化分别是 −5 和 0 次，交互区间 [−5.56, 2.90] 点。增加历史对准确率的帮助更清楚。
- 开放写入 1,134 次，含 78 次重试。1,056 轮中 440 轮没有记录，存入 722 条，最终保留 420 条活动记录。固定账本沿用主实验写入 1,163 次。

## 踩坑记录

各方法同题同文的判决逐项核对。按请求指纹确认不同视图确实改变了输入。官方接口偶发慢响应，复用现有重试和缓存。报告表中的差中差用原始未舍入量计算。

## 遗留问题与下一步

当前记录统一给出获知日。主系统 M3 还看到版本筛选结果和有效日期。不能把通用回答程序和主系统的差值简单解释为 M3 单独带来的收益。
