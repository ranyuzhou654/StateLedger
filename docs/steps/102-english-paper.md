# Step 102：编排 15 页英文论文并独立撰写相关工作

- 日期：2026-12-24
- 对应计划：PROJECT_PROPOSAL.md §2、§4–6，相关工作、方法与实验报告

## 目标

以第 101 步的中文稿为底稿，保留主要证据与黑白单栏排版，在引言后增加独立的 Related Work，并交付可单独编译的英文论文。

## 做了什么

- 新增 [英文论文](../report/StateLedger-Paper.pdf) 和 [XeLaTeX 单文件源码](../report/StateLedger-Paper.tex)，保留作者、原始分析、三线表、TikZ 图与内嵌文献。更新项目首页和报告指南。
- 对照 [Mem0](https://arxiv.org/abs/2504.19413)、[Zep](https://arxiv.org/abs/2501.13956)、[LongMemEval](https://arxiv.org/abs/2410.10813) 与 [STALE](https://arxiv.org/abs/2605.06527)，在第 2 节分别讨论记忆更新机制和评测方法，说明逐轮跟踪与配对续写的作用。
- 保留主比较和补充分析的界限，分别解释回答正确率、活动事实错误、过期误用与调用成本。未重跑模型，未改动中文稿。

## 流程

使用 TinyTeX 2026、Libertinus、TikZ 与 Poppler。在项目根目录核查第 101 步所用实验记录并编译。

```bash
make -C docs/report verify-runs
.venv/bin/python -m pytest -q
cd docs/report
latexmk -xelatex -halt-on-error -interaction=nonstopmode StateLedger-Paper.tex
pdfinfo StateLedger-Paper.pdf
pdffonts StateLedger-Paper.pdf
mkdir -p ../../tmp/pdfs/en
pdftoppm -scale-to 810 -png StateLedger-Paper.pdf ../../tmp/pdfs/en/p
```

另复制英文 .tex 到空目录独立编译。用 pdftotext -layout 抽取两份英文成品文本，使用 cmp 比较。逐页检查图文位置和编号。对照中英文源码，按顺序比较每个 tabdata 环境的数值、equation 环境内容、正文小数的出现次数和文献链接。图 1 的月份改用英文缩写，图 2 调整了分支文字位置，图 3 的点估计和区间保持一致。

## 结果

英文版共 15 页 A4，含 3 幅图、11 张表、3 个编号公式与 10 项文献。第 2 页为相关工作及方法开篇，第 6–7 页是主结果，第 15 页是结论与参考文献。各表数值、公式、正文小数与文献链接核对通过。独立编译所得文本一致，字体均嵌入，渲染为灰度。原始实验记录核查通过，205 项测试通过。

## 踩坑记录

英文稿按中文字号直接排版时参考文献溢出至第 17 页。英文版改用 11 pt 正文、1.20 倍行距，保留原纸张、页边距和字体风格。缩短重复表述，调整浮动表格和段落位置，避免分页拆散结论。

## 遗留问题与下一步

英文稿新增相关工作后，方法及后续章节编号比中文稿多一。图号、表号与公式编号保持对应。更新实验数据时需同步两份独立源码。
