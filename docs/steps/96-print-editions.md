# Step 96：制作双语 A1 学术海报与四页 A4 讲义

- 日期：2026-12-19
- 对应计划：PROJECT_PROPOSAL.md §7，课程海报和现场交流

## 目标

把海报更新为预先锁定复验的结果，展示可解释的研究问题、时间线、对照、区间和适用边界，并提供可用常规打印机印制的版本。

## 做了什么

更新 `scripts/build_poster.py` 和 `scripts/build_poster_a4.py`，两种语言、两种纸张共用证据和印刷样式。新增 `scripts/render_poster.cjs`，等待字体加载，检查表格、图形、段落、分栏和页脚边界后再打印。文字可选，主要图表使用 SVG。A4 第 3 页展开九种方法与额外裁决的成本。

## 流程

使用与报告一致的 `docs/report/evidence/`，按第 94 步核对。浏览器使用本地 Chrome，Node 需能加载 Playwright。由 Poppler 查看页数与纸张并渲染两张 A1 和八张 A4 页面。

```bash
python3.11 -S scripts/build_poster.py
python3.11 -S scripts/build_poster_a4.py
node scripts/render_poster.cjs
make -C docs/report preflight
for f in stateledger stateledger_zh stateledger_a4 stateledger_a4_zh; do
  pdfinfo "docs/poster/$f.pdf"
  pdftoppm -scale-to 1140 -png "docs/poster/$f.pdf" "results/report-build/view-$f"
done
```

## 结果

[中文 A1](../poster/stateledger_zh.pdf)与[英文 A1](../poster/stateledger.pdf)各 1 页，841 × 594 毫米横版。[中文 A4](../poster/stateledger_a4_zh.pdf)与[英文 A4](../poster/stateledger_a4.pdf)各 4 页，210 × 297 毫米竖版。每个文件含四个文献链接。本地浏览器未检出越界，A1 三栏到页脚均为 45 CSS 像素，A4 各页为 30 至 34 像素。英文 PNG 用于快速预览。

核心图按 `results/final_analysis/replication.json` 以及第 94 步的事件记录区分两种口径。120 处干扰前后的正确数为 92→91、111→25。只保留两种方法事前都对的 89 处，两者丢失 1 处和 73 处。

## 踩坑记录

把 A1 缩到普通纸会显著缩小正文。A4 按方法、结果、裁决与迁移拆页。打印用 PDF，换平台重建 HTML 时应重新运行印前检查。

## 遗留问题与下一步

海报强调已约定的问答和写入结论。补读新条件、日期精度等扩展保留在研究报告中。尺寸、字形和布局在文件中核对，无实体试印。
