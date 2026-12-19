# Step 57：核验外部判分复用并固定两种证据的交叉诊断

- 日期：2026-12-19
- 对应计划：PROJECT_PROPOSAL.md §5.2、§6.5、§6.6，外部验证

## 目标

区分不同证据提供的互补机会和模型同时看到两份证据后的实际效果。确保外部扩展不会悄悄改变已有 LongMemEval 答案的判分。

## 做了什么

- `scripts/analyze_transfer.py` 主实验核对各方法逐题结果、评测配置与旧基线的相同回答。相同问题、参考值和回答必须采用同一个二元标签。原始三种方法通过已验证的缓存复用。
- `scripts/verify_report.py` 按题把原话检索与开放账本划分为都对、只检索对、只账本对、都错四类。每类统计合并证据后及使用全部用户发言时的正确数。STALE 单位为样例和任务的组合。
- `scripts/build_report_data.py` 新增附录 D 对应交叉计数。分组仅作描述，模型不会根据判决选择证据。测试覆盖判分不一致、同样例多维度和重复编号。

## 流程

先用已有三种方法执行完整性检查，然后等五项扩展输入（混合、全部活动、全部版本、全部用户发言及未截断全文）全部生成并判分后按同样规则汇总。实际复算命令如下。

```bash
.venv/bin/python -m pytest -q tests
.venv/bin/python - <<'PY'
from scripts.analyze_transfer import RESULTS, check_lme_grades, load, mapped, lme_analysis
import json
folder = RESULTS / "longmemeval_ku"
d = load(folder / "summary.json")
records = {m: mapped(list(map(json.loads, (folder/f"judged_{m}.jsonl").read_text().splitlines())), "id") for m in d["methods"]}
same = {m:v for m,v in records.items() if m != "full_context"}
judge = dict(judge=d["judge"], n=78, ok={m:d["methods"][m]["ok"] for m in same})
print(len(records)*78 - check_lme_grades(records, same, judge, d["judge"]))
print(lme_analysis("replay")[0]["all"]["methods"])
PY
```

## 结果

`results/longmemeval_ku/judged_*.jsonl` 中 234 条判决对应 222 种不同的判分输入，多出的 12 条没有标签冲突。三方法重算仍为 52、64、37 题正确，与 `results/final_analysis/lme_replay.json` 一致。126 项测试通过。

## 踩坑记录

新任务会再次写出两个基线的判决副本，历史表引用原件。增加逐题核对，防止两份表的总数相同但个别标签被互换。对 STALE 若只按用户编号去重会合并三个不同任务。

## 遗留问题与下一步

在外部主实验全部判分后填入交叉表。分组可能很小，统计按两种方法已知结果分组后的样本数量，不作新的显著性结论。
