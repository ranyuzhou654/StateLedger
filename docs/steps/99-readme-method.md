# Step 99：用雇主变更解释研究方法与配对评测

- 日期：2026-12-20
- 对应计划：PROJECT_PROPOSAL.md §4–6，记忆更新与实验设计

## 目标

让读者从首页理解我们提出的方法、双时态的含义，以及怎样验证一条事实有没有被误改。

## 做了什么

在 [README](../../README.md) 区分 StateLedger 记忆方法和 LedgerDial 评测集。沿用旧雇主的案例说明候选抽取、按需复核和版本更新。用迟报解释有效时间与获知时间。补充参考时间线、分阶段核查与只改变最后一条用户消息的配对实验。

## 流程

对照 [记忆接口](../../stateledger/memory.py)、[版本规则](../../stateledger/ledger.py)、[历史查询](../../stateledger/history.py) 和[配对实验](83-continuation-results.md)。从第 94 步归档核对首页示例。

```bash
python3.11 -S - <<'PY'
from pathlib import Path
from stateledger.ledgerdial.explorer import load_trace
rows = load_trace(Path("docs/report/evidence/primary-trace.jsonl.xz"))
d = next(row for row in rows if row["id"] == "replication-01")
print(d["steps"][18]["candidates"])
print(d["records"]["job.employer"])
PY
.venv/bin/python -m pytest -q tests/test_ledger.py tests/test_history.py tests/test_contrasts.py tests/test_readme_figures.py
python3.11 -S -m scripts.build_readme_figures --check
```

沿用第 98 步的本地 GFM 预览，检查 320、390、734、928 像素四种宽度。

## 结果

第 18 轮候选为 2017 年的历史工作经历，当前版本仍为第 12 轮的 Cedar & Pine Studio。对应运行见 `results/ledgerdial_replication/`。12 项测试通过，四份图表与冻结证据一致，预览未检出横向溢出。

## 踩坑记录

回忆与迟报都可能提到过去的时间。首页分别用旧经历和延迟报告的换职说明两者对现职的不同影响。

## 遗留问题与下一步

本步只补充说明，未变更实验或评分。迟报示例假定生效日明确，快速上手保留了真实复验原文中日期仅为估计的限制。
