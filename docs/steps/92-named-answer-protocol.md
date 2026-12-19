# Step 92：单列双属性补读的问答验证方案

- 日期：2026-12-19
- 对应计划：PROJECT_PROPOSAL.md §6.2，第 78 步写入限制的独立事后扩展

## 目标

第 78 步只比较写入。第 91 步显示不限制属性的补读提升了问答正确率，也增加了误用。在知道这些结果后，补做一次独立的问答运行，核查只允许补写居住城市和雇主时的取舍。原主实验、写入条件与前一项结论均保留。

## 做了什么

`scripts/run_named_answers.py` 对每段重新建立 `stateledger_recover_names` 实例。只传入时间、轮次、当轮原话，最后单独调用 `answer_all`。记录真实发送给缓存的完整模型输入指纹、回答、两侧调用、token 和最终版本指纹。用独立时间快照重新生成每个查询输入。禁止客户端网络回退，不查看其他方法的预测决定答什么。

## 流程

首次预测前运行 `.venv/bin/python -m pytest -q tests/test_named_answers.py`。按以下流程分开运行两组。Phi 仍只测写入。

```bash
for tag in test replication; do
  HF_HUB_OFFLINE=1 .venv/bin/python -m scripts.run_named_answers "$tag"
  HF_HUB_OFFLINE=1 .venv/bin/python -m scripts.run_named_answers "$tag" --replay
  .venv/bin/python scripts/eval_ledgerdial.py --data "data/ledgerdial/$tag.jsonl" --run "results/ledgerdial_${tag}_named_answers" --judge gemini-3.1-flash-lite --batch-size 24 --workers 1 --min-interval 4.2 --match-primary
done
```

保留第 82 步同题同文原判及原有输入缓存。若有全新的模型请求，先记录缺口，不拼接已知答案。按原方法逐题计数并按整段对话配对，10,000 次、种子 0。比较 Never、Selective 和未限制的 Retry。报告正确、当前事实、旧值误用及补充写入错误，分开列出和 Retry 比较有多少答案或输入真正改变。

## 结果

本步未执行模型查询或查看双属性问答结果。1 项离线测试通过。输入指纹随真实问句改变，参考值与题型标签变化不影响调用。

## 踩坑记录

利用另两种方法的分项分数推断受限方法正确率，会忽略历史依赖和生成器实际收到的材料。因此对全部对话重新执行公开方法，缓存复用以模型、参数和输入消息完全一致为条件。

## 遗留问题与下一步

属性限制来自开发组，问答检验是在 A、R 的基线和不限属性补读成绩可见后新增。即使全部请求命中缓存，也只能说明该组合在原运行环境下的表现，不能视为独立新样本。
