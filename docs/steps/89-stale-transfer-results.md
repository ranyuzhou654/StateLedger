# Step 89：核算 STALE 四种条件与输出上限影响

- 日期：2026-12-19
- 对应计划：PROJECT_PROPOSAL.md §5.2、§6.3、§6.4，第 29、51、57、66、72、87 步

## 目标

在相同的 Qwen3-4B、BGE-M3 和官方 STALE 评测程序下比较开放账本、原话检索、两种证据拼接和完整用户发言。检查遗漏评分、证据会话、调用成本和输出上限。与早期 DeepSeek 上的 CUPMem 分开报告。

## 做了什么

完成固定 50 例、每例 50 个会话、每例三个任务、四个条件的原始推理与官方判分。另把 LongMemEval 与 STALE 的读写成本和两种证据的互补情况写入附录 D，修正第 57 步的条件数量笔误。

## 流程

使用 `data/stale_subset50_seed0.json`、第 29 步固定的官方程序与第 66 步的生成上限。原始输入不向预测器透露参考、新旧证据位置或冲突解释。官方程序统一使用 gemini-3.1-flash-lite。原话检索启动时未设批次间隔，其余三项按第 87 步执行。复现可统一指定 61 秒。先按第 85 步完成 LongMemEval，整簇抽样按案例配对，重复 10,000 次，种子 0。

```bash
HF_HUB_OFFLINE=1 .venv/bin/python -u scripts/run_transfer.py stale --phase main --batch-size 12
for m in rag stateledger_open hybrid all_user; do
  .venv/bin/python scripts/judge_stale.py --run "transfer_stale/$m" --concurrency 1 --batch-interval 61 || exit 1
done
.venv/bin/python scripts/analyze_transfer.py stale
dir=results/report-build/trial-evidence
python3.11 -S scripts/export_evidence.py --dest "$dir" --splits lme stale
python3.11 -S -m scripts.audit_limits --evidence "$dir" --export
.venv/bin/python -m pytest -q tests/test_transfer.py tests/test_output_limits.py tests/test_stale.py
```

## 结果

原始记录在 `results/transfer_stale/<方法>/{answers.json,judge_details.json,summary.json}`，汇总在 `results/final_analysis/stale.{csv,json}`、`output-limits.json`。每格 25 例。宏平均单位为百分比。26 项测试通过。

| 方法 | T1 SR / PR / IPA | T2 SR / PR / IPA | 通过 | 宏平均 |
|---|---|---|---:|---:|
| 五条原话 | 16 / 4 / 32 | 12 / 0 / 8 | 18/150 | 12.0 |
| 开放账本 | 24 / 12 / 20 | 28 / 8 / 8 | 25/150 | 16.7 |
| 拼接 | 16 / 12 / 24 | 8 / 0 / 8 | 17/150 | 11.3 |
| 全部用户发言 | 12 / 0 / 16 | 20 / 0 / 4 | 13/150 | 8.7 |

- 账本减检索为 +4.67 点 [−2.67, 12.00]，减全部用户发言为 +8.00 点 [1.33, 15.33]。区间按三项任务一起抽样，比较通过率。两类各有 25 例，因此原样本通过率与六格宏平均一致。这里的比较是探索性的。
- 账本与检索各自单独答对 17 和 10 项，都对 8 项，都错 115 项。拼接在这四组中分别通过 6、3、7 和 1 项。两种证据同时提供给小模型并未保留所有单独成功。
- 检索取到新证据所在会话的一条消息 96 次，其中通过 15 次。账本取到源自该会话的活动事实 117 次，其中通过 24 次。会话命中不等于选对了具体事实。
- 600 个回答中 8 个触顶。允许单项判决改变，账本减检索仍介于 +3 至 +7 项。允许该例联合评分三项一起变化，范围扩至 −2 至 +10 项。LongMemEval 双方全文触顶 1 题，范围 57–58/78。这是对既有评分的不确定性界限，不能预测实际加长生成的效果。

## 踩坑记录

原话检索首轮 9 条、全部用户发言首轮 1 条需要补判。最终四份记录各有 50 条有效判决，没有将调用失败作为不通过。早期表中的 80.9% 是 CUPMem 在另一模型和 49 个共同案例上的成绩。

## 遗留问题与下一步

最高只通过 25/150 项。当前配置没有显示能可靠解决隐含冲突。固定样本很小。不同方法的证据长度也不同。不能从这些数据推断开放属性条件下的优越性，或与早期 CUPMem 做同条件不退化主张。
