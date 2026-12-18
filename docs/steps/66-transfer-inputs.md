# Step 66：核对模型快照与外部输入，处理试跑中的回答截断

- 日期：2026-12-19
- 对应计划：PROJECT_PROPOSAL.md §5.2、§6.3–6.5，外部小样本与预算控制

## 目标

在评分前确认两个外部数据集能完整读取，记录输入、生成代价与失败情况。若原上限导致系统性中断，先对全部方法统一调整，再开始正式实验。

## 做了什么

- 新增 `scripts/check_input_budget.py`，只读本地的 Qwen 分词器和 BGE-M3，统计检索文本与原文对照的长度。保存当前实际解析到的两个快照、17 个资源文件及两项外部原始数据的 SHA-256。快照核对时间晚于主实验，不能从当前文件反推每个历史缓存生成时的权重。
- 为 STALE 将四种方法的上限统一调为每次回答 2,048 token，两个使用抽取的方法每次抽取 1,024 token。LongMemEval 沿用原设置，回答 160，抽取 512。固定用户发言、任务、模板、贪心解码和计划比较。保留空抽取及限长输出，记录达到上限的请求、重试与末次尝试，正式分析核对配置。
- 录入算力与缓存设置。限制 MLX 分配器的缓存上限为 512 MiB。更换运行上限时拒绝静默复写旧配置。

## 流程

先用 `1bbcd19` 版本运行首批技术检查，每项各取两个样例，含可回答与弃答各一题以及 STALE 两类各一例。只观察长度和完成情况，不评分。

```bash
HF_HUB_OFFLINE=1 .venv/bin/python -u scripts/run_transfer.py lme --phase pilot --batch-size 6
HF_HUB_OFFLINE=1 .venv/bin/python -u scripts/run_transfer.py stale --phase pilot --batch-size 10
mv results/transfer_stale_pilot results/transfer_stale_pilot_384
```

修改上限后先核对静态输入和既有方法的缓存重放，随后提交本步。

```bash
HF_HUB_OFFLINE=1 TOKENIZERS_PARALLELISM=false .venv/bin/python -m scripts.check_input_budget
cp results/final_analysis/input-budget.json docs/report/evidence/
HF_HUB_OFFLINE=1 .venv/bin/python -m scripts.check_input_budget --models-only
.venv/bin/python -m pytest -q
HF_HUB_OFFLINE=1 .venv/bin/python scripts/run_transfer.py lme --phase replay
```

## 结果

- `results/transfer_lme_pilot/` 七种条件共生成或读缓存 14 个回答，无达到上限的回答。最长输入 7,745 token。四个抽取会话均有有效抽取列表。共 25.32 秒，含缓存复用。
- `results/transfer_stale_pilot_384/` 总计 705.99 秒。100 个会话有 6 次额外抽取请求，1 个会话未得到有效列表。24 条回答有 11 条达到上限。RAG、开放账本、混合和完整用户发言分别为 2、2、3、4 条。完整用户发言条件实际输入 153,165 token，生成 1,858 token，最长输入 26,405。所有运行的 `timing.json` 和各条件 `answers.json` 分列时间、调用、写入与读取 token。
- `results/final_analysis/input-budget.json` 显示 A、R、LongMemEval、STALE 送入 RAG 的单条最长文本分别为 120、120、265、278 个 BGE token，没有达到 512 的裁剪线。LongMemEval 双方全文为 4,206 至 9,391 个 Qwen token，STALE 完整用户发言为 23,917 至 26,405，均可完整送入本地模型。输入长度不涉及记忆抽取时的字符裁剪。
- 151 项工作目录测试通过。新的两项测试覆盖限长重试、不同配置和被裁剪的 token 数。修改后 LongMemEval 的 RAG 与开放账本各 78 条回答仍与原始输出逐字相同。

## 踩坑记录

部分回答在列表或句子中间结束。截断数与方法相关，直接送判会混入回答长度的影响。所有方法在评分之前采用相同的新上限，再试跑原两例。另一次检查快照时，全量目录核对因模型说明与 Git 配置缺失失败，改为读取本地已解析的配置文件并逐一核对实际使用的权重、分词和模板文件。

## 遗留问题与下一步

再次运行上面的 STALE 试跑命令，然后按第 29 步执行全量任务。正式运行结束后以 `python -m scripts.check_input_budget --check-runs` 核对实际最大输入及总用量。达到上限只能作为疑似截断的指示，不直接推断答案是否正确。
