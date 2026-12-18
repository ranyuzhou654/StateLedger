# Step 26：固定成对续写与三种存在结局的对照

- 日期：2026-12-18
- 对应计划：PROJECT_PROPOSAL.md §5.1、§6.2，同一属性改变与不改变的对照

## 目标

原生成器将干扰与更新放在不同属性上，容易混入属性难度和已有记忆差异。另做一项固定同一问题与同一上下文、仅改变最后一条用户陈述的诊断，评价同一方法能否在不同语义下都答对。该诊断在原 A 结果可见后设计，沿用 R 的前文，单独报告。

## 做了什么

- `stateledger/ledgerdial/contrast.py` 沿用 R 的全部 60 段前文。在每段的历史话语和假设或他人话语处各分叉一次，另在宠物或过敏结局处分叉一次。保留此前的双方文本、日期和最后一轮日期。最后一条用户消息用新的显式模板替换，末条助手回应两边相同。其后的原对话一概不可见。
- 由 `gold.track` 重新计算完整金标。每个普通对照有两个分支，同一话题和目标值，一个保持、一个改变。存在题的三个分支各问“现在”和“曾经”。结束对应“无、曾有”，纠错对应“无、从未”，撤回对应“两问均未知”。补充撤回后的曾经题。
- `scripts/build_contrasts.py` 生成输入，`scripts/analyze_contrasts.py` 检查逐条判决，按照来源对话分组。把复用的配对估计移到 `stateledger/paired_stats.py`。测试逐组检查前文、问题、干扰值和金标。

## 流程

```bash
.venv/bin/python scripts/build_contrasts.py
.venv/bin/python -m pytest -q tests
```

计划运行如下。以两分支均答对及三分支六问均答对为主要观察，另列各分支、当前题与曾经题。对照为 Selective、Never、B3 和完整短对话。按 60 段来源对话整簇配对抽样，10,000 次，seed 0。只使用评分脚本的逐题判决，不使用其按分支独立抽样的区间。

```bash
run=results/ledgerdial_contrast
HF_HUB_OFFLINE=1 .venv/bin/python scripts/run_ledgerdial_batch.py --data "$run/contrast.jsonl" --out "$run" --methods stateledger_never,stateledger,llm_free,full_context --embed BAAI/bge-m3 --batch-size 12
.venv/bin/python scripts/eval_ledgerdial.py --data "$run/contrast.jsonl" --run "$run" --judge gemini-3.1-flash-lite --batch-size 24 --workers 1
.venv/bin/python scripts/analyze_contrasts.py
```

## 结果

见 `results/ledgerdial_contrast/design.json`。共 120 组双分支，其中历史 60、假设 41、他人 19。另有 60 组三分支。420 段分支共 600 题，2 至 20 轮，包含 127 种末轮句子，与三批原数据逐字相同的末轮句子为 0。输入 SHA-256 为 `e7af33af74f684319fbeec3cd30e5015932b7a9ed86612c3c382e3b48a98c193`。测试通过 61 项。此步只核验实验材料。

## 踩坑记录

部分对话同时有宠物和过敏两类事实。筛选时排除仅为重申的另一类事实，确保每个来源恰有一组三分支。

## 遗留问题与下一步

新句子使用少量显式模板，并未检验多种隐含说法。相同前文、模板和问题均导致相关性。配对区间只估计前文抽样波动，不能代表模板抽样或全新用户群体的波动。
