# Step 24：固定同抽取器下的话语类别控制实验

- 日期：2026-12-18
- 对应计划：PROJECT_PROPOSAL.md §3.2、§6.1–6.2，语义类别消融

## 目标

单独考察当四操作写入器已经看到同一批候选时，额外提供候选的话语类别能改变多少结果。避免把原 B3 与完整系统之间的全部差距归给一个模块。

## 做了什么

新增 `scripts/run_operation_control.py`、`prompts/b3_candidate_note.txt` 和测试。两个条件均先从缓存读取冻结 M1 的候选，将相同的候选数组附在 B3 的原始用户文本、日期及当前记忆之后。共用原先的四操作接口、执行代码、通用回答器及一份候选说明。仅在预测前加一个候选字段，未改动主方法。

- `ops_values` 可见 entity、slot、value、old_value、polarity。
- `ops_types` 额外可见 M1 预测的 utterance_type。
- 两者都计 M1 和 B3 的写入成本。问题、标准答案、金标事件类别不参与该步骤。动作将改变后续记忆，故比较整条策略路径的净效应。

## 流程

```bash
.venv/bin/python scripts/run_operation_control.py dev --check
.venv/bin/python scripts/run_operation_control.py test --check
.venv/bin/python -m pytest -q tests
```

之后在两个评测集合分别执行以下命令。复验使用 replication 代替 test。每个集合独立报告两种条件的差值及 95% 对话聚类区间，重点对照 FIR 与 SMR，另报总体、操作错误和解析值。结果放入 `results/ledgerdial_<split>_operations/`。

```bash
HF_HUB_OFFLINE=1 .venv/bin/python scripts/run_operation_control.py test --batch-size 12
.venv/bin/python scripts/eval_ledgerdial.py --data data/ledgerdial/test.jsonl --run results/ledgerdial_test_operations --judge gemini-3.1-flash-lite --batch-size 24 --workers 1
.venv/bin/python scripts/analyze_ledgerdial.py test --operations
```

## 结果

预检查使用 `results/ledgerdial_dev/`、`results/ledgerdial_test/` 与对应本地缓存。原 B3 的 20 + 60 段版本记录与 268 + 787 个回答全部复现，能够取得 363 + 1,062 次 M1 请求的原输出。58 个测试通过。本步没有对新增的两种写入器计分。

## 踩坑记录

原基线只读用户文本和当前记忆，未使用 M1。直接给一个条件加上 M1 会同时改变可见属性、成本和语义。本对照让两者都获得候选值及相同的系统提示。

## 遗留问题与下一步

两个条件仍可从原文、实体和极性推断语义，所测为显式标签的增量价值。即使该效应很小，也不足以认定对确定性执行器而言话语类别没有价值。运行后与 Step 18 同一执行器抹除标签的诊断分开解释。
