# Step 29：为 STALE 增加同模型的完整用户历史对照

- 日期：2026-12-18
- 对应计划：PROJECT_PROPOSAL.md §5.2、§6.3、§6.5，外部评测成本及不退化检查

## 目标

给开放账本和检索方法提供一个没有进行证据筛选的同底座参考。保证模型看不到标准答案、会话重要性标签和标注位置。

## 做了什么

- 在 `scripts/run_transfer.py` 增加 STALE 的 all_user 条件。完整保留全部 50 个会话的用户发言、日期和序号，与 RAG 使用相同的文本格式及系统提示，仅去掉前五条的限制。助手发言与用户属性的标注均不提供。按长输入逐题生成，不计入未使用的向量和结构化写入。
- `scripts/analyze_transfer.py` 对四个条件报告逐题配对差异、样例聚类区间和六格官方结果，同时以 RAG 及 all_user 为参照。主评估仍使用 Step 23 的 RAG，对 all_user 的比较属于补充材料。
- 记录样本准备、抽取、上下文构建、生成的实测时间、各方法实际批量和最长输入。增加覆盖所有用户轮、无检索成本及无事实泄漏的测试。

## 流程

```bash
.venv/bin/python -m pytest -q tests/test_transfer.py
HF_HUB_OFFLINE=1 .venv/bin/python scripts/run_transfer.py lme --phase replay
```

先在两个原始子集样例进行 pilot，确认本地资源充足。再运行全部 50 个指定样例。每阶段各自保存配置、运行时间与预测。统一使用官方 STALE 判分器。比较前核查错误调用、输入散列和逐题覆盖。

```bash
HF_HUB_OFFLINE=1 .venv/bin/python scripts/run_transfer.py stale --phase pilot --batch-size 10
HF_HUB_OFFLINE=1 .venv/bin/python scripts/run_transfer.py stale --phase main --batch-size 12
for method in rag stateledger_open hybrid all_user; do
  .venv/bin/python scripts/judge_stale.py --run "transfer_stale/$method" --concurrency 1
done
.venv/bin/python scripts/analyze_transfer.py stale
```

## 结果

`results/transfer_lme_replay/` 仍可复现原有两种预测，各 78 条。新增 STALE 的对照结果将在运行完成后写入 `results/transfer_stale/all_user/` 和 `results/final_analysis/stale.json`。本步无新模型成绩。

## 踩坑记录

历史 STALE 运行使用另一骨干及按金标位置保留相关会话的裁剪程序，不能替代当前方法的无筛选对照。仅提供用户消息，也使读入的上下文范围与当前三个方法能看到的原始材料更接近。

## 遗留问题与下一步

完整用户历史的输入可能显著长于检索对照，所需时间和显存需要实测。本实验没有预先规定非劣界值，无法从不显著的差异推出方法等效。
