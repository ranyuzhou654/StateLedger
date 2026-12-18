# Step 64：固定精确和含糊时间的配对输入与日历计算规则

- 日期：2026-12-19
- 对应计划：PROJECT_PROPOSAL.md §4.4、§6.2，有效时间与受控测试

## 目标

第 63 步发现，迟报事件的原文经常缺少日级信息。这项补充实验将当前值抽取与变更日期恢复分开。它针对已发现的问题设计。在生成任何新预测前，先固定输入、对照规则、判定和统计。

## 做了什么

- 设种子 5701，构造 60 组变更。居住城市和雇主各 30 组，每种属性三种直述句式各 10 组。假设旧值已于报告前 70 天正确写入。每组报告日期、旧值与新值固定。设 k 为 2 至 6，真实变更分为报告前 7k 和 7k+3 天两个版本。每个版本分别给出 ISO 日期、精确天数、大约 k 周前或最近。后两种问法下两种真实日期的模型输入完全相同。
- `scripts/run_calendar_trial.py` 只将轮次、报告日期和本轮英文发言交给原 M1。每个模型每种输入只抽取一次。无裁决、无问答、无外部判分。检查输入和提示的 SHA-256。模型使用与主实验相同的 Qwen3-4B 及第 62 步指定的 Phi-4-mini，四位量化、温度 0、上限 512 token。
- `stateledger/time_anchor.py` 增加可选的日期计算。只有单一变更候选及文本中唯一明确的日期或数值时间差时，才从原文读取日期或执行日历减法。其余候选保持不变。它只供明确单一变更的消息使用，冻结系统的默认行为不变。
- `scripts/audit_calendar_trial.py` 给相同候选分别执行原程序与上述处理，再以归一化相等核查当前值和完整变更。后者要求旧值关闭且新值生效，两个日期都与目标日相同，来源轮次也正确。新值必须是唯一活动版本。对两种信息不足的输入，任一固定预测至多命中成对日期中的一个，因此上界为 50%。按 60 个原始组整组配对抽样 10,000 次，种子 0。

## 流程

本步执行以下命令，检查输入结构、信息不足时的上界、歧义过滤和日历运算。

```bash
.venv/bin/python -m scripts.run_calendar_trial freeze > data/ledgerdial/calendar_manifest.json
.venv/bin/python -m pytest -q tests/test_calendar_trial.py
```

本步提交后，串行使用两个模型，保留全体候选和失败。

```bash
HF_HUB_OFFLINE=1 .venv/bin/python -m scripts.run_calendar_trial qwen --batch-size 12
HF_HUB_OFFLINE=1 .venv/bin/python -m scripts.run_calendar_trial phi --batch-size 12
python3.11 -S -m scripts.audit_calendar_trial --run results/calendar_trial
```

## 结果

已固定 480 条测试条件，对应每种模型 360 条唯一输入。输入指纹见 `data/ledgerdial/calendar_manifest.json`。3 项规则测试通过。尚未在这些消息上推理，测试中的自造候选不作为实验结果。

## 踩坑记录

第一次为测试提供与报告日相同的假定日期时，原执行器已能回退到明确的相对时间。改为同时检查该分支和模型给出错误的更早日期这两个分支。未修改原算法或输入。

## 遗留问题与下一步

检验两个模型在相同消息下的日期和当前值识别情况。这项检查有已知旧值且使用固定直述句式，不能代表多事件、相互矛盾或含有多个时间表达的自然消息。
