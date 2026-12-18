# Step 71：换用 Phi 后，写入错误仍减少，但原因不同

- 日期：2026-12-19
- 对应计划：PROJECT_PROPOSAL.md §6.3–6.6，执行第 62 步锁定的第二种写入模型对照

## 目标

检查同一组对话和写入接口下的相对差值。分开观察第一次写入、后续保留、应更新事件和空槽，避免从一种骨干的结果推断普遍的工作机制。

## 做了什么

- 先在三个开发对话上试跑，随后用锁定的 Phi-4-mini-instruct 四位量化快照处理复验 R 全部 60 段、1,056 轮。B3、Never 与 Selective 各写出 60 份账本。输入不含问题，三者均未生成回答或调用评分服务。
- 按第 62 步从版本重建逐轮计数。看到 Phi 的初次写入和终点差异后，附加一项事后诊断。仅考察两方法都在首轮正确记入的同一版本，比较终点错误率。若中途有错又恢复，定位终点前最后一次从对到错的相邻轮次，按该轮的金标话语类型计数。这里的关联不能单独证明原因。
- 保存两种模型可独立复算的计数与 Phi 写入记录。新增测试覆盖反复失而复得、两方起点不同和归档中的真实样例。

## 流程

```bash
HF_HUB_OFFLINE=1 .venv/bin/python -u -m scripts.run_writer_trial pilot --batch-size 12
HF_HUB_OFFLINE=1 .venv/bin/python -u -m scripts.run_writer_trial main --batch-size 12
python3.11 -S -m scripts.audit_writers --run results/ledgerdial_phi
cp results/final_analysis/ledgerdial_phi.json docs/report/evidence/phi-scores.json
cp results/ledgerdial_phi/writers.jsonl.xz docs/report/evidence/phi-writers.jsonl.xz
python3.11 -S -m scripts.audit_writers
.venv/bin/python -m pytest -q
```

数据来自 `data/ledgerdial/replication.jsonl`。Qwen 对照来自 `docs/report/evidence/primary-trace.jsonl.xz`。复核 Phi 权重清单与提示词散列。配对自助法按整段对话抽取，重复 10,000 次，种子 0。差值取 Selective 减 B3，单位为百分点，区间为 95% 分位数区间。

## 结果

源文件为 `results/ledgerdial_phi/{config.json,summary.json,writers.jsonl.xz}` 和 `results/final_analysis/ledgerdial_phi.json`。R 中每列均在同一模型内部比较。独立纯标准库核查与 162 项测试通过。

| 观察 | Phi Selective | Phi B3 | 配对差值与区间 |
|---|---:|---:|---:|
| 活动检查错误 FIR | 509/2,042 | 831/2,042 | −15.77 [−20.69, −10.96] |
| 应更新未更新 MUR | 59/239 | 153/239 | −39.33 [−45.89, −33.07] |
| 初始错误 | 111/665 | 215/665 | −15.64 [−19.88, −11.75] |
| 初对末错，以全部版本计 | 42/665 | 32/665 | +1.50 [−0.30, 3.36] |
| 终点错误 | 150/665 | 246/665 | −14.44 [−18.68, −10.33] |
| 目标干扰前都对，紧接着丢失 | 3/52 | 13/52 | −19.23 [−32.65, −6.45] |
| 事后检查版本起点都对，终点丢失 | 33/387 | 22/387 | +2.84 [0.51, 5.41] |

Qwen 同起点的 550 个版本中，Selective 末尾丢失 3 个，B3 丢失 82 个。Phi 的 33 次丢失里，21 次最后变错发生在金标标为闲聊的发言。例见 `replication-03` 的第 14 轮，用户询问雨天徒步的装备，Phi 将当前爱好从 pottery 改成 hiking。相邻干扰与完整版本考察的时长和错误类型不同。

Phi 的 Never、Selective、B3 写入调用分别为 1,061、1,352、1,101 次。相对 Never，291 次复核使 FIR 从 565 降至 509，差 −2.74 [−5.02, −0.45]。空槽误填从 28 升至 69，差 +3.52 [1.66, 5.58]。两者不能相加为统一收益。

## 踩坑记录

抽取主字段异常 1 次，B3 有 5 次。两者分别重试 5 和 45 次，含重试的请求中分别有 4 和 1 次达到生成上限。保留原结果并计入用量。两种骨干的分词器不同，不能把跨骨干 token 数差直接换成费用。

## 遗留问题与下一步

对 Phi 的结论仅覆盖写入。对同起点版本的分析属于探索性检查，不能据其区间宣称模型间差异已通过确认性检验。额外的 B3 说明对照按第 70 步独立复算。
