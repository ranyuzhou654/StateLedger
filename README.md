<h1 align="center"><img src="docs/report/readme/stateledger.svg" width="100%" alt="StateLedger · 对话智能体何时应该改写记忆？"></h1>

<p align="center">
  <a href="docs/report/StateLedger-Paper-ZH.pdf"><strong>精简论文 · 15 页</strong></a> ·
  <a href="docs/report/StateLedger-Paper.pdf"><strong>English paper</strong></a> ·
  <a href="docs/report/StateLedger-Report-ZH.pdf"><strong>中文完整报告</strong></a> ·
  <a href="docs/report/StateLedger-Report.pdf"><strong>英文报告</strong></a> ·
  <a href="docs/poster/stateledger_zh.pdf">海报</a> ·
  <a href="#快速上手">快速上手</a> ·
  <a href="docs/report/README.md">复现指南</a>
</p>

用户换了工作，智能体应该更新雇主。用户只是回忆旧工作，智能体又该怎样保留现职？

我们提出 **StateLedger**，一种根据陈述含义更新记忆的双时态事实账本。我们还构建了评测集 **LedgerDial**，检验这套方法能否让智能体少用过期信息，同时保住仍然有效的事实。

> 「我在 Cedar & Pine Studio 工作。」<br>
> 「2017 年在 Lumen Analytics 的经历还值得写进简历吗？」

在这段[复验对话](docs/report/DEFENSE.md#现场演示)里，自由更新基线 B3 把 Lumen Analytics 写成了现任雇主。StateLedger 把它记为过去的工作经历，当前雇主仍是 Cedar & Pine Studio。

在 60 段合成英文对话的复验中，StateLedger 答对 **705/784 题（89.9%）**，比 B3 多答对 **184 题**。在 394 道可能误用旧值的题中，误用从 **74 次降至 8 次**。

## 系统架构

账本按「谁的哪项属性」保存多个**事实版本**。例如，同一个人的雇主可以有多条记录，每条都带有取值、状态、有效期和原话出处。

<picture>
  <source media="(max-width: 600px)" srcset="docs/report/readme/architecture-mobile.svg">
  <img src="docs/report/readme/architecture.svg" width="100%" alt="StateLedger 从发言中抽取候选，对照已有版本判断冲突，必要时交给模型复核，再按规则更新账本。第 18 轮的回忆只补入历史。查询现职时，系统选取第 12 轮的证据，回答 Cedar &amp; Pine Studio。">
</picture>

**图 1　StateLedger 的写入与查询流程（Selective）** · [查看大图](docs/report/readme/architecture.svg)

第 18 轮（T18）的回忆含义明确，沿实线写入历史，跳过橙色虚线所示的复核。用户只说了「2017 年左右」，图中带星号的日期是账本按年份估算的起点。

1. **抽取候选。** 语言模型读取本轮发言和日期，识别人物、属性、取值和陈述类型。上例第二句的抽取结果可以简写为 `用户 · 雇主 · Lumen Analytics · 回忆 · 2017 年`。
2. **按需复核。** 遇到含糊表述、低置信度候选或与现有记录冲突的断言时，模型会对照原话和同一属性的已有版本，决定接受、修正或放弃这条候选。
3. **按规则更新。** 回忆只补充历史。真正换工作时，旧版本的有效期结束，过去的任职经历仍可查询。如果用户说「我之前说错了，从没在那儿工作过」，系统会撤销错误记录，避免以后把它当成真实经历。
4. **选择证据并回答。** 系统根据问题意图和查询日期选择版本。问「现在在哪家公司工作」时，回答模型只收到问题和第 12 轮（T12）的现职证据。

**双时态**指的是两条时间线。假如用户 2 月 23 日换了工作（有效时间），3 月 16 日才告诉系统（获知时间），那么回查 3 月 5 日的雇主时，按当时所知会得到旧雇主，按后来补充的证据则会得到新雇主。

[候选抽取与复核](stateledger/memory.py) · [版本更新规则](stateledger/ledger.py) · [按轮次回溯](stateledger/history.py) · [运行示例](#快速上手)

## 干扰过后，还记得多少？

我们逐一检查了 120 次回忆、假设或转述。干扰前双方都记对的 89 处事实中，**StateLedger 保住了 88 处，B3 保住了 16 处**。

<picture>
  <source media="(max-width: 600px)" srcset="docs/report/readme/retention-mobile.svg">
  <img src="docs/report/readme/retention.svg" width="100%" alt="干扰后仍正确的事实。回忆时 StateLedger 保留 41/42，B3 保留 4/42。假设时分别为 38/38 和 9/38，转述时分别为 9/9 和 3/9。">
</picture>

每个符号代表一次检查，上下相同位置对应同一条事实。[逐条记录](docs/report/evidence/replication-retention.csv) · [统计方法](docs/steps/34-retention.md)

这项事后分析排除了起初就记错的位置。把全部 120 处都算进去，B3 在干扰前后分别记对 111 处和 25 处，StateLedger 分别记对 92 处和 91 处。对 Qwen 而言，**优势主要来自保留已经写对的事实**。

## 复验结果

[LedgerDial](data/ledgerdial/) 先生成事件时间线，确定每一轮哪些事实应当成立，再把事件写成对话。我们分开检查**写入、读取和作答**，追踪一条事实从哪一步开始出错。在[配对实验](docs/steps/83-continuation-results.md)中，我们还固定前文和问题，只改最后一句用户发言。例如，一组说「从今天起我换到这家公司」，另一组说「我曾在这家公司工作」。

我们先[固定比较方案](docs/steps/16-replication-protocol.md)，再生成 60 段合成英文对话，共 1,056 轮、784 题。九种方法共用四位量化的 Qwen3-4B-Instruct-2507，检索使用 BGE-M3，回答由 Gemini 3.1 Flash-Lite 评分。

### 账本与回答分别改善了多少？

主实验比较 StateLedger 的按需复核版（Selective）和自由更新基线 B3。B3 让模型直接选择新增、修改、删除或保持。下表衡量两套完整系统的差异。

| 指标 | B3 → 按需复核 | 差值 [95% CI] |
| :--- | ---: | ---: |
| 活动事实错误率 ↓ | 25.0% → **12.7%** | −12.34 [−17.13, −7.34] |
| 旧值误用率 ↓ | 18.8% → **2.0%** | −16.75 [−19.58, −14.00] |
| 回答正确率 ↑ | 66.5% → **89.9%** | +23.47 [19.54, 27.32] |

差值为 Selective 减 B3，单位为百分点。按整段对话配对重采样 10,000 次。前两项是预先指定的主要指标。活动事实错误包含漏记和错值，分母为 2,042 个检查点，同一错误可能持续多轮。[分子与分母](docs/report/evidence/replication-counts.csv) · [配对区间](docs/report/evidence/replication-contrasts.csv)

### 复核的收益有多大？

<picture>
  <source media="(max-width: 600px)" srcset="docs/report/readme/methods-mobile.svg">
  <img src="docs/report/readme/methods.svg" width="100%" alt="九种方法的复验结果。按需复核和全部复核均答对 89.9%，分别调用 1,163 和 1,837 次写入。跳过复核答对 89.7%，写入 1,056 次。全文和检索分别答对 77.6% 和 76.5%。">
</picture>

正确率按全部 784 题计算，误用率按 394 道风险题计算。写入调用含嵌入请求和缓存命中。Rewrite 让模型改写版本列表。最后三行只改变复核策略。[九种方法的完整结果](docs/steps/41-replication-results.md)

- **和逐条复核（Always）相比**，按需复核少了 674 次写入调用（36.7%），两者都答对 705 题。
- **和跳过复核（Never）相比**，按需复核多用 107 次调用，只多答对 2 题。正确率差的 95% 区间为 [−0.26, 0.90] 个百分点，尚无稳定优势。
- **和每次读取全文相比**，单次读取少用 69.74% 的 token。计入写入后，在每段平均 13.07 次提问的负载下，总 token 仍多出 47.84%。[开销分析](docs/steps/47-query-costs.md)

### 结论适用于哪些场景？

LedgerDial 覆盖居住城市、雇主、通勤、饮食、爱好、例会、宠物和过敏八类属性。复验沿用原生成器，评分尚无独立人工复核。下面的补充实验检验了改变提示、模型与任务后的表现。

| 改变条件 | 观察到的结果 |
| :--- | :--- |
| [给 B3 补充写入说明](docs/steps/88-policy-breakdown.md) | B3 从 521 题提高到 614 题。剩余的 91 题净差中，55 题来自历史和日期问题。 |
| [换用 Phi-4-mini](docs/steps/71-second-backbone-results.md) | 只测写入。665 个版本中，StateLedger 初写出错 111 个，B3 出错 215 个。优势主要出现在第一次记录时。 |
| [换一种问法](docs/steps/84-wording-results.md) | 保持账本不变，答对数从 705 降到 622。检索辅助解析后回升到 697。 |
| [换到 LongMemEval](docs/steps/85-lme-controls.md) | 给定证据会话，78 道知识更新题中，开放属性账本答对 37 题，检索用户原话答对 64 题。 |
| [换到 STALE](docs/steps/89-stale-transfer-results.md) | 开放账本与原话检索分别通过 25/150 和 18/150 项，配对差值区间跨过零。 |

<details>
<summary><strong>探索实验 · 首次抽取为空时，再读一次能找回多少？</strong></summary>

首次没有抽到候选时，`stateledger_recover` 重读当轮消息，要求属性从未入账且取值出现在原文中。`stateledger_recover_names` 只允许第二遍补写城市和雇主。两者都从 Never 出发。

| 写入策略 | 答对 /784 ↑ | 旧值误用 /394 ↓ | 空属性误填 /1,166 ↓ |
| :--- | ---: | ---: | ---: |
| 直接执行 | 703 | 9 | 2 |
| 补读一次 | 746 | 15 | 100 |
| 只补城市和雇主 | 739 | 13 | 20 |

限制补写范围后，少答对 7 题，但减少了 80 次空属性误填。一个错误可能被多个检查点记到，且测试问题没有逐一询问所有空属性。这是看到主结果后增加的对照，主实验仍采用预先约定的 Selective。

[补读设计](docs/steps/77-empty-recovery-protocol.md) · [问答结果](docs/steps/91-recovery-answers.md) · [受限补读](docs/steps/93-named-answers.md) · [错误代价](docs/steps/81-recovery-costs.md)

</details>

## 快速上手

### 离线重放一条迟到的消息

在仓库根目录用 **Python 3.11 标准库** 即可运行，无需模型、网络或 API 密钥。试着问同一个问题「用户在 3 月 5 日为哪家公司工作？」

```bash
python3.11 -S -m scripts.replay_trace --probe replication-19-p10 --through 13
python3.11 -S -m scripts.replay_trace --probe replication-19-p10 --through 14
```

| 系统读到哪一轮 | 对 3 月 5 日的判断 | 证据来源 |
| :--- | :--- | :--- |
| 第 13 轮 | Orbital Freight | 第 7 轮的陈述 |
| 第 14 轮 | Lumen Analytics | 3 月 16 日补报，约三周前已换工作 |

这就是双时态查询。**有效时间**决定要查哪一天，**获知时间**决定当时可以用哪些证据。系统将「约三周前」估算为 2 月 23 日，用户并没有给出精确日期。

```bash
# 生成可离线打开的双语逐题查看器
python3.11 -S -m scripts.replay_trace --html

# 核对保存的证据、配对统计、账本重放和报告图表
make -C docs/report verify
```

在浏览器中打开 `results/delivery/StateLedger-Trace.html`，可查看原评测和复验共 **1,571 题**。搜索 `replication-01-p9`，对比第 17、18 轮，就能重现开头的旧工作案例。[无 Make 时的等价命令](docs/report/README.md)

### 在 Python 中查询历史版本

以下示例用两个结构化事件演示同一个问题如何随证据变化。可直接在源码目录运行。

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
    print(turn, evidence["resolved_value"])
```

```text
0 Orbital Freight
1 Lumen Analytics
```

<details>
<summary><strong>保存与恢复 · SQLite</strong></summary>

在同一 Python 会话中接着运行。首次保存请使用尚未写入过该会话的数据库。SQLite 以明文存储事实、证据片段和审计事件。继续写入时传入上次读取的轮次，避免并发覆盖。

```python
from stateledger.storage import load_ledger, save_ledger

db = "results/demo/example.sqlite3"
save_ledger(db, "demo", ledger, 1)
restored, last = load_ledger(db, "demo")
restored.apply_event(dict(job, value="Lumen Analytics", utterance_type="reaffirmation"),
                     last + 1, "2026-03-17")
save_ledger(db, "demo", restored, last + 1, expected_turn=last)
```

</details>

<details>
<summary><strong>安装、测试与原始对话接入</strong></summary>

核心库要求 Python 3.11 或更高版本。用 uv 安装核心库执行前两行，开发和模型实验再安装完整依赖。

```bash
uv venv --python 3.11 .venv
uv pip install -e .
uv pip install -r requirements.txt
uv pip check
.venv/bin/python -m pytest -q
```

- 在 Apple Silicon 的 Python 3.11 环境，两条安装命令可附加 `-c constraints-macos-arm64-py311.txt`。本地 MLX 推理需要 Apple Silicon。单元测试支持断网运行。
- 复现包附带的安装包可用 `uv pip install dist/stateledger-0.0.1-py3-none-any.whl` 安装。普通安装使用 `~/.stateledger/` 作为运行目录，可编辑安装使用仓库根目录。
- 处理原始对话时，用 [`build_memory`](stateledger/memory.py) 为每段历史新建实例。逐轮调用 `ingest(turn, day, user, assistant)`，提问用 `answer(question)` 或 `answer_all(questions)`，导出账本与用量用 `export_records()` 和 `usage()`。
- 远程调用会把输入发送给配置的服务商，可能产生费用。参照 [`.env.example`](.env.example) 在本地配置 `BACKBONE_*`、`GENERATOR_*` 与 `JUDGE_*`。重新判分前可用 `--check-cache` 检查缺口。
- `.cache/` 保存模型输出和向量，`results/` 保存运行配置、回答、判决与诊断。不要提交密钥、个人记录、下载语料、权重或缓存。

</details>

## 报告与展示材料

| 材料 | 中文 | English |
| :--- | :--- | :--- |
| 精简论文 · 15 页 | [黑白打印版](docs/report/StateLedger-Paper-ZH.pdf) · [LaTeX 源码](docs/report/StateLedger-Paper-ZH.tex) | [English paper](docs/report/StateLedger-Paper.pdf) · [LaTeX](docs/report/StateLedger-Paper.tex) |
| 学术报告 · 38 页 | [完整报告](docs/report/StateLedger-Report-ZH.pdf) | [Research report](docs/report/StateLedger-Report.pdf) |
| 一页摘要 | [研究摘要](docs/report/StateLedger-Brief-ZH.pdf) | [Research brief](docs/report/StateLedger-Brief.pdf) |
| A1 横版 · 单页 | [学术海报](docs/poster/stateledger_zh.pdf) | [Poster](docs/poster/stateledger.pdf) |
| A4 竖版 · 四页 | [打印讲义](docs/poster/stateledger_a4_zh.pdf) | [Handout](docs/poster/stateledger_a4.pdf) |

[项目全貌](docs/PROJECT_STATUS.md) · [答辩提纲](docs/report/DEFENSE.md) · [复现指南](docs/report/README.md) · [原始研究计划](docs/PROJECT_PROPOSAL.md) · [逐步实验记录](docs/steps/README.md)

<details>
<summary><strong>代码导航与图表重建</strong></summary>

| 模块 | 入口 |
| :--- | :--- |
| LedgerDial | [时间线](stateledger/ledgerdial/timeline.py) · [参考账本](stateledger/ledgerdial/gold.py) · [题目](stateledger/ledgerdial/probes.py) · [冻结输入](data/ledgerdial/) |
| 记忆与查询 | [状态机](stateledger/ledger.py) · [双时态读取](stateledger/history.py) · [本地持久化](stateledger/storage.py) · [记忆方法](stateledger/memory.py) · [提示词](prompts/) |
| 补充机制 | [缺失槽位回读](stateledger/guarded_read.py) · [日期计算](stateledger/time_anchor.py) · [开放主题](stateledger/open_ledger.py) |
| 实验与计分 | [批量推理](scripts/run_ledgerdial_batch.py) · [自动评分](scripts/eval_ledgerdial.py) · [配对分析](scripts/analyze_ledgerdial.py) · [外部对照](scripts/run_transfer.py) |
| 证据与报告 | [逐题重放](scripts/replay_trace.py) · [统计校验](scripts/verify_report.py) · [论文图表](scripts/build_report_data.py) · [海报](scripts/build_poster.py) · [首页图表](scripts/build_readme_figures.py) |
| 参与开发 | [项目故事](docs/STORY.md) · [协作规范](AGENTS.md) · [测试](tests/) |

在根目录运行 `python3.11 -S -m scripts.build_readme_figures` 重建两组图。附加 `--check` 可逐字节核对已提交的桌面与移动版图表。

</details>

---

<p align="center"><strong>StateLedger</strong> · AIMS5701 · XJ10 · Team 56<br>XIAO Ranyu &amp; WANG Hanwei</p>
