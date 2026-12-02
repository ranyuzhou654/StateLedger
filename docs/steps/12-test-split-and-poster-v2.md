# Step 12：生成 60 段独立测试集、抽样泛化验证与高审美 A1 学术海报

- 日期：2026-12-02
- 对应计划：PROJECT_PROPOSAL.md §5.1 独立测试集与课程成果展示

## 目标

1. 按 Step 10 修复后的 3×3 平衡交叉设计，生成并双层校验 60 段独立测试对话 `data/ledgerdial/test.jsonl`（含未见 `indirect` 表述风格），并在冻结代码后抽样验证 StateLedger 跨风格泛化与 M4 按需裁决对未见隐式表达的增益。
2. 基于 Step 11 完整 9 方法受控实验、Step 04 STALE 外部参照与独立测试集泛化结果，程序化构建并视觉质检新版高审美 A1 横版学术海报。

## 做了什么

- **60 段独立测试集** [`data/ledgerdial/test.jsonl`](../../data/ledgerdial/test.jsonl) 与 3×3 严格平衡 18 段抽样子集 [`data/ledgerdial/test_sub18.jsonl`](../../data/ledgerdial/test_sub18.jsonl)：
  - 使用 `gemini-3.1-flash-lite`（seed 3000–3059）渲染并双层校验 60 段对话、1,062 轮、787 道测试题。
  - 修复后仅 **7 / 1,062 轮** 未完全通过校验（**99.34% 校验通过率**）；3 种风格 × 3 种存在结局的 9 个交叉格每格严格 6–7 段。
  - 在完全冻结代码的前提下，对 18 段平衡测试子集（6 `direct` + 6 `conversational` + 6 未见 `indirect`）运行 `stateledger_never` 与 `stateledger`，检验账本层泛化与按需裁决收益。
- **程序化高审美 A1 学术海报** [`scripts/build_poster.py`](../../scripts/build_poster.py) → [`docs/poster/stateledger.html`](../poster/stateledger.html)、[`docs/poster/stateledger.pdf`](../poster/stateledger.pdf)、[`docs/poster/stateledger.png`](../poster/stateledger.png)：
  - 全量指标、95% CI 误差棒、配对差与账本统计均直接从 `results/ledgerdial_dev/eval_summary.json`、`results/ledgerdial_test18/` 与 `results/stale50_*` 程序化渲染，杜绝手填错数。
  - 采用三栏瑞士编辑网格（841mm × 594mm A1 横版），手绘定制 6 组矢量 SVG 图表：写/读双路径架构图、四态事实生命周期状态机、9 方法总准确率与 95% CI 条形图、SMR vs. Wrong-Value 安全边界散点图、账本层 FIR/Distractor FIR/MUR 分组柱状图、6 类细粒度诊断柱状图以及 RQ2 成本与 STALE 外部对照双联图。
  - 通过 Chrome Headless 导出单页 A1 印刷 PDF，并使用 `pdftoppm` 2400px 栅格化完成两轮逐块视觉审查与文字/数字核验。
- 更新总览导航 [`docs/PROJECT_STATUS.md`](../PROJECT_STATUS.md)。

## 流程

```bash
.venv/bin/python scripts/gen_ledgerdial.py \
  --split test --n 60 --seed-base 3000 \
  --styles direct,conversational,indirect --workers 2

.venv/bin/python scripts/build_poster.py
'/Applications/Google Chrome.app/Contents/MacOS/Google Chrome' \
  --headless --disable-gpu --user-data-dir="$(mktemp -d)" \
  --no-pdf-header-footer \
  --print-to-pdf="$PWD/docs/poster/stateledger.pdf" \
  "file://$PWD/docs/poster/stateledger.html"
pdfinfo docs/poster/stateledger.pdf
pdftoppm -scale-to 2400 -singlefile -png docs/poster/stateledger.pdf docs/poster/stateledger
```

## 结果

1. **60 段独立测试集校验**：60 段对话、1,062 轮、787 题，3×3 平衡分布（每格 6–7 段），99.34% 轮次通过双层校验。
2. **冻结实现在 18 段平衡测试子集上的账本层泛化**（`results/ledgerdial_test18/traces_stateledger*.jsonl`）：
   - `direct`：FIR 2.9%、MUR 0.0%、**Transition Acc 100.0%**
   - `conversational`：FIR 11.8%、MUR 0.0%、**Transition Acc 100.0%**
   - 未见 `indirect`：`stateledger_never` Transition Acc 81.5%（MUR 18.5%）→ **`stateledger` 按需裁决（21/228 = 9.2% 触发）提升至 85.2%（MUR 14.8%）**。
3. **学术海报产物**：单页标准 A1 横版 PDF（`2383.92 × 1684.08 pts`，1.2 MB）与高清 PNG 预览图，所有数字可追溯至仓库 `results/` JSON 产物。

## 踩坑记录

- 第一轮海报视觉审查发现 4 处细节问题：状态机红色箭头文字跨线、安全边界散点图中间标签重叠、RQ2 左面板小标题右端截断、延迟上报文案误写为 6/6（实测 judge 判决为 5/6）。第二轮已全部逐项修正并重新栅格化验收。

## 遗留问题与下一步

- 完整 60 段 `test.jsonl` 787 题的 9 方法全量推理与统一 Judge 判分（代码和数据均已冻结就绪，可直接运行 `scripts/run_ledgerdial_batch.py --data data/ledgerdial/test.jsonl --out results/ledgerdial_test`）；
- 修复 `ever_after_negation` 读取器上下文过滤并跑 LongMemEval knowledge-update 外部泛化检查。
