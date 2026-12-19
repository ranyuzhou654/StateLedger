# Step 87：控制官方 STALE 判分的批次间隔

- 日期：2026-12-19
- 对应计划：PROJECT_PROPOSAL.md §6.4，补充第 51 步的判分恢复

## 目标

单线程仍可能超过服务当时每分钟 15 次的配额。保留官方评分程序、任务顺序、判分提示和三项联合评判，只调整调用的时间间隔。

## 做了什么

- `scripts/judge_stale.py` 增加 `--batch-interval`。本次串行使用 Gemini 3.1 Flash Lite 时，连续两个十例批次开始时间默认相隔至少 61 秒，已用时间从等待中扣除。可显式设为 0。其他模型与并行配置沿用旧默认值。
- 已处理的有效结果仍按原散列复用，检查点覆盖全部记录时无须等待。用模拟时钟测试长短调用、进度恢复、负数和非有限间隔。

## 流程

主运行的串行命令按方法逐个启动。RAG 已启动并按原计划补判，后三种方法加载新间隔。复现时可在所有条件都指定间隔。

```bash
.venv/bin/python -m pytest -q tests/test_stale.py tests/test_transfer.py
for m in rag stateledger_open hybrid all_user; do
  .venv/bin/python scripts/judge_stale.py --run "transfer_stale/$m" --concurrency 1 --batch-interval 61 || exit 1
done
```

## 结果

`results/transfer_stale/rag/judging.log` 记录原速首次接受 41/50 条，补判 9 条，最终 50/50。`judge_checkpoint.json`、`judge_details.json` 与 `summary.json` 都已保存，另三种条件的总结果单列。24 项相关测试通过。

## 踩坑记录

只限定并发数无法限制单位时间的调用数。官方程序把部分 HTTP 429 转成三项全错，外层按错误标记排除这些记录并重试。批次节流在外层完成，官方程序和评分口径均保持原样。

## 遗留问题与下一步

各进程独立计时，跨方法或其他进程的请求仍可能叠加。遇到限流仍需检查有效判决数和最终覆盖。
