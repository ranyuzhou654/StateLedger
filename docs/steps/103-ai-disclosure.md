# Step 103：为英文精简论文补充学号与 AI 使用声明

- 日期：2026-12-24
- 对应计划：PROJECT_PROPOSAL.md §6，实验披露与论文定稿

## 目标

在第 102 步的英文论文中标明两位作者的学号，并在结论与参考文献之间说明 AI 的实际用途，保留 15 页排版。

## 做了什么

更新[英文 LaTeX 源码](../report/StateLedger-Paper.tex)与[论文 PDF](../report/StateLedger-Paper.pdf)。首页两列分别排作者与对应学号。末页新增不编号的 Declaration of AI Use，说明 Codex 对脚本、复核和论文写作的辅助，区分 Gemini 的生成与判分任务、Qwen 与 Phi 的评测范围，并声明作者责任。

## 流程

对照[问题改写检查](36-wording-materials.md)、[复验复核记录](41-replication-results.md)和[英文稿编排记录](102-english-paper.md)。在仓库根目录用 XeLaTeX 编译，使用 Poppler 检查成品。

```bash
cd docs/report
latexmk -xelatex -halt-on-error -interaction=nonstopmode StateLedger-Paper.tex
pdfinfo StateLedger-Paper.pdf
pdftotext -layout StateLedger-Paper.pdf -
```

使用 pdftoppm 将第 1、15 页渲染为 PNG 检查作者列、声明位置与参考文献。比对前一版和本版的逐页文本。

## 结果

两位作者与学号一一对应。声明在第 15 页的 Conclusion 后、References 前。全文仍为 15 页 A4，第 2–14 页文本、首页摘要及引言、末页结论与文献保持不变。无未解析引用、缺字或溢出警告。

## 踩坑记录

增加声明后，提取的文献末尾与页码之间少了一行空白。核对差异后，按忽略空白的方式比较文献文本。

## 遗留问题与下一步

本步仅修改英文精简版。成品及对应源码现含学号，公开发布时需留意个人信息。
