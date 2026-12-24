# StateLedger 研究报告与复现指南

[研究报告](StateLedger-Report-ZH.pdf) · [English report](StateLedger-Report.pdf) · [一页摘要](StateLedger-Brief-ZH.pdf) · [English brief](StateLedger-Brief.pdf) · [答辩提纲](DEFENSE.md) · [项目总览](../PROJECT_STATUS.md)

**[中文精简论文 · 15 页](StateLedger-Paper-ZH.pdf)** 采用 A4 黑白单栏排版。第 6–7 页给出主结果，第 8–10 页分析差异来源，第 15 页为结论与参考文献。[单文件 LaTeX 源码](StateLedger-Paper-ZH.tex) 内含全部图表和文献。安装 XeLaTeX、xeCJK、TikZ、Libertinus 和 Fandol（或 Yinshui）后，在本目录执行 `latexmk -xelatex StateLedger-Paper-ZH.tex` 即可独立编译。切换字体后分页可能变化。

**[英文精简论文 · 15 页](StateLedger-Paper.pdf)** 沿用中文版的图表与主结果页码，在 Introduction 后单列第 2 节 Related Work。[英文 LaTeX 源码](StateLedger-Paper.tex) 自带图表和文献，使用 Libertinus Serif。在本目录执行 `latexmk -xelatex StateLedger-Paper.tex` 即可单独编译，无需中文字体。

中英文完整报告各 38 页。第 1 页给出摘要，第 2 页为可点击目录，第 3–21 页含研究设计、结果、局限与结论，第 22–37 页为附录 A–P，第 38 页列出文献。点击内页左上角的 STATELEDGER 可返回目录。摘要和海报可直接单独使用。

## 从哪开始

| 目的 | 入口 | 需要什么 |
|---|---|---|
| 汇报或现场演示 | 解压 `StateLedger-Team56.zip`，从 `index.html` 打开报告、摘要、海报、讲义和逐题查看器 | PDF 阅读器和现代浏览器，可断网使用 |
| 检验数字 | 当前仓库，或解压 `StateLedger-Reproduction.zip` 后进入与压缩包同名的目录 | Python 3.11 标准库，含 lzma |
| 收集新的独立复核 | 解压 `StateLedger-Review.zip`，表单与报告分开使用 | 现代浏览器，数据只在本机处理 |
| 修改研究与重新运行模型 | 复现包中的源码、数据、依赖与步骤记录 | 额外的项目环境、权重和外部数据，重新判分还需接口 |

三个压缩包在本机项目的 `results/delivery/` 中生成。Git 不保存整个运行目录。复现包中的 `REVISION` 指向打包时的提交。可在解压目录执行 `shasum -a 256 -c SHA256SUMS` 核验字节完整性。Python 标准库核查也会检查证据文件清单。散列可以发现文件变化，不能独立证明数据标注正确。

## 离线核查

下文命令都从仓库或复现包的根目录运行。已经装有 Python 3.11 时，可直接执行以下命令。无需激活虚拟环境、模型或密钥。

```bash
make -C docs/report verify
make -C docs/report trace

# 如果解压了带运行记录的复现包，或本地有相应原始结果
make -C docs/report verify-runs
```

没有 Make 时，第一条相当于依次执行下列十三行。对于完整复现包，可在第一、第二、第六、第八、第十一和第十三行末尾加 `--check-runs`。Windows 上可将 `python3.11` 替换为 `py -3.11`。保留原始换行和压缩字节。

```bash
python3.11 -S scripts/verify_report.py
python3.11 -S -m scripts.replay_trace
python3.11 -S -m scripts.audit_writers
python3.11 -S -m scripts.audit_boundaries --check
python3.11 -S -m scripts.audit_calendar_trial
python3.11 -S -m scripts.audit_policy
python3.11 -S -m scripts.audit_limits
python3.11 -S -m scripts.audit_store_views
python3.11 -S scripts/build_report_data.py --check
python3.11 -S -m scripts.check_storage
python3.11 -S -m scripts.audit_recovery
python3.11 -S -m scripts.recovery_costs
python3.11 -S -m scripts.audit_named_answers
```

1. 检查 [evidence](evidence/) 中各文件的 SHA-256、各方法的配对成员与分母。以对话或指定的外部样例簇为单位重新抽样，核对区间、配对检验、风险集合、资源消耗与补充实验。附加的运行检查会将主评测、受控续写及问句改写的关键记录与文件散列逐一对应。
2. 从 `primary-trace.jsonl.xz` 重放原评测 A 和复验 R。两组共 120 段、2,118 轮、1,571 题、九种方法的 14,139 条回答。检查保存的候选和复核结果、事实版本、每个轮次的读取、判决计数，以及部分对照与遮蔽复核结果。两组都附空候选补读的决策和问答。复验另附补充说明版 B3、四种记录视图与四种问句改写条件的回答，按题号核对。
3. 对照原始 Qwen 轨迹与 `phi-writers.jsonl.xz`，从最终版本重建逐轮状态。验证指标、损失分解和读取前的状态差异。第二个模型没有回答这些问题。
4. 检查有效日期边界。在同一次变化生效前一天和生效日分别查询旧值与新值，校验按日期范围和通报时间分组的计数。
5. 重算两种模型在配对时间表达实验中的逐条件结果，核验规则与显式时间信息的作用。
6. 核对只修改四操作写入提示时的样本、读写开销、版本、逐题标签以及各项差值。
7. 按[第 72 步](../steps/72-output-limit-protocol.md)重算达到生成上限的外部回答对正确数可能造成的影响，同时查看按题和按 STALE 整例改变判断的两种范围。它们不代表抽样置信区间。
8. 核对 R 中两种写入器及两种视图的 3,136 条判决、用量、五类问题构成与同一批对话内的交互差值。附加运行检查会逐条对照归档、原始预测与判分文件。
9. 将从证据重建的表格、图和摘要数字与 [generated](generated/) 内各个 TeX 片段逐字节比较。此步不要求 TeX 环境，也不会覆盖已发布片段。
10. 用临时 SQLite 库逐轮关闭并重开 A、R 的全部对话，逐条核对 27,844 个问题与轮次组合的读取结果。要保留演示数据库，另用 `python3.11 -S -m scripts.check_storage --database results/demo/replay.sqlite3` 写入新文件。见[示例与核查记录](../steps/76-sqlite-storage.md)。
11. 逐轮检查空候选补读，按 `sl_recover.txt` 的输入限制和原始补读结果重新执行，核对从未跟踪过的属性、误填和判分差异。
12. 根据四种写入方法的错误计数，重新求出改变误填权重时排序变动的位置。见报告附录 O。
13. 从逐轮候选独立重建仅补城市和雇主时的版本。核对每题输入指纹、判分、调用、token 以及与不限制属性时的逐题差异。

以上核查以已保存的模型输出和判决为起点。部分补充实验和两项外部实验从逐题标签或逐对话计数复算，并未在包中复刻远端模型、全部基准原文或每次推理的隐藏状态。

### 现场演示一个迟到的更新

```bash
python3.11 -S -m scripts.replay_trace --probe replication-19-p10 --through 13
python3.11 -S -m scripts.replay_trace --probe replication-19-p10 --through 14
python3.11 -S -m scripts.replay_trace --html
```

前两行分别返回系统在第 13 和第 14 轮后对 3 月 5 日雇主的判断。第 14 轮补报换职后，结果从 Orbital Freight 变为 Lumen Analytics。这里的轮次按数据中的 `turn` 字段计。最后一行在 `results/delivery/StateLedger-Trace.html` 生成单文件双语查看器。用浏览器打开，输入 `replication-01-p9` 可对照旧工作的回忆如何影响当前雇主，输入 `replication-19-p10` 可检查完整的迟报过程。

### 独立复核表

交付的是未填写的表格。两份问答表 `replication.html` 和 `test.html` 各含 180 条固定抽样。审阅者能看到问题、参考值、过期和干扰值，以及方法名已隐藏的回答。`messages.html` 只展示 705 条打乱的单轮用户发言，检查属性和粗类。**报告中尚无独立人工评分。** 需要另行验证时可使用这些表格，先独立提交，再查看分析包。

点击“记录并继续”后可导出进度。进度文件和完成文件均为 JSON。未完成的进度可在同一表单继续，计分仅接受完整文件。用下列命令重建空表或在评审结束后分析结果。最后一行中的文件名是示例。单人也可只传一个文件。

```bash
for task in replication test messages; do
  python3.11 -S -m scripts.review_packet "$task"
done
python3.11 -S -m scripts.review_packet replication --score reviewer1.json reviewer2.json
```

脚本同时报告每人和参考判定之间、两人彼此之间的一致率与 κ。发言表的参考为合成时间线，问答表的参考为原评分模型。分歧需要回到原问题复查。保留原始判断和后续裁定，不覆盖报告数字。[抽样与检查说明](../steps/69-masked-review-forms.md)包含评分细节。

## 证据与路径

A 表示早期原评测 `test`，R 表示事前锁定的新一轮同分布复验 `replication`。表中 `{s}` 替换为这两个文件名前缀之一。`results/` 是本机原运行路径，复现包只保留其中部分文件。`evidence/` 相对本指南所在目录。

| 问题 | 原始输入或运行目录 | 可分发的核查入口 |
|---|---|---|
| 数据、试跑与文本偏差 | `data/ledgerdial/{s}.jsonl`、`results/final_analysis/splits.json` | [预先约定](../steps/16-replication-protocol.md) · [文本复核](evidence/text-review.csv) |
| 主要结论、消融与成本 | `results/ledgerdial_{s}/`、`results/ledgerdial_{s}_cross/`、`results/ledgerdial_{s}_operations/` | `evidence/{s}-counts.csv`、配对表及 `{s}-sources.sha256` |
| 干扰前后与来源 | `results/final_analysis/{s}_preservation.json`、`{s}_versions.json` | [主轨迹](evidence/primary-trace.jsonl.xz) · [版本核查](../../scripts/audit_lifetimes.py) |
| 同一前文、不同结局 | `results/ledgerdial_contrast/` | [固定续写方案](../steps/26-paired-continuations.md) · [保持和变化](../steps/83-continuation-results.md) · [计算与配对](../../scripts/analyze_contrasts.py) |
| 问句变化与模板依赖 | `results/ledgerdial_wording/` | [改写协议](../steps/35-wording-protocol.md) · [新问法结果](../steps/84-wording-results.md) · [配对核算](../../scripts/analyze_wording.py) |
| 提问负载与计时 | `results/cache_benchmark/results.json` | [冷热计时](evidence/cache-timing.json) · [查询负载](../steps/47-query-costs.md) |
| 外部知识更新与 STALE | `results/transfer_lme/`、`results/transfer_stale/` | [外部比较](../../scripts/analyze_transfer.py) · [知识更新](../steps/85-lme-controls.md) · [STALE 与输出上限](../steps/89-stale-transfer-results.md) · [输入指纹](evidence/input-budget.json) · [知识更新错误](evidence/lme-failures.csv) |
| 遮蔽复核与旧值风险 | `results/final_analysis/judge_*.json`、`{s}_misuse.json` | [抽样与一致率](../../scripts/check_judge.py) · [全部风险题复核](evidence/stale-use-audit.csv) |
| 第二种模型与日历条件 | `results/ledgerdial_phi/`、`results/calendar_trial/` | [写入协议](../steps/62-writer-backbone-protocol.md) · [日历协议](../steps/64-calendar-protocol.md) · [日历结果](../steps/73-calendar-results.md) |
| 仅补充写入说明 | `results/ledgerdial_replication_policy/`、`results/ledgerdial_policy_phi/` | [干预条件](../steps/70-policy-only-protocol.md) · [写入结果](../steps/75-instruction-writing.md) · [同题原判优先](../steps/82-same-probe-grades.md) · [问答](../steps/86-policy-answers.md) · [题型](../steps/88-policy-breakdown.md) · [复算脚本](../../scripts/audit_policy.py) |
| 空候选时补读 | `results/ledgerdial_{s}_recovery/`、`results/ledgerdial_phi_recovery/` | [补读方案](../steps/77-empty-recovery-protocol.md) · [开发集限制](../steps/78-recovery-dev.md) · [写入结果](../steps/80-recovery-writing.md) · [两种错误的相对代价](../steps/81-recovery-costs.md) · [补读问答](../steps/91-recovery-answers.md) |
| 仅补城市和雇主的问答 | `results/ledgerdial_{s}_named_answers/` | [事后对照](../steps/93-named-answers.md) · [逐题复算](../../scripts/audit_named_answers.py) |
| 同一批对话上的开放与固定属性 | `results/ledgerdial_replication_views/` | [四条件协议](../steps/74-store-view-protocol.md) · [配对核算](../../scripts/audit_store_views.py) |

### 怎样读差值

每个配对比较对同一批对话取两方法分子之差，再除以该指标的总分母。主比较取 Selective 减去 B3。错误率差为负表示错误减少。重采样时每次抽取完整对话，保留同一段中的全部提问、检查和方法，重复 10,000 次，种子 0。95% 区间按分位数计算。外部知识更新中，共用会话或母题的条目合簇。STALE 的全部三项任务保留在同一案例内。详见报告第 5 节、附录 D 与各实验原始记录。

FIR 包含活动事实缺失和错误取值，同一遗漏也可能被检查多次。报告第 6 节按干扰事件，第 7 节按活动检查点，附录 G 按事实版本计数。PRO 把纠错和证据撤回合并，纯撤回另列。请先核对分母和样本范围，再引用比例。

## 重建版面

```bash
make -C docs/report tables
make -B -C docs/report
make -C docs/report posters
make -C docs/report preflight
```

- 第一行从已校验证据覆盖生成的 TeX 片段。正文和图注在 [sections](sections/) 中，两种语言使用相同数据。修改报告正文时编辑这些源文件。
- 第二行使用 latexmk、XeLaTeX、xeCJK、TikZ、Libertinus、Source Sans Pro、Source Code Pro 和 Fandol，生成两份技术报告及两份摘要。可使用完整的 TeX Live。只查看成品无需安装字体。
- 第三行生成印刷 HTML，并用 Node、Playwright 和 Chrome 导出四份 PDF 及英文 PNG 预览。运行前需让 Node 能解析 `require("playwright")`，可用环境变量 `CHROME_BIN` 指定 Chromium 系列可执行文件。不同浏览器和本机字体可能改变换行。
- 第四行需要另装 PyMuPDF。检查纸张、页数、字体嵌入、返回目录链接和分数所在页。按对应页逐一比较中英文版所有小数值的绝对值和出现次数，符号方向另看正文与表头。报告与讲义是 A4 竖版，海报为 841 × 594 毫米 A1 横版。按实际大小打印。
- 若系统命令名不同，可传 `PYTHON=/path/to/python3.11`、`NODE=/path/to/node`。渲染工具链和 PDF 元数据可能影响输出字节。引用发布文件的散列时请使用原件。

## 重新推理

本节仅限要重做实验的研究者。常规读者用前面的离线步骤即可。建议在独立项目副本中运行，保留原始记录。直接在带有旧缓存的环境执行可能复用旧结果。安装见[仓库首页](../../README.md)。模型实验使用 Apple Silicon 和 MLX。冻结的英文对话是输入，重新调用生成器会得到不同的语料。

### 复验主系统

模型需已在本地备好。以下例子在没有原运行的副本中创建复验预测，最后一行只统计待判分量。

```bash
HF_HUB_OFFLINE=1 .venv/bin/python -u scripts/run_ledgerdial_batch.py \
  --data data/ledgerdial/replication.jsonl --out results/ledgerdial_replication \
  --embed BAAI/bge-m3 --batch-size 12
.venv/bin/python scripts/eval_ledgerdial.py \
  --data data/ledgerdial/replication.jsonl --run results/ledgerdial_replication \
  --judge gemini-3.1-flash-lite --batch-size 24 --workers 1 --check-cache
```

Qwen3-4B-Instruct-2507 的 MLX 四位量化版本与 BGE-M3 详见 [input-budget.json](evidence/input-budget.json)。这是审计时解析出的本地快照，无法逐项反推全部早期缓存对应的权重。主实验基准代码为 `8c110a5`，复验协议固定于 `f9ca51d`。代码后来加入判决验证、时间核查、引用修复和可移植安装。参考[第 65 步](../steps/65-cite-historical-version.md)核对历史来源的差别。

若配置了 [JUDGE 接口](../../.env.example)，将 `--check-cache` 换为 `--min-interval 4.2` 可提交判分。它会发送问题、参考值及回答，可能产生费用。判分成功后再执行 `.venv/bin/python scripts/analyze_ledgerdial.py replication`。完整主实验、交叉对照、裁决策略与受控候选的具体命令分别在[第 41 步](../steps/41-replication-results.md)、[第 43 步](../steps/43-crossed-readers.md)、[第 39 步](../steps/39-gate-trial.md)、[第 56 步](../steps/56-candidate-results.md)。

### 外部检验

- [LongMemEval](https://github.com/xiaowu0162/LongMemEval) 使用 `data/raw/longmemeval/longmemeval_oracle.json` 的知识更新部分。先按照[早期实验记录](../steps/15-frozen-test60-longmemeval-and-final-posters.md)建立 `results/longmemeval_ku/`，以便对照相同回答的判分。然后使用 `scripts/run_transfer.py lme --phase main --batch-size 6`、`scripts/judge_lme_transfer.py` 和 `scripts/analyze_transfer.py lme`。
- [STALE 数据](https://huggingface.co/datasets/STALEproj/STALE) 放入 `data/raw/stale/T1_T2_400_FULL.json`，使用 [固定的 50 例](../../data/stale_subset50_seed0.json)。[官方评测代码](https://github.com/icedreamc/STALE/tree/ea7d391103a151927cd29d2f01d87597a782bdcb) 放在 `external/STALE/`。正式推理执行 `scripts/run_transfer.py stale --phase main --batch-size 12`。四个条件分别使用官方判分，见[运行说明](../steps/29-stale-control.md)。输入上限的修订见[第 66 步](../steps/66-transfer-inputs.md)。
- 上述脚本用项目环境的 `.venv/bin/python` 启动。要核对原数据、模型与输入长度，执行 `HF_HUB_OFFLINE=1 .venv/bin/python -m scripts.check_input_budget --check-runs`。外部原始文本与模型权重按各自发布方要求取得和使用。本项目不再分发。

### 从完整本机运行生成发布包

`scripts/export_evidence.py` 从本地运行和分析结果导出报告统计。重建需要所有补充实验、诊断结果、固定的复核标签与压缩轨迹。全套数据已保存在工作机，阅读包或复现包不具备所有原始输出。只需检查统计时不必执行导出。

运行 `make -C docs/report trace`，确认要分发的源码与文档已提交，再运行 `python3.11 -S scripts/package_release.py`。可附加 `--wheel path/to/stateledger-0.0.1-py3-none-any.whl`。打包器从指定 Git 路径和实验文件白名单取数，在临时目录中用待分发内容重建逐题查看器和空白复核表。它核对归档内容、提示词及 wheel 源码，并在 `results/delivery/` 写入清单。外部语料、个人提案修改、模型与缓存均不纳入。
