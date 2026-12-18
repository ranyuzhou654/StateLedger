# Step 16：核对冻结历史并预先锁定复验方案

- 日期：2026-12-18
- 对应计划：PROJECT_PROPOSAL.md §5.1、§6.2–6.6，复验与研究边界

## 目标

在产生新预测前确定样本、比较、判分和报告规则。保留原始运行，让读者能判断早期试跑、读取器差异、数据校验告警和稀疏差异对结论的影响。

## 做了什么

- 检查 Step 12 与 Step 14 的先后关系。前者已对测试子集看过账本指标，后者改了读取器。原 60 段作为既有评测，单列扣除试跑子集后的结果。
- 新增一轮完全独立于模型开发的同分布复验，保留所有生成样本。已有结果可见，故此为项目内的事前分析约定，并无外部预注册。
- 固定上一阶段的实现、模型、提示和评测器。作为附加分析，将保存的结构化状态统一送入同一个读取器，直接比较规范值，并检查干扰发生前后状态变化。

## 流程

1. 基准代码取 `b8e0262`。用 `git diff 8c110a5..b8e0262 -- stateledger/ scripts/run_ledgerdial_batch.py scripts/eval_ledgerdial.py` 确认主实验代码一致。以整行 JSON 内容检查 `data/ledgerdial/test_sub18.jsonl` 在原测试集中的交集，交叉核对 `results/ledgerdial_test18/` 与 `results/ledgerdial_test/`。仅重新评估已有输出，不回改原测试成绩。
2. 新数据使用原生成器、原提示、连续 seed 4000–4059，轮换三种风格及结局。使用原配置的 Gemini 渲染及验证，保留修复后的告警。复验代码与数据命令如下。

```bash
.venv/bin/python scripts/gen_ledgerdial.py --split replication --n 60 --seed-base 4000 --styles direct,conversational,indirect --workers 2
.venv/bin/python -u scripts/run_ledgerdial_batch.py --data data/ledgerdial/replication.jsonl --out results/ledgerdial_replication --embed BAAI/bge-m3 --batch-size 30
.venv/bin/python -u scripts/eval_ledgerdial.py --data data/ledgerdial/replication.jsonl --run results/ledgerdial_replication --judge gemini-3.1-flash-lite --batch-size 24 --workers 1
```

3. 全部九种方法保持原温度、上下文设置、问句和判分口径。API 或设备故障可重试同一输入、降低并发、从缓存恢复。若复验无法使用同一模型和判分器，另行披露，禁止拼接异构分数。新实验直接使用已配置的免费生成与判分渠道及本地 MLX 推理。
4. RQ1 预定主比较为 Selective 相对 B3 的状态检查错误率（原 FIR 口径）和带 stale 列表的回答误用率（SMR），方向均为负。报告 Overall、CFA、PRO、来源和写入错误数、各基线、题型及风格。RQ2 同时报 Selective 对 Always 和 Never 的准确率差、纠正和破坏题数、非零差的对话数、写入调用和 token；以 Always 为参照的节约不推导出 Selective 最优。按对话整簇配对重采样 10,000 次，seed 0，百分位 95% 区间。稀疏比较加双侧配对随机化检查。未指定非劣界值，不作等效宣称。
5. 敏感性分析包括排除存在未解决告警的整段对话、剔除先前试跑部分、分析有效时间、读取器统一的结构化诊断以及外部结果重新计数。原 60 段和新 60 段不合并选优。外部 STALE 原有两基线与 LongMemEval 的开放适配器各自独立解释。

## 结果

试跑 18 段与原 60 段的 18 行逐字段相同，含 236 题。余下 42 段含 551 题。原数据中 6 段有 7 轮未解决告警。原测试 9 种方法各有 787 条判决。基线测试命令 `.venv/bin/python -m pytest -q tests` 通过 28 项。新运行在本步提交后开始，结果另记。

## 踩坑记录

本机临时 tokenizer 缓存清理后，首次收集 STALE 测试等待网络下载。从 tiktoken 指定的官方地址取得 o200k_base 并校验其内置 SHA-256 后恢复。网络连接使用本机已配置的系统代理。

## 遗留问题与下一步

执行新样本复验及统一读出实验，核查同一问题的不同证据来源，并将完整可复核结果写入学术报告。
