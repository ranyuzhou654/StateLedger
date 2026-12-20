# Step 98：重排研究首页并从复验证据生成对照图

- 日期：2026-12-20
- 对应计划：PROJECT_PROPOSAL.md §6.4、§7，研究成果展示与复现

## 目标

让第一次打开仓库的读者能从一个例子看懂研究问题，核对主实验与补充分析的区别，并能在无模型、无密钥的环境重放对话。

## 做了什么

- 重排 [README](../../README.md)。以旧工作经历为例解释版本记忆，将主结果、置信区间、复核成本和外部检验放在使用说明之前。保留双语报告、海报、讲义、代码导航和独立复现入口。
- 在 [docs/report/readme](../report/readme/) 放置本地矢量页眉与两张图的宽、窄版。第一张按干扰类型对齐同一条事实，第二张对比九种方法的正确率、旧值误用率和写入调用。
- [生成脚本](../../scripts/build_readme_figures.py) 只依赖标准库。沿用报告的证据校验与逐段计数，按 LF 保存 SVG。新增[图表测试](../../tests/test_readme_figures.py)，对照逐位置标记、比率、方法顺序和调用次数。

## 流程

原始运行见 `results/ledgerdial_replication/` 和 `results/final_analysis/replication.json`。使用第 94 步归档的 [逐次干扰记录](../report/evidence/replication-retention.csv)、[计数](../report/evidence/replication-counts.csv)与[配对统计](../report/evidence/replication-contrasts.csv)。在项目根目录执行以下命令。

```bash
python3.11 -S -m scripts.build_readme_figures
python3.11 -S -m scripts.build_readme_figures --check
python3.11 -S -m scripts.replay_trace --probe replication-19-p10 --through 13
python3.11 -S -m scripts.replay_trace --probe replication-19-p10 --through 14
python3.11 -S -m scripts.replay_trace --html results/readme-preview/explorer.html
make -C docs/report verify
.venv/bin/python -m pytest -q
```

把 README 两段 Python 代码按顺序放入同一个解释器，在临时目录验证新建与恢复数据库。以 Pandoc 的 GFM 模式渲染 README，用本地 Chrome 和 Playwright 检查 320、390、734、928 像素四种宽度，覆盖亮色和暗色。核对本地链接、图片、章节锚点、折叠内容及表格宽度。预览工具仅用于本机检查，不增加项目依赖。

## 结果

复验的 120 处干扰中，89 处事前两种方法都记对。按需复核与 B3 各保留 88 处和 16 处。全组 784 题分别答对 705 和 521 题，394 道风险题分别误用 8 和 74 次。补读结果单列为事后探索。

四份图表均可逐字节重建。示例依次定位到第 7 轮和第 14 轮的证据。重建查看器与第 97 步交付版相同。205 项测试、13 项离线核查通过，报告的 49 个图表与数据片段未变。

## 踩坑记录

原四列结果表在窄屏上把中文标签挤成竖排。将两种方法放在同一列，按基线到按需复核的顺序展示，保留差值和区间。窄屏图重新安排标签和数字。四个测试宽度均未出现整页或表格横向溢出。

## 遗留问题与下一步

本地预览使用 GFM 解析和模拟样式，GitHub 实际字体与间距可能不同。此步没有改动实验、已发布的报告或压缩包。后续若更换冻结证据，应一并重建图表并复核正文。
