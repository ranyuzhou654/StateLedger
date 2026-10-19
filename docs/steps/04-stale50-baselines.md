# Step 04：STALE 50 例 baseline：全上下文 vs CUPMem

- 日期：2026-10-18 至 2026-10-19
- 对应计划：PROJECT_PROPOSAL.md 第 1 周（复现 baseline），§6.1 中的 B4（CUPMem）和 B5（全上下文）

## 目标

在固定的 50 例 STALE 子集上，用同一个 backbone 和同一个 judge 跑完两个 baseline：

- 全上下文：裸 backbone；
- CUPMem：官方实现。

得到 SR/PR/IPA × Type I/II 的准确率表、配对差异的置信区间，以及按写入和读取拆开的成本，作为后续 StateLedger 的对照基线。

## 做了什么

- `scripts/run_stale_cupmem.py`
  - 加入样本级重试：失败后等 60 秒，最多试 3 次。
  - 加入 `PAUSE` 文件开关：存在这个文件时，正在跑的样本会跑完，但不会再开始新样本。
  - summary 中的 `failed_uids` 改名为 `unfinished_uids`。
- `stateledger/llm.py`：最多重试 6 次，退避时间改为 5·2^k 秒，上限 160 秒，用来应对成批出现的连接重置。
- `scripts/judge_stale.py`：官方 judge 跑完后，只把出错的样本（例如 429）挑出来，等 60 秒后用 1 个并发重判，再合并结果，最多 5 轮。合并后的逐条判决写入 `judge_details.json`。
- `stateledger/stale_eval.py`：新增两个函数：
  - `item_passes()`；
  - `bootstrap_diff()`：按样本重采样，计算配对差异的 95% 置信区间。同一样本的三个问题共享同一份记忆状态，彼此不独立，所以整体重采样，而不是逐题重采样。
- `scripts/compare_stale_runs.py`：在所有 run 都有结果的样本上，计算准确率表、配对差异和每例成本。
- `tests/test_stale.py`：新增 2 个 bootstrap 测试，共 6 个测试，全部通过。

## 流程

```bash
.venv/bin/python scripts/run_stale_full_context.py --run stale50_full_context --workers 4
.venv/bin/python scripts/judge_stale.py --run stale50_full_context --concurrency 3

.venv/bin/python scripts/run_stale_cupmem.py --run stale50_cupmem --workers 5   # 可中断，重复运行会续跑
.venv/bin/python scripts/judge_stale.py --run stale50_cupmem --concurrency 3

.venv/bin/python scripts/compare_stale_runs.py stale50_full_context stale50_cupmem
```

**配置**（与 Step 03 相同）：

- backbone：`deepseek-v4.1-flash`（OpenCode Go），`reasoning_effort=none`；
- judge：`gemini-3.1-flash-lite`，使用官方 judge 脚本和 prompt；
- 子集：`data/stale_subset50_seed0.json`，T1 和 T2 各 25 例；
- 全上下文截断到 125K token；
- CUPMem 使用 `session_mode=full`，阈值为官方默认值。

**实际运行时间线**：

- **全上下文**：第一次 8 并发跑到约 60% 时，遇到成批的 `Connection reset by peer`，进程退出。之后用 4 并发续跑，96 次调用命中缓存，4 分 41 秒跑完。
- **CUPMem**：共启动 3 次。
  1. 第 1 次：和全上下文同时跑，10 分钟内有 13 个样本因连接错误失败，于是手动停掉，加上样本级重试。
  2. 第 2 次：15:31–20:03，按用户要求跑完当时那一批后停止，完成 19 例。
  3. 第 3 次：20:04–01:24，完成 30 例。最后 1 例遇到 403，见踩坑记录。
  
  合计约 8 小时 50 分钟，完成 49 例。

## 结果

两个 run 共有 **49 例**（25 T1 + 24 T2）。CUPMem 缺了 1 个 T2 样本 `d3c59ab0`。下表只用这 49 例计算。

| Method | T1 SR | T1 PR | T1 IPA | T2 SR | T2 PR | T2 IPA | Overall |
|---|---|---|---|---|---|---|---|
| 全上下文（deepseek-v4.1-flash） | 56.0 | 8.0 | 32.0 | 20.8 | 0.0 | 29.2 | 24.3 |
| CUPMem（deepseek-v4.1-flash） | 88.0 | 88.0 | 76.0 | 83.3 | 75.0 | 75.0 | **80.9** |

- **配对差异**：CUPMem 比全上下文高 **+56.5 pp**，95% bootstrap CI 为 [+46.9, +66.0]，基于 49 个样本、10,000 次重采样。
- 全上下文在全部 50 例上的 Overall 为 25.3。
- 数据来源：`results/stale50_*/summary.json`、`judge_details.json`；表格由 `compare_stale_runs.py` 生成。

**每例成本**（off-peak 价：输入 $0.15/M，输出 $0.60/M）：

| Method | 调用次数（写入 / 读取） | 输入 token（写入 / 读取） | 输出 token | $/例 | 合计 |
|---|---|---|---|---|---|
| 全上下文 | 0 / 3 | 0 / 0.38M | 1.1K | $0.057 | $2.85（50 例） |
| CUPMem | 868 / 15 | 2.80M / 0.13M | 131K | $0.518 | $25.38（49 例） |

judge 的花费不到 $0.2，用的是免费层，见踩坑记录。上表只统计成功样本；失败重试和中断浪费的调用另外消耗了大约 $5–8，没有计入。

**和论文的对照**（只看趋势，因为 backbone 不同：论文用 gpt-4o-mini，我们用 DeepSeek V4.1 Flash）：

- 全上下文：PR 最弱（8.0 / 0.0），T2 比 T1 难，SR 和 IPA 之间有明显差距。这和论文的 Finding 1–3 一致。论文中 GPT-4o-mini 的 Overall 是 8.7，我们的 backbone 更强，所以更高。
- CUPMem：我们测得 80.9，论文为 68.0。差别主要在 **IPA**：我们是 76/75，论文是 32/43。也就是说，换成更强的 backbone 后，CUPMem 的 IPA 短板明显缩小了。PR 和 SR 与论文接近（论文为 PR 78/75，SR 91/89）。
- **对我们的方案的影响**：原方案把"改进 IPA"当作主要卖点之一。在更强的 backbone 上，IPA 的提升空间比预想的小。剩下更明显的空间在于：
  1. **写入成本**：CUPMem 每例约 870 次调用、280 万 token，是全上下文的 9 倍；
  2. STALE 不覆盖的撤回、历史、第三方等情形，以及 false invalidation。
  
  这和 STORY / PROPOSAL 里强调的方向一致，但 IPA 的定位需要调低。

**定性观察**：

- 全上下文失败的典型情况：顺着 PR 问题里的旧前提回答（例如推荐 Seattle 的资源）；在 IPA 里不使用已知的新状态，反问用户在哪个城市。
- CUPMem 失败的典型情况：没有把隐式证据判定为状态变化。例如用户已经"把数据迁移到 Apple ID"，CUPMem 仍认为用户被 Android 锁定，PR 和 IPA 跟着都错了。
- CUPMem **不确定性明显**：样本 f8b0514e 在 Step 03 的 smoke test 中三题全对，这次全量跑却错了 SR 和 IPA。CUPMem 的调用不固定温度，写入路径上的随机性会累积。要比较两个方法的稳定性，需要多次运行。

## 踩坑记录

- **OpenCode 成批的连接错误**：在高并发下（全上下文 8 个约 125K token 的请求，加上 CUPMem 5 个 worker），出现了一段约 1 分钟的 `Connection reset by peer` 和 `APIConnectionError`。全上下文进程因此退出；CUPMem 10 分钟内废掉 13 个样本。
  - 解决：
    - 客户端退避时间加长到最多约 2.5 分钟；
    - CUPMem 加样本级重试；
    - 全上下文降到 4 并发；
    - 两个任务不要同时启动。
- **CUPMem 自带的重试太短**：只重试 3 次，总共约 5 秒，网络一抖整个样本就作废。而样本重来几乎等于从头跑：结构化调用不缓存，采样也不确定，后续 prompt 对不上缓存。第二批 5 个样本连续超时两次，那一批耗时超过 2 小时。
- **Gemini key 实际在免费层**（`generate_content_free_tier_requests, limit: 15`/分钟）：全上下文第一次判分时，50 次调用有 34 次返回 429，而官方脚本会把 429 直接记为三题全错。
  - 解决：`judge_stale.py` 分轮重判失败的样本，两个 run 都在 1 轮后全部判完。
  - 用户说已经充值，但额度可能没有关联到这个 key 所在的 project，需要到 AI Studio 确认。免费层的请求可能会被 Google 用于训练；STALE 是公开数据，影响不大。
- **OpenCode 返回 `403 Workspace access denied`**：第 3 次运行的最后 1 例从 01:2x 起被拒，之后单独发请求也是 403。按花费推算，第 3 次运行的约 5 小时内花了约 $16（30 例 × $0.52，再加重试），超过了 DeepSeek V4.1 Flash 在 Go 套餐下的 5 小时窗口（$16），所以最可能是**触发了 5 小时限额**；但报错信息没有写明原因，也不能排除风控。
  - **更正（Step 05）**：将近 10 小时后所有 Go 模型仍然返回 403，所以不是 5 小时窗口的问题，很可能是工作区级别的封禁或额度问题。
  - 教训：CUPMem 5 并发时，每小时约 $2.4–3.3（含失败重试），5 小时就是 $12–16，正好贴着窗口上限。以后应降到 4 并发，或者开启 "Use balance"。
- **停止正在运行的任务时，`pkill -f` 匹配范围太宽**：模式 `run_stale_cupmem.py --run stale50_cupmem` 同时匹配到了等待脚本自己的 shell 命令行，几个后台等待任务因此以 exit 144 结束。没有造成数据损失。之后改用 `PAUSE` 文件来暂停。
- **CUPMem 的 trace 很大**：每例约 27MB，49 例共 1.3GB。都在 `results/` 下，不会进 git。
- **CUPMem 与论文实现细节的差异**：官方 CUPMem 不设置温度（用 API 默认值），我们没有改它的代码。因此 CUPMem 的结果有随机性，而全上下文使用温度 0。

## 遗留问题与下一步

1. **补跑缺失样本** `d3c59ab0`（T2）：等 OpenCode 限额恢复后执行 `run_stale_cupmem.py --run stale50_cupmem --workers 1`（会自动续跑），再重新运行 judge 和 compare，把表格更新为 50 例。如果 403 一直不恢复，需要到 OpenCode 控制台确认原因。
2. **judge 与人工的一致率**：抽 10 例共 30 个判决做人工标注，确认 Gemini judge 在 DeepSeek 回答上也可靠。
3. **CUPMem 的稳定性**：如果预算允许，在 10 例上再跑 1–2 次，估计 run-to-run 的方差。
4. **根据结果调整方案**：IPA 已不是 CUPMem 的明显短板，所以把 StateLedger 的重点放在写入成本和 STALE 之外的更新类型（LedgerDial）上。下一步开始写 LedgerDial 数据生成器。
