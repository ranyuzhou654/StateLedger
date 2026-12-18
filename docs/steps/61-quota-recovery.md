# Step 61：在每日判分限额下保存进度并核算剩余请求

- 日期：2026-12-19
- 对应计划：PROJECT_PROPOSAL.md §6.4–6.5，评测一致性与运行恢复

## 目标

在不改评分模型、提示词和样本的前提下恢复被服务配额中断的评测。提前核对剩余请求规模，避免在日限额下反复发送已确定无法完成的批次。

## 做了什么

- `stateledger/llm.py` 识别日配额错误或超过单次重试上限的长等待提示，停止该次调用。短期限流时遵从服务返回的等待秒数并保留指数退避。重试进度不再打印服务返回的整段内容。
- `scripts/eval_ledgerdial.py` 支持 `--check-cache` 只检查数据与判分缓存。检查题号和预测是否完整、唯一、对应同一方法。单线程逐批运行并支持设定最小请求起始间隔，失败时不再启动后续排队批次。
- `tests/test_quota.py` 使用模拟服务和计时器验证每日限额、短时退避、中止后的未启动批次、重复预测及离线查询不写文件。

## 流程

以下命令仅读本地结果。所有在线 LedgerDial 补充判分沿用 Gemini、每批 24 项、单线程。恢复时去掉 `--check-cache`，加 `--min-interval 4.2`。同样本相同回答合并为一个任务，跨样本复用既有判决的前提是评分输入与提示版本匹配。

```bash
.venv/bin/python scripts/eval_ledgerdial.py --data data/ledgerdial/test.jsonl --run results/ledgerdial_test --judge gemini-3.1-flash-lite --batch-size 24 --workers 1 --check-cache
.venv/bin/python scripts/eval_ledgerdial.py --data data/ledgerdial/replication.jsonl --run results/ledgerdial_replication --judge gemini-3.1-flash-lite --batch-size 24 --workers 1 --check-cache
.venv/bin/python scripts/eval_ledgerdial.py --data results/ledgerdial_contrast/contrast.jsonl --run results/ledgerdial_contrast --judge gemini-3.1-flash-lite --batch-size 24 --workers 1 --check-cache
.venv/bin/python -m pytest -q
```

## 结果

- `results/ledgerdial_test` 和 `results/ledgerdial_replication` 分别有 7,083 和 7,056 个回答，按题和回答合并后有 4,711 和 4,700 个任务。均可找到有效缓存。这只说明缓存覆盖率，历史比较一律保留原始判决。
- `results/ledgerdial_contrast/judging-part1.log` 记录中断。四种方法已有 2,400 个回答，合并为 1,682 项，其中 1,491 项有缓存，剩 191 项，预计 8 批。136 项测试通过。

## 踩坑记录

服务端先返回分钟限额，后来连续返回每日 500 次上限、等待约 51,900 秒。原线程池会在单批出错后继续执行已提交的批次，因此终止了本次判分进程。已有逐项缓存保留，分数只在整组覆盖后生成。等待期间继续本地推理、复核和排版。

## 遗留问题与下一步

按服务提示的恢复时间续跑。预计批数不含格式重试、网络重试和同一服务的其他请求，不能当作最终请求账单。
