# Step 62：固定第二种模型的写入复核并用原模型验证

- 日期：2026-12-19
- 对应计划：PROJECT_PROPOSAL.md §6.1、§6.4–6.6，写入对照与适用范围

## 目标

检验写入和保留结果是否只会出现在 Qwen3-4B 上。本次为观察原实验后追加的机制检验。先固定相同的 R 组、三个写入策略、提示与统计规则，再让第二个模型接触数据。主实验和本项补充结果分开报告。

## 做了什么

- 选择 [Microsoft Phi-4-mini-instruct](https://huggingface.co/microsoft/Phi-4-mini-instruct) 的 [MLX 四位量化版](https://huggingface.co/mlx-community/Phi-4-mini-instruct-4bit/tree/ac1c269cb4222a4e136a3d09edad301056c1f36a)。输入为同一批 R 组 60 段、1,056 轮用户消息和日期。三个方法为 B3 自由写入、Never 直接执行和 Selective 按需复核。后两者共享抽取结果。
- `scripts/run_writer_trial.py` 复用批处理主实验的三个写入路径。保持模型内的提示、温度 0、重试和输出预算。M1 与裁决上限 512，B3 上限 384。所有输入删除问题列表并拦截任何非空回答请求。记录请求、token、重试、空对象、主字段类型错误和达到上限次数。没有问答、外部判分或检索。
- `scripts/audit_writers.py` 仅用标准库从最终版本重建逐轮状态。主要观察 Selective 减 B3 的活动事实错误率 FIR 和应更新未完成比例 MUR，同时报告严格匹配、空槽误填、每个版本的初始与终止错误、先对后错和干扰前都正确时的损失。比较 Never 的附加作用。配对重采样完整对话 10,000 次，种子 0。
- 复核 `data/ledgerdial/phi_manifest.json` 的固定版本和九个资源的 SHA-256。只下载配置、分词资源和权重，不执行模型仓库里的 Python 文件。模型与输出缓存均被忽略。

## 流程

先下载并核对公开资源。验证 Qwen 的原始缓存，再用 Qwen 已归档的独立逐轮记录交叉核对。

```bash
.venv/bin/python -c 'from scripts.run_writer_trial import verify_model; verify_model(True)'
.venv/bin/python -m scripts.run_writer_trial reference
python3.11 -S -m scripts.audit_writers --run results/ledgerdial_phi_reference
.venv/bin/python -m pytest -q
```

本步提交后使用 dev 的前三段只作加载、长度与格式检查，保留试跑结果。后续 R 组保持相同设置，不按效果调提示或删对话。除技术失败需要降低并发外，按以下命令运行。

```bash
HF_HUB_OFFLINE=1 .venv/bin/python -u -m scripts.run_writer_trial pilot --batch-size 12
HF_HUB_OFFLINE=1 .venv/bin/python -u -m scripts.run_writer_trial main --batch-size 12
python3.11 -S -m scripts.audit_writers --run results/ledgerdial_phi
```

## 结果

`results/ledgerdial_phi_reference/` 是 Qwen 写入重放。180 个方法与对话组合的完整版本、账本审核和逻辑写入成本都与原运行一致。原模型的 1,056 次抽取、1,056 次四操作选择和 107 次按需裁决均无格式重试。再次从 `results/final_analysis/ledgerdial_phi_reference.json` 核对 FIR 错误为 259/2,042 和 511/2,042，MUR 为 31/239 和 79/239。138 项测试通过。第二个模型尚未参与推理。

## 踩坑记录

如果直接沿用问答总分，差异会同时涉及读取器、生成风格和判分。本项删除问答阶段，把检查范围限定在写入和保留。相同文件名的模型可能对应不同权重，采用仓库版本和文件校验值共同锁定。

## 遗留问题与下一步

两款小型模型的比较不能推断任意骨干的结果。不同模型在相同提示下可能有不同格式遵从度，因此保留失败并报告。没有生成答案，不能从这一项推断第二种模型的旧值误用率或问答准确率。
