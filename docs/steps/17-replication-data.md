# Step 17：生成并审计第二批 60 段对话

- 日期：2026-12-18
- 对应计划：PROJECT_PROPOSAL.md §5.1、§6.4，落实 Step 16

## 目标

在冻结实现之外取得全新样本，单独报告旧测试和新复验，核对所有金标、时间线和重叠范围。

## 做了什么

- 按 Step 16 原命令运行 `scripts/gen_ledgerdial.py`，保存 [replication.jsonl](../../data/ledgerdial/replication.jsonl)。使用与测试集相同的固定八槽位、渲染提示与自动校验器。
- 新增 `scripts/check_ledgerdial_splits.py` 与 `stateledger/ledgerdial/validate.py`。逐段从 seed 重建事件与迁移，重新生成所有题目，校验日期、轮数、对话与子集成员关系，并记录原有自动告警。新增破坏日期及答案时必须失败的回归测试。

## 流程

```bash
.venv/bin/python scripts/gen_ledgerdial.py --split replication --n 60 --seed-base 4000 --styles direct,conversational,indirect --workers 2
.venv/bin/python scripts/check_ledgerdial_splits.py
.venv/bin/python -m pytest -q tests/test_ledgerdial.py
```

渲染与复核均使用现有免费通道的 gemini-3.1-flash-lite，温度分别为 0.8 和 0，最多两轮修复。精确复现使用已落盘文本，重新渲染会引入抽样变动。程序自动识别可复用缓存。

## 结果

见 `results/final_analysis/splits.json` 及 `results/ledgerdial_replication/generation.log`。本步的 11 项生成器测试通过。

| 集合 | 段 | 用户轮 | 题 | 有告警的对话 / 轮 |
|---|---:|---:|---:|---:|
| 开发 | 20 | 363 | 268 | 0 / 0 |
| 原测试 | 60 | 1,062 | 787 | 6 / 7 |
| 新复验 | 60 | 1,056 | 784 | 5 / 6 |

复验集 SHA-256 为 `66dbedf90a83a0752c6060ed1213506ea9ea25f165311147a86604779e0eb417`。9 个风格 × 结局格各 6 或 7 段。按去首尾空白、忽略大小写的用户全文序列查重，三组之间整段重合为零。复验与开发共享 5 种单轮原话，与原测试共享 13 种。固定词表和问题模板亦跨组复用。

## 踩坑记录

- 生成过程中遇到每分钟 15 次的限流，原客户端退避后完成。没有追加替换 seed。
- 数据校验器只检查词首边界，原测试有 6 个、复验有 3 个 car 告警实际匹配到 care、careful 或 carb。另有 3 次桌游闲聊被识别为事实或重申，复验第 18 号对话第 12 轮通过闲置的跑鞋与下棋暗示爱好变动，校验器将其读为新事实。保留原始告警并做整段排除敏感性分析。此次文字复核由 AI 完成。
- 原测试的延迟上报有些在自然语言中漏掉了生效时间。金标可复现与文本能唯一推出日期是两个条件，需另报时间证据分层。

## 遗留问题与下一步

按原九方法运行并做统一评分，核对读写成本。独立人工双标及开放领域问题超出本合成数据验证能够覆盖的范围。
