# Step 09：核对项目证据并制作学术海报

- 日期：2026-12-02
- 对应计划：§6 实验汇报、课程成果展示

## 目标

交付可打印、可编辑的阶段性学术海报，并提供从研究问题、代码到数据、结果和下一步的中文导航。

## 做了什么

- 在 README 加入 [项目总览](../PROJECT_STATUS.md)，包含研究路径、已完成和待验证项目、逐题错误实例及一分钟讲解。
- 依据现有英文课程 proposal 的作者顺序，设计 A1 横版单页海报。左侧用宠物例子解释三种结局，右侧展示开发集配对实验和日期失败案例，下部列出 STALE 参照与后续验证。
- 输入为 Step 04 本地 judge 产物、Step 07 v2 对话、Step 08 新运行的预测与写入轨迹。实验数值为本地汇总。编辑数字后需随运行结果同步更新 HTML。

## 流程

仓库根目录运行以下命令。PDF 使用已安装的 Chrome 导出，Poppler 核验单页大小并栅格化检查。仅制作海报时使用这两项本地工具。

```bash
.venv/bin/python scripts/compare_stale_runs.py stale50_full_context stale50_cupmem
'/Applications/Google Chrome.app/Contents/MacOS/Google Chrome' --headless --disable-gpu --user-data-dir="$(mktemp -d)" --no-pdf-header-footer --print-to-pdf="$PWD/docs/poster/stateledger.pdf" "file://$PWD/docs/poster/stateledger.html"
pdfinfo docs/poster/stateledger.pdf
pdftoppm -scale-to 1280 -singlefile -png docs/poster/stateledger.pdf /tmp/stateledger-poster
pdftotext docs/poster/stateledger.pdf -
```

## 结果

[单页 A1 横版 PDF](../poster/stateledger.pdf) 和 [HTML 源文件](../poster/stateledger.html)。已查看整页栅格图，对照原始输出核验分母、置信区间、署名和失败案例日期。复现 LedgerDial 的命令见 [Step 08](08-ledgerdial-rule-diagnostic.md)。

## 踩坑记录

STALE 的总体表格和配对 bootstrap 对类型的加权方式不同，海报只展示六格宏平均。两个方法的 49 例比较与本项目的 20 段开发集是独立实验。

## 遗留问题与下一步

按项目总览中的验收顺序补独立测试和 LLM 对照。课程方未提供海报尺寸或语言模板，目前沿用英文、A1 横版。
