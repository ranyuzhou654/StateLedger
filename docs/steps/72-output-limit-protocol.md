# Step 72：固定外部评测中回答达到生成上限时的敏感性检查

- 日期：2026-12-19
- 对应计划：PROJECT_PROPOSAL.md §6.4–6.6，接续第 66 步的长度核查

## 目标

检查生成长度是否足以改变外部结果的相对次序。不按判分结果选择性地丢弃已生成的回答，保持第 66 步固定的生成上限、对照组和评估方式。

## 做了什么

- 第 66 步将 STALE 回答预算提高到 2,048 token 后，重复同样的两例试跑，四种条件共 24 个输出均未触及上限。正式样本中已有少量达到上限的输出。它们可能完整，也可能尚未结束。
- 在外部扩展条件在线评分前编写 `scripts/audit_limits.py`。保留原判决总数，另将每种方法达到上限的回答分别全部判为错、全部判为对，得到可能的正确数范围。A 减 RAG 的下界是 A 的下界减 RAG 上界，上界取反向组合。每种方法独立变化，不要求改变的判决在真实场景中能够同时出现。
- STALE 官方程序把同一例三项回答放在同一判分请求内。额外将受影响方法中整例三个判决均视为不确定。同例有多次达到上限时只计一组三题。六格等大时，原始通过数除以总题数等于未提前舍入的宏平均。若缺题、重复、格子不平衡或上限坐标越界则停止。
- LongMemEval 限定本次七项完整记录的条件。历史尾部裁剪条件没有同口径的生成上限记录，单列在主表。每次改变单题自身的标签，固定同批其他题。

## 流程

```bash
HF_HUB_OFFLINE=1 .venv/bin/python -u scripts/run_transfer.py stale --phase pilot --batch-size 10
HF_HUB_OFFLINE=1 .venv/bin/python -u scripts/run_transfer.py lme --phase main --batch-size 6
HF_HUB_OFFLINE=1 .venv/bin/python -u scripts/run_transfer.py stale --phase main --batch-size 12
.venv/bin/python -m pytest -q tests/test_output_limits.py
```

三次运行均设 MLX 分配器缓存上限 512 MiB。正式 STALE 的全部用户文本条件尚在运行，其余三项已经完成预测。后续从同一批已导出的 `lme-run.json`、`stale-run.json` 和逐题 CSV 执行 `python3.11 -S -m scripts.audit_limits --export`。

## 结果

`results/transfer_stale_pilot_384/` 与 `results/transfer_stale_pilot/` 使用相同两例，触顶输出分别为 11/24 和 0/24。主样本的 `results/transfer_stale/{rag,stateledger_open,hybrid}/answers.json` 中，分别为 4、0、1 个，共 450 个回答。这 5 个回答均属于 PR。`results/transfer_lme/untruncated/answers.json` 有 1 个答案达到 160 token。两个边界测试通过。此时尚未生成新的外部主表判分。

## 踩坑记录

只标记触顶那一道题，可能遗漏同一次请求中另外两个评分受连带影响的情况。因此加入整例界限。若重抽样削弱了某一类型的权重，微平均就不再自动等于宏平均，故这里明确检查原表每格大小。

## 遗留问题与下一步

这些界限是对已观测评分的条件扰动，不是抽样置信区间，也不估计实际提高输出上限会得到怎样的答案。固定了没有触顶的输出和其他所有模型条件，未覆盖共同的系统性判分偏差。
