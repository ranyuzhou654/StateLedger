# Step 101：将中文报告精编成 15 页黑白论文

- 日期：2026-12-24
- 对应计划：PROJECT_PROPOSAL.md §4–6，方法、实验与学术报告

## 目标

在保留完整报告的同时，提供一份约 15 页、适合黑白打印并能独立编译的中文论文。

## 做了什么

- 新增 [论文 PDF](../report/StateLedger-Paper-ZH.pdf) 与 [单文件 LaTeX 源码](../report/StateLedger-Paper-ZH.tex)。将标题、作者、摘要和引言放在首页，取消单独的目录与附录。
- 围绕事实版本、配对评测、错误来源、复核成本和开放属性检验整合原报告。保留强化提示基线、模型差异、补读误填和自动评分局限。表格按原报告的 [统计输出](../report/generated/) 摘编。
- 用 TikZ 绘制迟报时间线、系统流程与按题型分解的配对区间图。点形和线型区分不同条件。更新项目首页与报告指南的入口。

## 流程

在仓库根目录复核存档和原始运行，检查第 94 步的逐题轨迹及对应结果。主要数字取自复验 R，原评测 A 单列。详见[复验约定](16-replication-protocol.md)与[取证指南](../report/README.md)。

```bash
make -C docs/report verify-runs
.venv/bin/python -m pytest -q
cd docs/report
latexmk -xelatex -halt-on-error -interaction=nonstopmode StateLedger-Paper-ZH.tex
pdfinfo StateLedger-Paper-ZH.pdf
pdffonts StateLedger-Paper-ZH.pdf
pdftotext -layout StateLedger-Paper-ZH.pdf -
mkdir -p ../../tmp/pdfs/sl
pdftoppm -scale-to 805 -png StateLedger-Paper-ZH.pdf ../../tmp/pdfs/sl/p
```

另在空目录中只放入该文件的 .tex 源码，执行相同的编译命令，比较两份 PDF 的文本和页数。以 Poppler 渲染逐页检查标题、图表、公式、页码与文献，检查 RGB 三通道一致。用现有统计表和原报告核对正文、主比较分子分母、区间和外部任务的计分单位。

## 结果

论文共 15 页 A4，含 3 幅矢量图、11 张表和 10 条文献。独立编译的页数和抽取文本一致，字体全部嵌入。未发现缺字、溢出或未解析引用。原始运行核验通过，205 项测试通过。未新增推理或重新判分。

## 踩坑记录

原来的 TeX Live 2024 已不在本机路径下。本次在用户缓存目录使用独立 TinyTeX 2026，补入 TeX Live 2024 归档中的 Fandol 字体。正文采用 Fandol 宋体和 Libertinus，源码为仅安装 Yinshui 的环境提供字体回退。调整浮动体后，按题型的比较图和解读同页显示，结论完整保留在末页。

## 遗留问题与下一步

源码的图表数值为本次证据快照。更新实验后须根据统计输出重新核对。不同字体或 TeX 版本可能改变分页。两份 38 页报告和原有交付压缩包均未改动。
