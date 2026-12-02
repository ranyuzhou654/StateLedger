# Step 13：拆分并交付 4 页 A4 竖版学术海报

- 日期：2026-12-02
- 对应计划：课程成果展示（普通 A4 办公打印与翻页汇报版）

## 目标

在不缩字、不糊图的前提下，将 A1 横版学术海报重新排版为标准多页 A4 竖版（`210mm × 297mm`）PDF，便于常规 A4 打印装订或逐页投屏展示。

## 做了什么

- 新增 [`scripts/build_poster_a4.py`](../../scripts/build_poster_a4.py)：直接复用 [`scripts/build_poster.py`](../../scripts/build_poster.py) 的矢量 SVG 图表构建函数与 `results/` JSON 产物，确保与 A1 版所有数据、置信区间与图表完全同源一致。
- 生成 [`docs/poster/stateledger_a4.html`](../poster/stateledger_a4.html) 与 4 页标准 A4 PDF [`docs/poster/stateledger_a4.pdf`](../poster/stateledger_a4.pdf)：
  - **Page 1**：封面抬头 + 3 枚实测 KPI + 问题定义与三类存在结局对比 + 系统架构图、状态机与四大设计支柱；
  - **Page 2**：LedgerDial v2 全 9 方法 95% CI 条形图、完整 10 列数据总表与配对 Bootstrap 统计收益分析；
  - **Page 3**：SMR vs. Wrong-Value 安全边界散点图 + 账本层 FIR/MUR 分组图 + `-DetExec` 消融发现 + 6 类细粒度诊断与延迟上报日期时间轴；
  - **Page 4**：RQ2 写入成本与 STALE 外部参照双联图 + 核心结论与诚实错误归因 + 18 段冻结测试子集跨风格泛化表 + 参考文献与本地证据索引。
- 使用 `pdftoppm` 对全部 4 页逐页栅格化视觉质检，修正初版 3 页拥挤截断与第 1 页底边距问题。

## 流程

```bash
.venv/bin/python scripts/build_poster_a4.py
'/Applications/Google Chrome.app/Contents/MacOS/Google Chrome' \
  --headless --disable-gpu --user-data-dir="$(mktemp -d)" \
  --no-pdf-header-footer \
  --print-to-pdf="$PWD/docs/poster/stateledger_a4.pdf" \
  "file://$PWD/docs/poster/stateledger_a4.html"
pdfinfo docs/poster/stateledger_a4.pdf
```

## 结果

- [`docs/poster/stateledger_a4.pdf`](../poster/stateledger_a4.pdf)：4 页标准 A4（`594.96 × 841.92 pts`，1.1 MB），全 4 页视觉审查通过，零裁剪、零重叠。

## 踩坑记录

- 初版尝试压进 3 页 A4 时，每页底部卡片出现约 15–25mm 截断；拆为 4 页并微调第 1 页间距后，4 页版面留白均衡且阅读体验极佳。

## 遗留问题与下一步

无。两版海报（单页 A1 横版与 4 页 A4 竖版）均已可直接打印与展示。
