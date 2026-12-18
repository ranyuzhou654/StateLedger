# Step 52：从主实验归档重放消融、错误归因与遮蔽核查

- 日期：2026-12-19
- 对应计划：PROJECT_PROPOSAL.md §6.2、§6.6、§11，独立复查附加实验

## 目标

读者只拿到合成对话和逐题附件时，能核查主结果表之外的机制分析。重点核对改用全文的获益与风险、保留与来源、裁决和抽取诊断，以及混排答案后的第二次判断。

## 做了什么

- `scripts/export_evidence.py` 导出两组诊断参考值，临时证据目录也复制归档与需要的复核标签。
- `scripts/replay_diagnostics.py` 从原始问题与归档中的抽取、裁决、版本及预测重建主比较的错误分类、全部断言与只读当前两个干预、标注事件重放和门控结果。逐行对照干扰前后及来源表。
- 对 Never 与 Selective 两种写入方式根据版本是否存在重选读取路径，在相同问题上计算改对数、改错数、旧值风险和五个配对差值的区间与精确概率。
- `scripts/check_judge.py` 支持从逐题归档重新抽取相同的混排样本。验证样本哈希、两次 AI 判分的一致率、κ 和策略间不同回答的复核结果。抽取和错误定位的确定性函数保留在 `stateledger/ledgerdial/diagnostics.py`。按需加载分析依赖，离线重放无需安装 NumPy。
- 补充测试检查路由选择后的旧值误用、分母和错误区间，防止只检查总分而错过相反方向的风险变化。

## 流程

原始运行机执行下列检查。临时目录保留前一版的八份 JSON，逐字节检查重构前后内容。发布后可在检出副本根目录单独运行 `python3.11 -S -m scripts.replay_trace --html`。

```bash
set -e
base=$(mktemp -d results/report-build/diagnostics-check.XXXXXXXX)
for s in test replication; do
  for item in ${s}_extraction ${s}_preservation judge_${s} judge_${s}-changes; do
     cp results/final_analysis/$item.json "$base/"
  done
  HF_HUB_OFFLINE=1 .venv/bin/python scripts/audit_extraction.py "$s" > "$base/$s.log"
  .venv/bin/python scripts/audit_preservation.py "$s" >> "$base/$s.log"
  .venv/bin/python scripts/check_judge.py "$s" --score >> "$base/$s.log"
  .venv/bin/python scripts/check_judge.py "$s" --changes --score >> "$base/$s.log"
  for item in ${s}_extraction ${s}_preservation judge_${s} judge_${s}-changes; do
     cmp results/final_analysis/$item.json "$base/$item.json"
  done
done
echo Compared 8 diagnostics
.venv/bin/python scripts/export_evidence.py --dest "$base/proof" --splits test replication > "$base/out.log"
python3.11 -S -m scripts.replay_trace --evidence "$base/proof" --html "$base/trace.html"
cmp results/delivery/StateLedger-Trace.html "$base/trace.html"
echo "$base"
.venv/bin/python -m pytest -q tests
```

## 结果

- `results/report-build/diagnostics-check.nNPe3Ys6/` 下八份原始诊断与 `results/final_analysis/` 重算文件全部逐字节相同。全套 114 项测试通过。
- 两组共 240 条干扰记录、1,531 个明确值来源、360 条抽样判分及 46 条政策间差异回答均可重放。重新选择全文读取的两种规则在两个集合共 20 项配对统计全部通过检查。新目录重建的 HTML 与原查看器相同。

## 踩坑记录

重放判决时，同一个问题有多种系统和多种最终回答。混排时必须严格保留原抽样排序和答案去重规则，才能与复核编号逐项相连。程序同时比较原始混排文件的内容哈希。

## 遗留问题与下一步

运行时间和 token 来自实际生成时的计量。重放可核对生成时保存的数值，但无法只凭文本复现耗时。外部任务仅分发复算所需的数值与标识。
