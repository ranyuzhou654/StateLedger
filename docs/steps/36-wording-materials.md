# Step 36：生成并复核第三批问法

- 日期：2026-12-18
- 对应计划：PROJECT_PROPOSAL.md §4.5、§6.4，问题改写与语义敏感性

## 目标

按 Step 35 生成新问题，并在查看新预测成绩前标记可能改变题意的表达。主分析保留全部问题，同时提供较保守的子集。

## 做了什么

提交第三批问法 `data/ledgerdial/query_variants_challenge.json`。由 Codex 检查全部 88 个字符串，记录可能使时间、范围、属性粒度或语法发生变化的模板与变体序号（从 0 开始）。`docs/report/evidence/wording-review.csv` 逐一给出保留意见。`scripts/analyze_wording.py` 另计仅保留无上述疑点问法的结果。新测试冻结原始问法散列和分配结果。

## 流程

```bash
.venv/bin/python scripts/run_wording.py generate
HF_HUB_OFFLINE=1 OMP_NUM_THREADS=2 .venv/bin/python scripts/run_wording.py prepare
.venv/bin/python scripts/run_wording.py route
.venv/bin/pytest -q tests/test_query_templates.py tests/test_wording.py
```

本机运行第二条时按 Step 21 的方式把 BGE-M3 放在 CPU 上，避免与仍在运行的主实验争用 GPU。模型不变。问法生成后不重复请求。路由检查已经排队执行，筛查文本时只读取问题、引用次数和输入配置，尚未查看路由成绩或生成新的回答。

## 结果

`results/final_analysis/query_generation_challenge.json`、`results/ledgerdial_wording/{forms.jsonl,wording.jsonl,supported.jsonl,routing.json}`。第三批中有 70 个此前未出现的问法，按题号固定分配后实际用到 69 个。784 题全都换用了新表述，正反前提有 78 组。标记 22 种可能有疑点的问法，实际用到 21 种、290 题。保守子集为 60 段中的 494 题。8 项针对性测试通过。

- 模板 SHA-256 为 `a5465dd2e877791966bcae23cc3d168b5daf32d27556057ad74d74c76fd6ea8d`。
- 复验改写输入 SHA-256 为 `15f554b28f66bd76a707e914cc9000431ced996a4ad66dc379245e35cc399cea`。

## 踩坑记录

询问某日的一次会议和询问截至某日的周期安排，可能有不同的正确答案。其他疑点包括将雇主问成工作地点、过敏史问成诊断史、宠物身份问成种类，以及城市问题的粒度。疑点并不必然代表错题。筛选改变各题型比例，子集仅用于敏感性分析。

## 遗留问题与下一步

对照新问法和原问法的生成结果，单列正反前提识别率。此次改写检查是辅助 AI 复核，仍需独立人工验证。
