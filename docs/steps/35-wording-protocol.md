# Step 35：固定问法变化与真假前提的补充实验

- 日期：2026-12-18
- 对应计划：PROJECT_PROPOSAL.md §4.5、§6.2、§6.4，读取与问题表述泛化

## 目标

同一账本面对不同问法时，回答是否仍然正确？在原题所有前提均过时的情况下，读取器能不能同时认可正确前提？在新问法生成前先固定补充分析，不向主实验回填结果。

## 做了什么

- `stateledger/ledgerdial/wording.py` 从问题原文匹配唯一模板，保留日期或前提值。第三次向原生成模型请求每个模板四种问法，温度 0.70。每题优先选择此前两批及原题中未见的改写，若没有则使用与原问法不同的变体。对问题编号及固定前缀 `wording-v1|` 取 SHA-256 后按候选数取模。
- `scripts/run_wording.py` 固定复验 R 的 60 段和所有 784 题，复用三个原始写入结果。用原提示和原问句先重放 Selective、B3 和完整对话，验证生成文本与原记录一致。随后对新问句重新生成。用原判分器评分，由 `scripts/analyze_wording.py` 按原对话整簇配对计算正确率、CFA、SMR、PRO，报告相对原问法与新问法同题对照的差异。
- 另加一个补充读取器 `stateledger/assisted_read.py`，复用 Step 21 的组合规则。仅用固定 22 个原问句做 BGE-M3 索引，原日期及显式意图优先，补全属性或细化默认意图。用预测类别确定原模板并向账本读取。若识别到前提，优先匹配本属性各版本在问题中出现的唯一值。前提无法解析或出现多个匹配时保留未决状态。生成器看到改写后的真实问题和选定证据。控制器看不到题型、事件标签及标准值。
- 在原来 78 个过期前提请求之外，各造一个用正确当前值替换过期值的请求。正反两项均需判对才算成功。这一检查只看读取器返回的 SUPPORTED 或 OUTDATED，不用要求反驳的原评分提示给正确前提判分。

## 流程

```bash
.venv/bin/pytest -q tests/test_query_templates.py tests/test_wording.py
```

提交本步骤后再执行以下实验。首行只在没有生成文件时运行。生成器使用 `prompts/paraphrase_questions.txt`，仅输入问题模板和编号。原模板匹配与检索严格分开，检索仅使用真实问句。

```bash
.venv/bin/python scripts/run_wording.py generate
HF_HUB_OFFLINE=1 .venv/bin/python scripts/run_wording.py prepare
.venv/bin/python scripts/run_wording.py route
HF_HUB_OFFLINE=1 .venv/bin/python scripts/run_wording.py predict --batch-size 12
run=results/ledgerdial_wording
.venv/bin/python scripts/eval_ledgerdial.py --data "$run/wording.jsonl" --run "$run" --judge gemini-3.1-flash-lite --batch-size 24 --workers 1
.venv/bin/python scripts/analyze_wording.py
```

## 结果

使用已存在的第二批问句 `data/ledgerdial/query_variants_repeat.json` 做结构检查，22 类模板全部覆盖，原样本产生 784 项改写、78 组前提对照，程序校验除问题字符串之外逐字段相同。7 项针对性测试通过。第三批问题尚未生成，模型结果另记。

## 踩坑记录

补充读取器若只补全意图，无法抽取具体前提时仍可能把有效前提当作过期。原判分提示假设全部前提都过时，直接把肯定对照送入它会系统性错判。因此肯定对照独立做确定性前提判别，并保留未决和未识别情况作为失败。

## 遗留问题与下一步

报告重写前后的成绩及配对区间。新问法共享原合成对话及模板，按对话重采样只刻画给定这批问法时的对话波动。改写可能带来语义偏差，需要同时核查生成文本并披露疑点。
