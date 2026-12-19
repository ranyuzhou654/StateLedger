# StateLedger

**对话智能体何时应该改写一条事实？** 用户说“我以前住在波士顿”，并不意味着当前住址变了。StateLedger 让语言模型提取陈述，再根据陈述的含义保留、替换、撤销或暂缓写入。每条事实同时记录有效日期与获知时间，因此可以回答“那一天事实是什么”和“当时系统知道什么”。

AIMS5701 · XJ10 · Team 56 · XIAO Ranyu、WANG Hanwei

[中文研究报告](docs/report/StateLedger-Report-ZH.pdf) · [English report](docs/report/StateLedger-Report.pdf) · [中文 A1 海报](docs/poster/stateledger_zh.pdf) · [English poster](docs/poster/stateledger.pdf) · [中文 A4 讲义](docs/poster/stateledger_a4_zh.pdf) · [English handout](docs/poster/stateledger_a4.pdf)

[中文一页摘要](docs/report/StateLedger-Brief-ZH.pdf) · [English brief](docs/report/StateLedger-Brief.pdf) · [项目全貌与结论](docs/PROJECT_STATUS.md) · [答辩提纲](docs/report/DEFENSE.md) · [证据与复现](docs/report/README.md) · [分步记录](docs/steps/README.md) · [原始研究计划](docs/PROJECT_PROPOSAL.md)

## 结论速览

在 60 段未参与开发的同分布合成英文对话中，按需裁决的 StateLedger 答对 705/784 题，自由更新基线 B3 答对 521/784 题。干扰前两者都记对的 89 处事实，干扰后分别丢失 1 处和 73 处。另一项对照只改 B3 的写入说明。Qwen 的活动事实错误从 511 降至 384，答对数升至 614。Phi 的活动错误却从 831 升至 955。StateLedger 对应为 259 和 509，Phi 只测写入。初次抽取、精确时间和未预设的属性仍然困难。跳过裁决只少答对 2 题。具体分母、配对区间和外部检验见报告第 6–19 节。

## 五分钟离线核查

下列命令仅需 Python 3.11 及标准库，直接在仓库根目录执行。无需下载模型、配置密钥或访问远端接口。

```bash
# 提交第 14 轮消息之前，查看系统对 3 月 5 日的判断
python3.11 -S -m scripts.replay_trace --probe replication-19-p10 --through 13
# 加入晚报的变更，再查同一天
python3.11 -S -m scripts.replay_trace --probe replication-19-p10 --through 14

# 核验两组主实验，并生成无需服务器的双语逐题查看器
python3.11 -S -m scripts.replay_trace --html
```

两次读取分别给出 `Orbital Freight` 和 `Lumen Analytics`。3 月 16 日的来信说明约三周前就已换雇主。浏览器打开 `results/delivery/StateLedger-Trace.html` 可筛选 1,571 题，查看用户原文、写入候选、裁决、逐轮状态、回答与判决。要复算所有报告表格与区间，执行 `make -C docs/report verify`。没有 Make 时可用[等价的 Python 命令](docs/report/README.md)。

## 在代码中使用

版本账本可直接接收结构化事件，在源码目录运行下例无需语言模型。输入事件和问题使用英文，轮次从 0 开始，时间区间左闭右开。

```python
from stateledger.history import evidence_at
from stateledger.ledger import FactLedger

ledger = FactLedger()
job = {"entity": "user", "slot": "job.employer"}
ledger.apply_event(dict(job, value="Orbital Freight", utterance_type="assertion"),
                   0, "2026-02-18")
ledger.apply_event(dict(job, value="Lumen Analytics", utterance_type="late_update",
                        weeks_ago=3), 1, "2026-03-16")
versions = ledger.user_records_by_slot()
question = "Which company did the user work for on March 5, 2026?"
for turn in (0, 1):
    evidence = evidence_at(versions, question, through_turn=turn)
    print(turn, evidence["resolved_value"], evidence["supporting_record"]["source_turn"])
```

跨进程继续写入时，在上一段示例后运行以下代码。保存的是事实、证据片段和审计事件，使用明文 SQLite 文件。请在新目录中运行，保存时填写上次读取的轮次，避免并发覆盖。

```python
from stateledger.storage import load_ledger, save_ledger

db = "results/demo/example.sqlite3"
save_ledger(db, "demo", ledger, 1)
restored, last = load_ledger(db, "demo")
restored.apply_event(dict(job, value="Lumen Analytics", utterance_type="reaffirmation"),
                     last + 1, "2026-03-17")
save_ledger(db, "demo", restored, last + 1, expected_turn=last)
```

要从原始对话抽取候选，可以使用 [`build_memory`](stateledger/memory.py) 构造一个带模型端点的实例。每段历史新建实例，依次调用 `ingest(turn, day, user, assistant)`，提问用 `answer(question)` 或 `answer_all(questions)`，导出记录和用量用 `export_records()` 和 `usage()`。调用远端模型会把相应输入发送给配置的服务商。

补充方法 `build_memory("stateledger_recover", ep)` 在第一次没有抽到任何候选时重读一次。仅允许补写从未记录过、且能在原话里找到取值的属性。`stateledger_recover_names` 将补写范围限制在城市和雇主，其他属性仍进行第一遍抽取。两者均保留原话片段供核对。这两种方法在同一复验的补充分析中答对 746 和 739 题，代价是在 1,166 个应空检查点误填了 100 和 20 次。直接执行答对 703 题，误填 2 次。见[补读设计](docs/steps/77-empty-recovery-protocol.md)、[误填代价](docs/steps/81-recovery-costs.md)和[逐题比较](docs/steps/93-named-answers.md)。

## 安装与测试

核心库需 Python 3.11 或更高版本。下面用 uv 创建项目环境。只需核心库时执行前两行。开发、测试与模型实验还需第三行。

```bash
uv venv --python 3.11 .venv
uv pip install -e .
uv pip install -r requirements.txt
uv pip check
.venv/bin/python -m pytest -q
```

- 在 Apple Silicon 的 Python 3.11 环境，可在两条安装命令末尾加 `-c constraints-macos-arm64-py311.txt` 复用本次依赖版本。MLX 模型实验使用 Mac 上的 Apple Silicon。纯标准库核查不依赖 MLX。
- 复现包也提供标准 Python wheel，可用 `uv pip install dist/stateledger-0.0.1-py3-none-any.whl` 单独安装核心库与提示词。普通安装使用 `~/.stateledger/` 作为运行目录，可编辑安装使用仓库根目录。
- 安装依赖后，单元测试支持离线运行。实际重跑历史 STALE 的裁剪实验时，tiktoken 首次使用可能下载分词表。

## 配置与数据边界

- 仅使用远程模型时才需要密钥。按需参考 [`.env.example`](.env.example)，将本机配置写入 `.env`。`BACKBONE_*` 用于通用接口，`GENERATOR_*` 用于生成，`JUDGE_*` 用于评分。主实验通过 MLX 加载本地 Qwen，并显式指定 BGE-M3。示例中的远端骨干供其他运行路径使用。
- 全新推理需要本地权重，重新判分会消耗服务商配额并可能收费。先用 `--check-cache` 统计缺少的判决。不要把个人记录、密钥、远端原始语料、权重与本地缓存提交到 Git。
- `.cache/` 保存按请求键索引的模型输出与向量，`results/` 保存运行配置、答案、评分与诊断。它们可能包含用户提供的原文。离线复核需要的精简公开材料单独保存在 [docs/report/evidence](docs/report/evidence/)。

## 代码路径

| 任务 | 入口 |
|---|---|
| 事件抽样、金标状态、问题与数据 | [生成器](stateledger/ledgerdial/timeline.py) · [参考账本](stateledger/ledgerdial/gold.py) · [题目](stateledger/ledgerdial/probes.py) · [冻结输入](data/ledgerdial/) |
| 写入、复核和读取 | [版本状态机](stateledger/ledger.py) · [双时态查询](stateledger/history.py) · [本地保存](stateledger/storage.py) · [九种主方法及补读](stateledger/memory.py) · [提示词](prompts/) |
| 离线可选机制 | [缺失槽位回读](stateledger/guarded_read.py) · [单变更日期计算](stateledger/time_anchor.py) · [开放主题适配](stateledger/open_ledger.py) |
| 实验与计分 | [批量推理](scripts/run_ledgerdial_batch.py) · [评分](scripts/eval_ledgerdial.py) · [配对分析](scripts/analyze_ledgerdial.py) · [外部对照](scripts/run_transfer.py) |
| 复核和发布 | [逐题重放](scripts/replay_trace.py) · [统计校验](scripts/verify_report.py) · [图表](scripts/build_report_data.py) · [报告源文件](docs/report/) · [海报](scripts/build_poster.py) |
| 项目背景 | [通俗介绍](docs/STORY.md) · [协作规范](AGENTS.md) · [测试](tests/) |

主系统覆盖居住城市、通勤方式、饮食、雇主、爱好、固定会议、宠物、过敏八类属性。此实现和评测面向研究。开放适配器另按主题建账，实验方法和分数分开报告。
