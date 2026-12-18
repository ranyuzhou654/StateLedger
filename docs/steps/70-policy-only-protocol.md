# Step 70：固定只改写入说明的四操作对照并验证原样重放

- 日期：2026-12-19
- 对应计划：PROJECT_PROPOSAL.md §6.1–6.5，B3 的提示与实现差异

## 目标

原 B3 的提示定义了四个动作，但没有详述回忆、假设、他人事实、纠正、真实变化和不确定撤回应该如何处理。原对比同时改变指令信息、状态结构、写入执行和读取方式。第 56 步给出相同候选的四动作比较，仍依赖额外的 M1。这里检验更简单的办法能解释多少差距，即只改一段写入指令。

这是看过主实验后提出的补充问题。本步在生成新条件的任何预测前固定以下方案。保持第 16 步和第 62 步各自的原比较与原分母。

## 做了什么

- 新增 `prompts/b3_policy.txt`，逐字附加到 B3 原有系统消息后，间隔一个换行。SHA-256 为 `7c87bd4cbd19d56753594989345bac0168b605c22e7dc18142616f270d10fd0e`。保持四动作和原 JSON 格式。对当下无效的回忆、假设与他人陈述不改写。显式不存在用 NONE。纠正错误先删除再加新值，证据撤回只删除。无本项目实体示例、样本事件、额外模型或复核器。
- `scripts/run_policy_control.py` 只修改现有 B3 请求的系统字段，不改历史输入、解析、状态机、读取提示或解码上限。读取阶段没有额外指令。用原始 B3 请求重放全部 60 段，以验证封装不改变对照条件。
- `scripts/audit_policy.py` 从版本和逐题标签重算两模型的配对结果。对齐原始预测和判分。同一题若文本与任何原方法相同，三个标记均须一致。归档材料不含密钥或外部对话。

## 流程

R 的 60 段固定英文对话，1,056 轮。按第 62 步相同版本运行 Qwen3-4B 与 Phi-4-mini，四位量化，批量 12，温度 0，写入上限 384。以原始 B3、补充说明版 B3、原 Selective 为三组。同一骨干内对比，分别报告说明版减 B3、Selective 减说明版。每个模型以 FIR、MUR 为主要观察量，同时记录严格值、空槽误填、写入请求和 token。对每模型的 120 个干扰时点，仅当三种写入器此前都对时才计入共同损失比较。这个条件分母可能与主文中两方法的分母不同。

Qwen 同时用原 B3 读法回答全部 784 题，输出上限 160，保留相同 Gemini 评分和重复回答缓存。比较总体正确率、SMR，辅以 CFA、PRO、干扰误用率及逻辑读取成本。Phi 只写入，调用前移除问题。按段配对自助法 10,000 次、种子 0，区间取 2.5% 和 97.5% 分位数。额外检验均作探索性描述。

本步仅运行原条件。

```bash
HF_HUB_OFFLINE=1 .venv/bin/python -m scripts.run_policy_control reference
.venv/bin/python -m pytest -q
```

提交后按以下顺序生成新预测，再检查判分缓存与实际缺额。联网判分需去掉最后一行的 `--check-cache`，补充 `--min-interval 4.2`。

```bash
HF_HUB_OFFLINE=1 .venv/bin/python -u -m scripts.run_policy_control qwen
HF_HUB_OFFLINE=1 .venv/bin/python -u -m scripts.run_policy_control phi
.venv/bin/python scripts/eval_ledgerdial.py --run results/ledgerdial_replication_policy --data data/ledgerdial/replication.jsonl --judge gemini-3.1-flash-lite --batch-size 24 --workers 1 --check-cache
```

## 结果

从 `results/ledgerdial_replication/` 及原始推理缓存重放。60 份账本、784 个回答、账本评分和逻辑成本一致。用原 B3 替代说明版作零效应测试，重算 FIR 511/2,042、共同丢失 73/89、答对 521/784、误用 74/394。新增的提示隔离、共同分母和相同回答一致性测试通过。工作区共 161 项测试通过。本步没有产生说明版的预测或成绩。

## 踩坑记录

如果两对写入器分别选出干扰前答对的集合，损失率会使用不同分母。现改用三者共同集合。另一项限制是 B3 无法指定报告日期之前的生效日，额外指令也无法添加该接口。

## 遗留问题与下一步

新条件保持与原 B3 相同的每轮调用机制，但输入更长。指令效应包含说明本身及附加长度，不能单独归因于增加的某个句子。
