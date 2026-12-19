# Step 95：完成中英文研究报告与一页摘要

- 日期：2026-12-19
- 对应计划：PROJECT_PROPOSAL.md §6–7，研究总结与课程交付

## 目标

提供两份可独立阅读的学术报告和各一份摘要。明确主结果、事后分析、可推广范围和独立人工复核尚未完成的部分。报告的主要数值应能从保存的证据复算。

## 做了什么

在 `docs/report/` 编写双语正文、方法、结果、案例、可复现性说明、限制与文献。第 3–21 页为 19 节正文，第 22–37 页为附录 A–P。共享排版、表格和图表，设可点击目录、书签及返回链接。摘要保留九个主条件和适用边界。加入 Makefile 和基于 PyMuPDF 的印前检查，忽略临时 XDV 文件。

## 流程

使用 Python 3.11、XeLaTeX、latexmk 与 TeX Live 字体。在本地原始记录上执行第一行，无原始记录可用 `verify`。第四行还检查第 96 步的四个印刷文件。用 pdftoppm 栅格化双语全文，用拼版预览检查图表位置、段落间距和分页，逐一检查封面、主要结果、结论、附录 L–O 与一页摘要。

```bash
make -C docs/report verify-runs
make -C docs/report
.venv/bin/python -m pytest -q
make -C docs/report preflight
pdftoppm -scale-to 702 -png docs/report/StateLedger-Report-ZH.pdf results/report-build/report-zh
pdftoppm -scale-to 702 -png docs/report/StateLedger-Report.pdf results/report-build/report-en
```

## 结果

[中文报告](../report/StateLedger-Report-ZH.pdf)与[英文报告](../report/StateLedger-Report.pdf)各 38 页。[中文摘要](../report/StateLedger-Brief-ZH.pdf)和[英文摘要](../report/StateLedger-Brief.pdf)各 1 页。各报告 38 个书签，19 个外部链接地址。13 项离线复算和 204 项断网测试通过。最终日志没有溢出、缺字和未定义引用。核对纸张、字体嵌入、目录、主要数值所在页及中英文对应页小数。

复验 Selective 相对 B3 正确率差 +23.47 个百分点，活动错误率差 −12.34，旧值误用率差 −16.75。比较依据为 `results/final_analysis/replication.json` 与第 94 步的配对计数。B3-P、开放属性与补读结果分别见附录 L、M、N–O。

## 踩坑记录

原检查代码用浮点格式将 −7.335 写为 −7.33，表格按十进制四舍五入得到 −7.34。检查器改用相同的十进制规则，测试覆盖末位恰好为 5 的负值。证据不变。

## 遗留问题与下一步

两组使用同一个合成生成器。第二个骨干只评估写入。复算从固定对话、模型输出和判决出发。报告披露了自动判分和 AI 辅助复核，不把它们当成人工评议。
