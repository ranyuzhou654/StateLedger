# Step 43：用四组交叉对照估计写入、读取和交互差异

- 日期：2026-12-18
- 对应计划：PROJECT_PROPOSAL.md §6.2、§6.4，拆分 M1 之后的写入与读取差异

## 目标

避免同时改变写入和读取却把全部差距归到其中一处。使用同一个 M1 的候选，对照直接执行版本操作的 Never 和逐候选重写版本列表的 Rewrite。每份账本都分别交给 M3 与通用读取器。另用 M3 重读 B3。

## 做了什么

- 复用九方法已有的两个组合，每组数据补三个读取运行。不重做写入。通用读取器只看六个版本字段。M3 包括证据筛选、语义解析以及相应的回答指令。B3 原始读取还会省掉已撤销的版本。
- 在 `scripts/analyze_ledgerdial.py` 中增加四格联合统计。设 a、b 分别是 Never 用 M3、通用读取时的正确率，c、d 是 Rewrite 的对应数值。写入差取 ((a−c)+(b−d))/2，读取差取 ((a−b)+(c−d))/2。交互差取 (a−c)−(b−d)。先按整段重采样，再算各格微平均。写入与读取的均值各有两项，其和等于 a−d。
- 边际均值和交互为看到原评测交叉结果后的探索分析。额外测试检查不等对话长度、分母错位和四格共用同一次重采样。原九方法的主要比较不变。

## 流程

```bash
for s in test replication; do
  .venv/bin/python scripts/cross_ledger_readers.py --run "results/ledgerdial_$s" --out "results/ledgerdial_${s}_cross" --batch-size 10
  .venv/bin/python scripts/eval_ledgerdial.py --data "data/ledgerdial/$s.jsonl" --run "results/ledgerdial_${s}_cross" --judge gemini-3.1-flash-lite --batch-size 24 --workers 1
  .venv/bin/python scripts/analyze_ledgerdial.py "$s" --cross
done
.venv/bin/pytest -q tests/test_final_analysis.py
```

沿用冻结的本地 Qwen 和同一判分缓存。取 `results/final_analysis/{test,replication}.json` 的 `all.crossed` 和 `all.paired`。所有区间用相同的 60 个对话簇、10,000 次抽样、seed 0。差值和区间单位为百分点。

## 结果

| 集合 | Never + M3 | Never + 通用 | Rewrite + M3 | Rewrite + 通用 | B3 + M3 | 原 B3 |
|---|---:|---:|---:|---:|---:|---:|
| A 共 787 题 | 710 | 651 | 585 | 527 | 586 | 516 |
| R 共 784 题 | 703 | 628 | 590 | 536 | 592 | 521 |

| 集合 | 规则执行相对重写 | M3 相对通用读取 | 交互差 |
|---|---|---|---|
| A | +15.82 [13.14, 18.57] | +7.43 [5.50, 9.33] | +0.13 [−3.01, 3.51] |
| R | +13.07 [10.84, 15.33] | +8.23 [6.27, 10.06] | +2.68 [−0.51, 5.82] |

单改 B3 的读取方式在 A 多答对 70 题、R 多答对 71 题。R 中同用 M3 后，Selective 仍比 B3 多答对 113 题，配对差 +14.41 [11.21, 17.47]。写入方式和读取方式在这两套具体实现上都影响结果。两个交互区间均跨零。14 项分析测试通过。

## 踩坑记录

A 曾对两种补充读法单独判分。完成第三种读法后用同一缓存按完整三方法口径输出。前两种 1,574 条回答逐字未变，因同文多次原判和缓存复用，正确判决改变 7 条、过期值标记改变 3 条。中途版本留在 `results/report-build/old-cross/`。九方法主运行没有覆盖。R 合查 12 方法时 9 组相同输入有不同判决。强制同文同判，Selective 减 B3 + M3 的正确数差在 110 到 114 之间。

## 遗留问题与下一步

M3 与通用提示使用不同的证据量和回答指令，无法据此单独分解两者。原始 B3 从原文自主决策。下一步固定操作集合和候选，检查额外提供话语类型是否足够。
