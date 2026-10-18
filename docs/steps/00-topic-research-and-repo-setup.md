# Step 00：选题、调研与仓库初始化

- 日期：2026-10-18
- 对应计划：开题前的准备工作（PROJECT_PROPOSAL.md 第 1 周之前）

## 目标

从课程题目列表中选出一个与 Agent 或大模型算法相关、有公开数据和环境、适合写进简历的题目，完成相关工作调研和项目方案，并把仓库整理成可以开始写代码的状态。

完成标准：
- 题目确定；
- 方案文档完整；
- 仓库里有协作约定（AGENTS.md）和通俗介绍（STORY.md）；
- 完成第一次提交。

## 做了什么

- `docs/Project_Topics.md`：课程原始题目列表，从原工作目录移入。
- `docs/PROJECT_PROPOSAL.md`：完整方案，包括 17 篇相关工作的内容、原理和用法、StateLedger 方法、LedgerDial 数据集、实验与消融、工程结构、时间线、风险。从原工作目录移入。
- `docs/STORY.md`：用"小林和助手"的故事讲清楚项目要解决什么问题、怎么解决、怎么评测。
- `AGENTS.md`：协作约定，规定一步一文档、一步一提交、代码风格和不提交的内容。
- `docs/steps/README.md`、本文件：步骤记录的索引和第一篇记录。
- `README.md`、`.gitignore`、`.env.example`：仓库基础文件。

## 流程

1. **筛选题目**。通读 `Project_Topics.md` 里的 90 个题目，筛出与 Agent 或大模型相关的候选：HJ06–HJ15、XJ04–XJ15、SP06、SP07、DH09、LZ08、LZ12。
2. **初步检索**。按方向检索 2025–2026 年的论文和开源项目，看每个方向有没有现成的数据或环境：
   - Agent 记忆：MemoryAgentBench、LongMemEval；
   - 小模型 SWE agent：SWE-Gym、SWE-smith、mini-SWE-agent；
   - 工具检索：ToolRet、LiveMCPBench；
   - Thinking with Images：DeepEyes、MED；
   - 长程 agent 的 token 效率：VeriHarness、Long-Horizon-Terminal-Bench。
3. **对比选择**。综合"数据和环境是否现成""算力需求""简历含金量"三点，选了 **XJ10 Agent 记忆更新**，并吸收 HJ12 的结构化记忆设计。
   - SWE agent 和多模态 RL 两个方向价值高，但算力门槛高（DeepEyes 官方推荐 7B 模型用 32 卡），列为备选。
4. **深入调研**。逐篇阅读 arXiv HTML 全文或项目主页：
   - 评测：LongMemEval、MemoryAgentBench、STALE、Supersede；
   - 系统：Mem0、Zep/Graphiti、LightMem；
   - 冲突消解与 RL：2606.01435、TOKI、Memory-R1、Mem-α；
   - 评测方法：MemDelta、EvalMem、Memory Trust Gap、MemTrapBench、MemFail。
   
   同时确认了 STALE 的代码（`icedreamc/STALE`）和数据（HF 上的 `STALEproj/STALE`，400 行，CC BY 4.0）都已公开。
5. **重新定位方案**。最初设计的"依赖感知失效传播"与 STALE 中的 CUPMem 高度重合。因此改为强调 CUPMem 没覆盖的部分：
   - 开放 schema；
   - 撤回、历史、假设、第三方这几类"不该覆盖"的情形；
   - false invalidation（过度更新）指标；
   - 针对 IPA 的状态简报；
   - 写入成本。
6. **写文档**。依次完成 PROJECT_PROPOSAL.md、STORY.md、AGENTS.md 和本步骤记录。
7. **整理仓库并提交**。把文档移进 git 仓库，添加 `.gitignore`、`.env.example`、`README.md`，提交为 `step 00`。

## 结果

- 选题：XJ10 + HJ12。方法名 StateLedger，自建数据集名 LedgerDial。
- 主要外部评测：STALE（400 例）、MemoryAgentBench FactConsolidation、LongMemEval-S knowledge-update（78 题）。
- 最强 baseline：CUPMem，在 STALE 上 overall 68.0，以 GPT-4o-mini 为 backbone。
- 尚无实验结果。

## 踩坑记录

- **仓库嵌套在子目录里**。用 GitHub 创建仓库后，git 仓库实际位于 `StateLedger/StateLedger/`，外层 `StateLedger/` 不是 git 仓库，而方案和题目文件都放在外层。
  - 解决：把两份文档移进内层仓库的 `docs/`。之后**一律在内层目录工作**，外层目录只剩一个 `.DS_Store`，可以忽略或删掉。
- **仓库还没有配置 remote**（`git remote -v` 为空）。提交只在本地；需要推送时，先在 GitHub Desktop 里 Publish，或手动 `git remote add origin ...`。
- **`.DS_Store` 出现在未跟踪文件中**。已加入 `.gitignore`。
- **方案与最新论文撞车**。最早的方案没查到 STALE（2026 年 5 月）。深读后发现 CUPMem 已经做了写入时裁决和传播，必须重新找差异点。
  - 教训：确定创新点之前，要先找到"最接近的工作"并读全文，不能只看摘要。
- **二手来源数字不一致**。检索结果里的博客和综述对同一模型的分数说法不一，例如 Qwen3-Coder-Next 在 SWE-bench 上有 70.6% 和 42.8% 两种说法；LightMem 不同 arXiv 版本报告的提升幅度也不同。
  - 解决：方案中只引用原论文的数字，并标注版本风险。
- **部分资源没找到官方链接**：Memory-R1 的代码仓库；MemDelta、EvalMem 的代码。方案中已标为"未核实"。
- **Zotero MCP 连接失败**，没能用上本地文献库，改用网页检索。对结果没有影响。

## 遗留问题与下一步

- `docs/Project_Topics.md` 是课程材料，含有老师姓名。如果仓库要公开，考虑在 push 前移除。
- A-MEM、MemGPT、LoCoMo 的细节来自已有知识，本次没有重新抓取原文，写报告前要复核。
- 下一步（Step 01）：搭最小代码骨架（LLM 客户端 + 缓存 + token 计数），用 `STALE` 官方脚本跑通"裸 backbone"和 CUPMem 在 50 个样本上的评测，确认判分流程和成本。
