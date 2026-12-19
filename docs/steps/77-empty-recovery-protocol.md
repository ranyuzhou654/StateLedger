# Step 77：固定空候选补读的收益与风险检验

- 日期：2026-12-19
- 对应计划：PROJECT_PROPOSAL.md §4.5–4.6、§6.2–6.6，写入策略与失败原因

## 目标

第 39 步 R 的 100 个直接执行错误中 56 个没有候选。第 41 步 R 的 79 道问答错误中 59 道在来源轮未抽到用户的目标属性。复核已有候选很难触及这类问题。能否把额外的模型请求用在候选为空的消息上？如果只允许第一次写入，能否少漏一些事实而没有明显的误填代价？

这是查看原结果后提出的补充实验。A、R 及 Phi 的原始结果均已知。这里固定实现、顺序、比较对象与分析方式后再进行推理，不调整主分析，不宣称事先留出的新测试集。

## 做了什么

- `stateledger/recovery.py` 和 `prompts/sl_recover.txt` 实现补读。沿用 Never 的全部抽取、写入与问答流程，不复核已有候选。只有第一遍没有留下任何受跟踪属性的候选时才重读一次。新请求只看该轮用户消息，允许返回空对象或一个当下的个人事实。拒绝未知字段、非正向取值标记及不在原文中独立出现的值。匹配忽略大小写并保留原文。只要该用户的这一属性已有记录键，即使已经撤回或从未留下有效版本，也不允许补写。
- `stateledger/memory.py` 新增 `build_memory("stateledger_recover", ep)`。`scripts/run_recovery.py` 先用已有模型缓存取得第一遍提取结果，对照原 Never 逐版本验证。批量补读后再从公共接口逐轮执行，检查所有存储、回答和逻辑调用。不得使用金标选择要重读的消息。精确复现原文只约束取值，不能保证归属或含义正确。
- 先用 Qwen 跑 dev 检查程序，再顺序执行 A、R 的完整问答与 Phi 在 R 上的纯写入。保留全部失败与补读输出。新增请求上限 96 token，原抽取 512，问答 160，温度 0，批量 12，模型沿用第 41 和 71 步。两组问答都用原 Gemini 判分和相同回答的缓存。若判分额度不足，保留未判状态并单列写入结果，不替换判分器。
- 主对照为补读减 Never，另报相对 Selective 的结果。对每个模型单列 FIR 和金标为空时误填率，再列严格取值匹配、更新错误、初写和末轮，Qwen 另看答对与旧值误用。每个对话作为整体配对重采样 10,000 次，随机种子 0，95% 分位区间。检查补读接受、被拒内容、闲聊误填、按直接与间接表达分组。单列读写两侧逻辑调用和输入输出 token。补读次数取决于空抽取轮数，两策略的预算不强行对齐。

## 流程

提交这一步前运行以下离线检查。

```bash
.venv/bin/python -m pytest -q tests/test_recovery.py tests/test_memory.py
.venv/bin/python -m pytest -q
HF_HUB_OFFLINE=1 .venv/bin/python scripts/verify_memory.py
```

按第 58 步再分别检查 wheel 和可编辑安装。以下命令在本步提交后运行，要求持有主评测、Phi 的抽取缓存及模型。

```bash
for sample in dev test replication phi; do
  HF_HUB_OFFLINE=1 .venv/bin/python -u -m scripts.run_recovery "$sample"
  HF_HUB_OFFLINE=1 .venv/bin/python -u -m scripts.run_recovery "$sample" --replay
done
for sample in test replication; do
  .venv/bin/python scripts/eval_ledgerdial.py --data "data/ledgerdial/$sample.jsonl" --run "results/ledgerdial_${sample}_recovery" --judge gemini-3.1-flash-lite --batch-size 24 --workers 1 --check-cache
done
```

## 结果

完整离线测试 183 项通过。原九种方法的 14,139 条回答和账本、调用均与批量版本相符，见 `results/final_analysis/memory_parity.json`。两种安装均验证 29 个模块、18 份提示和 10 个方法选项。新策略尚未推理。

## 踩坑记录

“没抽到目标属性”与“整条消息没有候选”不是同一个条件。后者能在推理时判断。只对后者发出额外请求，在原语料的 A、R 中分别有 298 和 302 轮满足条件，见 `results/final_analysis/{test,replication}_gate.csv` 的 `k=0` 行。

## 遗留问题与下一步

对先前未出现的属性，普通活动和长期偏好可能难以区分。需要连同误填、旧值风险和用量一起报告。
