# Step 28：从问题回溯原话、候选、版本和回答

- 日期：2026-12-18
- 对应计划：PROJECT_PROPOSAL.md §6.6、第 9 周，案例与过程可视化

## 目标

让读者选中任一道 LedgerDial 问题，立即看到标准答案、依据、错误与方法差异。关闭网络、没有模型和密钥的环境也应能查看。所有引用和模型回答必须能够回溯到实际实验。

## 做了什么

- 新增 `scripts/export_trace.py` 和 `docs/report/trace-template.html`。生成单一中英双语 HTML，支持数据集、风格、题型、回读、错题与 B3 分歧的筛选，支持关键词、左右方向键和 URL 片段定位。
- 离线重放 M1 候选、M4 原始判断和回答，校验最终账本与逐题答案。另行检查回读策略的实际路径和判决一致性。只在分析后把参考标签加入页面。保留九种主方法的原始答案和判分，明示自动告警和补充文本复核的疑点。
- 不读取外部基准原文。页面没有外部脚本、字体和请求。转义嵌入 JSON 中的标签字符，加入 `tests/test_trace.py`。

## 流程

需先执行 Step 19 回读评估及 Step 27 文本复核。在只有原评测判分时运行以下命令。

```bash
.venv/bin/python scripts/export_trace.py --splits test --out results/report-build/trace.html
.venv/bin/python -m pytest -q tests
```

两批判分齐备后执行 `.venv/bin/python scripts/export_trace.py`，默认保存到 `results/delivery/StateLedger-Trace.html`。可直接双击打开，检索 `test-00-p4`、`test-00-p13`。也可在文件名后附加 `?lang=en#test-00-p4` 切换英语并直接打开指定问题。

## 结果

`results/report-build/trace.html` 显示 A 的 60 段、787 题。使用本地 Chrome 在 1,400 × 1,040 和 390 × 844 视口检查筛选、搜索、空结果、重置、语言切换、键盘导航、折叠原始字段和窄屏列表。答错筛选为 79 题，切换完整对话的筛选为 31 题。没有额外网络请求、页面脚本异常或横向溢出。截图在 `results/report-build/viewer-{full,mobile}.png`。64 项 pytest 测试通过。

## 踩坑记录

答错不一定表示模型违背了原话。第一例的变更生效日来自时间线，但原话未给出具体日期。因此将参考事件与实际可见的模型输入分开显示。无来源的回答保留空引用。

## 遗留问题与下一步

复验完成后重新导出合并版并再测。页面是已有结果的离线检查工具，无法进行新的模型推理。
