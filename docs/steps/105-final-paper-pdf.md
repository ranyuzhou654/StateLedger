# Step 105：重新编译并核对英文论文提交版

- 日期：2026-12-24
- 对应计划：PROJECT_PROPOSAL.md §6，论文定稿

## 目标

将第 104 步的英文文稿同步到原 PDF，核实正文及书签均已去掉 10.2，保持 15 页。

## 做了什么

使用第 104 步的[原始英文稿](../report/StateLedger-Paper.tex)重新生成[提交版 PDF](../report/StateLedger-Paper.pdf)。没有改动正文或实验结果。

## 流程

通过编辑器编译检查后，用 XeLaTeX 在原路径生成成品。

```bash
cd docs/report
latexmk -g -xelatex -interaction=nonstopmode -halt-on-error -file-line-error StateLedger-Paper.tex
pdfinfo StateLedger-Paper.pdf
pdffonts StateLedger-Paper.pdf
pdftotext -layout StateLedger-Paper.pdf -
```

使用 PyMuPDF 检查页面尺寸、书签和嵌入附件。用 Poppler 渲染全部页面，重点检查第 4、14、15 页。用 pdftotext 分页比对新旧版本。

## 结果

共 15 页 A4，全部字体嵌入，无内嵌附件。仅第 4 页和第 14 页的提取文本发生变化。正文和书签均已移除 10.2 及仓库提供说明。首页保留姓名与学号，末页依次为结论、AI 使用声明及参考文献。编译未报告缺字、未解析引用或排版溢出。

## 踩坑记录

无。

## 遗留问题与下一步

第 104 步记录的旧 PDF 同步问题已解决。未上传论文、数据或代码。
