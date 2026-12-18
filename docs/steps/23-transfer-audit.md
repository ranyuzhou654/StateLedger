# Step 23：复核外部数据、补齐成本并统一迁移对照

- 日期：2026-12-18
- 对应计划：PROJECT_PROPOSAL.md §5.2、§6.3–6.5，外部评测与成本

## 目标

准确还原外部评测的可见信息、分母与真实检索路径。在两个数据集上共用同一个开放属性适配器，并把预测过程与事后读取金标的程序分离。

## 做了什么

- 将原 LongMemEval 按会话抽取、按主题合并、保留活动键和检索的实现移至 `stateledger/open_ledger.py`。修正原脚本的检索条数说明和嵌入调用计数。缓存检查及统计函数分别放在 `stateledger/replay.py` 和 `stateledger/paired_stats.py`。重新计算原测试所得汇总 JSON 散列一致。
- `scripts/run_transfer.py` 共用按时间排序的前 5 条用户发言、最多 10 条活动事实以及二者拼接。LongMemEval 加入所有用户发言与不截断会话。STALE 继续使用原三维问答提示。预测时只使用会话文本、日期、问题和标识，不传入参考答案、证据标记或会话索引。读取索引定位金标只发生在统计阶段。
- `scripts/judge_lme_transfer.py` 使用项目原有 LongMemEval 评分提示。STALE 使用官方评估脚本。`scripts/analyze_transfer.py` 核对逐题输入、输出和分数，合并共享会话和弃答变体的相关样本，报告配对区间和检索覆盖。
- 增加输入脱敏、排序、话题迁移、截断、聚类与缺少缓存时失败的单元测试。

## 流程

```bash
HF_HUB_OFFLINE=1 .venv/bin/python scripts/run_longmemeval_ku.py --replay --out results/longmemeval_ku_recount
for file in results/longmemeval_ku/judged_*.jsonl; do
  cmp "$file" "results/longmemeval_ku_recount/${file##*/}" || exit 1
done
HF_HUB_OFFLINE=1 .venv/bin/python scripts/run_transfer.py lme --phase replay
.venv/bin/python scripts/analyze_transfer.py lme_replay
.venv/bin/python scripts/analyze_transfer.py stale_historical
.venv/bin/python -m pytest -q tests
```

## 结果

原有三种 LongMemEval 方法的 234 条判分文件逐字节一致。见 `results/longmemeval_ku_recount/summary.json`、`results/transfer_lme_replay/`、`results/final_analysis/lme_replay.{json,csv}` 与 `results/final_analysis/stale_historical.{json,csv}`。56 项测试通过。

- LongMemEval 78 题均采用指定证据会话，含 6 道弃答题。合并相同会话 ID 与基础题号对应的弃答题后得到 70 组。原来标注 full_context 的方法实际只保留末尾 14,000 字符，全部 78 题发生截断，正确 52 题。RAG 命中数据中标记的 144 条用户发言中的 138 条，答对 64 题。开放账本答对 37 题，与 RAG 的配对差值为 −34.62 个百分点，区间 [−48.00, −21.52]。仅看 72 道可回答题分别为 46、59、31 题。
- 开放账本在 156 个会话输入中有 8 次额外尝试，2 个会话没有产生有效 events 列表。40 段账本的活动事实超过 10 条，需要额外计算索引与问题向量。补计这部分后为写 204 次、读 118 次，原计数仅包含写 164 次、读 78 次生成调用。无原文兜底。具体损失机制尚需逐题证据。
- 历史 STALE 对比为 49 个相同样例、每例三个问题。DeepSeek 全文和 CUPMem 分别为 36/147 和 119/147，官方六格宏平均为 24.3% 和 80.9%，按样例微平均的配对差异为 +56.46 个百分点，区间 [46.94, 65.99]。另 1 例 CUPMem 未完成。以上两者均不使用本项目的账本。

## 踩坑记录

原缓存重放额外记录 LedgerDial 的 JSON 请求，但外部任务输入是纯文本。分开通用缓存读取和特定请求的附加记录后，三个文件哈希全部一致。不同任务的缓存命中率不能直接用于推断真实冷启动时间。

## 遗留问题与下一步

使用相同的本地骨干、向量模型和各任务的统一判分器，先试跑两个外部对照，再执行全部样本。报告中将原末尾截断、原文保留、开放账本和主实验的固定属性实现分列。原始外部输入只保存在本地。
