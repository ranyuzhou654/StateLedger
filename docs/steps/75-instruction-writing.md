# Step 75：两款模型对同一段写入说明的反应相反

- 日期：2026-12-19
- 对应计划：PROJECT_PROPOSAL.md §6.3–6.6，第 70 步的四操作提示对照与错误分解

## 目标

对复验 R 的同一批发言，只修改原四操作基线 B3 的写入说明，观察两款模型对保留事实和写入新事实的取舍。状态评分无需等待远端问答判分。

## 做了什么

- 按 `70e8b8e` 固定的方案完成 Qwen 和 Phi 的推理。B3-P 表示增加操作说明的 B3。输入对话、四种操作、解析、解码和读取均与各自对照相同。复用第 41、71 步的 B3、Selective 原轨迹。三种写入器均在干扰前记对的样本才纳入共同丢失比较。
- 看到模型方向不一致后，追加两项事后分析。按第 55 步，把 2,042 个检查点中的错误分为版本初写时已经错、起先正确后来错两部分。再按 60 个对话同时抽取两个模型的结果，估计两种指令效果的差值。所有差值同用种子 0、10,000 次对话整簇配对抽样、95% 分位区间。
- `scripts/audit_lifetimes.py` 支持对第三种写入记录应用原版本定义。`scripts/audit_policy.py --writes-only` 从原始记录核对写入、用量和分解，不读取任何答案判分。后续完整审计复用同一统计程序。

## 流程

```bash
HF_HUB_OFFLINE=1 .venv/bin/python -u -m scripts.run_policy_control qwen
HF_HUB_OFFLINE=1 .venv/bin/python -u -m scripts.run_policy_control phi
.venv/bin/python scripts/eval_ledgerdial.py --run results/ledgerdial_replication_policy --data data/ledgerdial/replication.jsonl --judge gemini-3.1-flash-lite --batch-size 24 --workers 1 --check-cache
python3.11 -S -m scripts.audit_policy --writes-only
.venv/bin/python -m pytest -q tests/test_policy_control.py tests/test_lifetimes.py
```

两种模型均为本地四位量化，温度 0，批量 12，写入上限 384。数据和说明散列与第 70 步相同。每款模型 60 段，1,056 轮，665 个应写入的版本。

## 结果

原始来源为 `results/ledgerdial_replication_policy/`、`results/ledgerdial_policy_phi/` 的配置、轨迹与用量。统计见 `results/final_analysis/policy_writes.json`。6 项相关测试通过。

| 模型与口径 | B3 | B3-P | Selective |
|---|---:|---:|---:|
| Qwen 活动错误 / 2,042 | 511 | 384 | 259 |
| Qwen 应更新但错 / 239 | 79 | 76 | 31 |
| Qwen 干扰后丢失 / 82 | 68 | 14 | 1 |
| Qwen 初写错误 / 665 | 57 | 88 | 70 |
| Qwen 终点错误 / 665 | 155 | 105 | 71 |
| Phi 活动错误 / 2,042 | 831 | 955 | 509 |
| Phi 应更新但错 / 239 | 153 | 174 | 59 |
| Phi 干扰后丢失 / 43 | 9 | 6 | 1 |
| Phi 初写错误 / 665 | 215 | 280 | 111 |
| Phi 终点错误 / 665 | 246 | 295 | 150 |

Qwen 的 B3-P 减 B3 活动错误率差为 −6.22 个百分点 [−9.85, −2.39]，Phi 为 +6.07 [2.32, 9.83]。后者减前者为 +12.29 [6.39, 18.03]。Selective 相对 B3-P 的差分别为 −6.12 [−9.27, −3.12] 与 −21.84 [−27.55, −16.20]。这是两个固定模型在同一批对话上的差异。区间没有覆盖不同模型选择或训练过程带来的变动。

| B3 → B3-P | 初写时对、检查时错 | 初写和检查时都错 | 合计变化 |
|---|---:|---:|---:|
| Qwen | 333 → 76 | 178 → 308 | −127 |
| Phi | 126 → 58 | 705 → 897 | +124 |

两者的第一类错误都减少，第二类都增加，净方向取决于两项变化的大小。分解按各方法的初始状态分别划分。它没有固定同一批初写正确的版本，也不能把所有变化归因于某一种语义规则。

## 踩坑记录

用原 B3 的两方法共同正确子集来评价 B3-P，会包含 B3-P 起初就错的样例。按预定三方共同正确标准，Qwen 可比较的干扰点由 89 变为 82。两次比较分别保留分母。Qwen 写入重试 2 次，仍有 1 次格式错误。Phi 重试 14 次。均未排除。

## 遗留问题与下一步

Qwen 已生成全部 784 个回答。该步只检查判分缓存，未取得的 343 个标签需 15 个初始请求批次，原判分器返回后再分析。Phi 按约定只测写入。
