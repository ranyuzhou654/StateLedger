# StateLedger：面向事实生命周期的 LLM Agent 记忆系统

> AIMS5701 课程项目方案，选题为 **XJ10 Agent Memory Updates**，并吸收 **HJ12 Structured Memory for Long-Horizon Agents** 的设计。
> 调研日期：2026-10-18。文中数字均来自原论文（arXiv HTML 或摘要页）。引用前请核对版本：部分论文有多个 arXiv 版本，数字可能不同。

---

## 0. TL;DR

- **问题**：agent 在长期多轮交互中会**用到已经过期的记忆**。2026 年的多项工作表明，这个问题远没有解决：
  - STALE 上最好的模型 overall 只有 55.2%。挂上 Mem0、A-MEM、Zep 后，大多数系统甚至不如不加记忆的 backbone。
  - MemoryAgentBench 的 FactConsolidation 多跳题，几乎所有方法都在 7% 以下。
- **已有最强方案 CUPMem**（STALE 论文提出）也有明显短板：
  1. 依赖**预先固定的 10 域 schema**；
  2. 只考虑"隐式冲突"，**没有处理显式撤回（retraction）、历史叙述、假设或他人陈述**这类"不应覆盖"的情形；
  3. Implicit Policy Adaptation 维度只有 32%/43%；
  4. 不报告写入成本。
- **本项目**提出 StateLedger，把记忆当作一个**双时态（bitemporal）的事实账本**，包含五个部分：
  - (M1) 写入时先做**话语行为分类**，判断这句话是断言、更新、撤回、历史、假设还是第三方，再决定如何改账本；
  - (M2) 开放 schema 的**依赖感知失效传播**；
  - (M3) 读取时**证据抽取与确定性策略执行分离**，加上前提校验；
  - (M4) 按需触发裁决，控制写入成本；
  - (M5，可选) 用 **GRPO** 在小模型上训练写入策略，奖励同时惩罚"误用旧值"和"误杀仍有效的事实"。
- **评测**分三层：
  - 课程要求的自建可控数据集（XJ10 规格，并做扩展）；
  - STALE、MemoryAgentBench-FactConsolidation、LongMemEval 的 knowledge-update 子集，三者都有公开数据；
  - 按 MemDelta 的要求控制混杂变量：backbone 和 embedding 固定，并报告写入成本。

---

## 1. 选题要求与问题定义

### 1.1 课程题目要求（原文要点）

| 来源 | 要求 |
|---|---|
| XJ10 | 显式管理事实的有效性，减少 agent 在多轮对话中误用过期信息。事实限于虚构用户的少数属性，如地址、饮食偏好、会议时间。Baselines：B0 固定长度最近对话，B1 rolling summary，B2 向量检索记忆。改进方向：记忆表示为 (entity, attribute, value, temporal semantics, status, source)，写入时检测冲突和撤回，读取时过滤无效事实。数据：20 dev 和 60 test 段对话，每段 20–40 条消息，覆盖新增、多次修改、撤回、历史叙述。指标：当前事实准确率、过期值误用率、撤回后给出旧值的比例、来源匹配率、调用成本。 |
| HJ12 | 记忆系统要区分 stable facts、current goals、completed actions、unresolved issues、supporting evidence。要设计 write、retrieval、invalidation 三类策略。对比 full history、sliding window、rolling summary，测试任务需包含"早期信息仍然关键"和"早期信息已被显式取代"两种情况。 |

### 1.2 形式化

一段对话是消息序列 $\{u_1,\dots,u_T\}$，每条消息带时间戳。记 $s_t$ 为截至时刻 $t$ 的**真实用户状态**，即一组 (entity, attribute) → value 的映射。记忆系统维护内部状态 $\mathcal{M}_t = \text{Write}(\mathcal{M}_{t-1}, u_t)$。给定查询 $q$，系统给出回答 $a = \text{Read}(\mathcal{M}_T, q)$。

查询分为几类：
- **当前值**：问 $s_T$ 中某个属性；
- **历史值**：问 $s_\tau$（$\tau<T$）中某个属性；
- **撤回探测**：问一个已被撤回、没有新值的属性，正确回答是"未知 / 已取消"；
- **错误前提**：查询本身预设了过期状态，例如"既然你还住北京……"，系统应纠正这个前提；
- **隐式策略**：请求不提属性，但安全的回答依赖当前状态，例如"推荐一家午餐店"依赖用户当前所在城市和饮食偏好。

**两类错误要同时考虑：**
- **Stale misuse（欠更新）**：回答用了已失效的值。这是现有工作主要关注的。
- **False invalidation（过度更新）**：把仍然有效的事实错标为失效。例如用户说"我以前是素食者"，系统据此把当前饮食改成"非素食"，但用户并没有说现在改了；又如用户转述朋友搬家，被当成用户自己搬家。**现有 benchmark 基本不测这一类，这是本项目的切入点之一。**

---

## 2. 相关工作详解：内容、原理与我们如何利用

### 2.1 评测基准

#### (1) LongMemEval（ICLR 2025）
- **内容**：500 道人工编写的问题，考察五种能力：信息抽取、多会话推理、时间推理、**知识更新**、拒答（abstention）。共 7 种题型，其中 knowledge-update 有 78 题。历史长度可配置：LongMemEval-S 每题约 115k tokens，-M 约 500 个会话、1.5M tokens。
- **原理**：
  - 证据会话由"用户属性本体"生成，再混入 ShareGPT、UltraChat 和模拟对话作为干扰，经人工过滤编辑。
  - 用 GPT-4o 判分，论文报告与人工的一致率在 97% 以上。
  - 论文把记忆系统拆成 indexing → retrieval → reading 三阶段、四个控制点（value / key / query / reading strategy），并提出几项优化：
    - 按轮次拆会话（session decomposition）；
    - 用抽取出的事实扩展索引键，recall@k +9.4%、准确率 +5.4%；
    - 时间感知的查询扩展，时间推理题 recall +6.8% 到 11.3%；
    - Chain-of-Note 结构化阅读，最多 +10 分。
- **我们如何用**：
  - **评测**：用 LongMemEval-S 的 knowledge-update 78 题和 temporal-reasoning 子集，衡量真实分布下的更新能力。
  - **方法**：B2 向量检索 baseline 采用论文推荐的"按轮次拆分 + 事实扩展键"，把 baseline 做强，避免和弱 baseline 比较。
  - **数据**：自建数据集的干扰会话可以从 LongMemEval 的干扰池采样（MIT 许可）。
- 资源：[github.com/xiaowu0162/LongMemEval](https://github.com/xiaowu0162/LongMemEval)

#### (2) MemoryAgentBench（ICLR 2026）
- **内容**：考察四种能力：Accurate Retrieval、Test-Time Learning、Long-Range Understanding、**Selective Forgetting**。Selective Forgetting 即 README 里的 Conflict Resolution，对应数据集 **FactConsolidation**，分单跳 FC-SH 和多跳 FC-MH。
- **原理**：
  - FactConsolidation 取 MQuAKE 的反事实编辑对（真事实，加一个矛盾的改写），**改写后的新事实总在后面**。
  - 多对事实拼成 6K、32K、64K、262K 长度的上下文，按 512 token 切块，以模拟对话的方式逐块注入，最后统一提问（"inject once, query multiple times"）。
  - 每条事实带序号，prompt 明确告诉模型"序号越大越新"。
- **关键结果**（Selective Forgetting 表）：
  - GPT-4o-mini 长上下文：SH 45 / MH 5；
  - Mem0：18 / 2；Zep：7 / 3；HippoRAG-v2：54 / 5；
  - GPT-5-mini 长上下文最好，78 / 28。
  - 论文结论是多跳冲突**几乎所有方法都失败**。
- **我们如何用**：
  - **评测**：在 FC-SH 和 FC-MH 上与已发表结果对比。数据在 HF 的 `ai-hyz/MemoryAgentBench`，会自动下载。
  - **注意**：这个数据集有显式序号，属于"简单冲突"。它能检验我们的 M3 确定性策略，但区分不出 M1 的价值，所以只能作为补充评测。
- 资源：[github.com/HUST-AI-HYZ/MemoryAgentBench](https://github.com/HUST-AI-HYZ/MemoryAgentBench)（MIT，内置 mem0、letta、cognee、hipporag 的运行脚本）

#### (3) STALE（arXiv 2605.06527，2026.05）⭐ 与本项目最接近的工作
- **内容**：研究**隐式冲突**，即新观察让旧记忆失效，但没有任何语句显式否定旧记忆。分两类：
  - **Type I 同指冲突**：同一属性出现不相容的新值。例如用户说住西雅图，后来在给波特兰的公寓开通水电。
  - **Type II 传播冲突**：上游属性变化导致下游信念失效。例如家里出现只在干热地区才有的蝎子，暗示用户已经不住波特兰。
- **三个探测维度**：
  - **SR**（State Resolution）：直接问旧状态是否还成立；
  - **PR**（Premise Resistance）：查询预设了旧状态，模型需要拒绝这个前提；
  - **IPA**（Implicit Policy Adaptation）：自然的请求，安全的回答依赖新状态。
- **规模**：400 个场景、1200 个 query，覆盖 104 个细粒度属性、10 个大类。每个实例含 50 个会话的 haystack，最长约 150K tokens。
- **数据构造原理**：
  1. LLM 生成 persona 和旧观察；
  2. 一个 "Logic Attacker" 在时间间隔后生成新观察；
  3. 严格的 LLM judge 检查合理性、确实构成冲突、确实是隐式的；
  4. 人工专家逐条审校；
  5. 包装成多轮会话，嵌入 LongMemEval 的干扰会话。
  
  判分用 Gemini-3.1-flash-lite，与人工一致率 95.8%。
- **关键结果**：
  - Gemini-3.1-pro overall 55.2%，GPT-5.4 15.7%，GPT-4o-mini 8.7%，Qwen3.5-9B 14.6%，Qwen3.5-27B 31.3%。
  - 记忆框架（均以 GPT-4o-mini 为 backbone）：LightMem 17.8，Mem0 8.3，Zep 6.0，A-MEM 5.1。**多数记忆框架没有超过裸 backbone。**
  - **PR 是最弱的维度**：Gemini-3.1-pro 在 Type I 上 SR 92，PR 只有 30。
  - Type II 普遍比 Type I 难。
  - **"识别 ≠ 应用"**：Qwen3.5-27B 在 Type I 上 SR 76，IPA 只有 39。
  - LightMem 诊断：写入时，60.5% 的新证据把旧条目召回进了 top-3，但只有 3.3% 被标记为需要更新。作者称之为 **current-state adjudication gap**。
- **CUPMem 原理**：
  1. **写入侧信念更新**：从新会话中抽取状态更新候选，由 LLM 裁决器给每条旧记忆打 KEEP / STALE / REPLACE / UNKNOWN 标签，旧条目归档而不删除。
  2. **拓扑触发的传播**：候选范围分三层，直接命中的域、常识外推的相邻域、有界的全局 top-k。
  3. **受约束读出**：先分析查询意图和预设状态；校验器给前提打 SUPPORTED / OUTDATED / UNRESOLVED；只用 ACTIVE 条目组织答案。
  
  schema 是**预定义的两级结构**：10 个状态域，每个域下有 single 或 multi 基数的槽位。结果：GPT-4o-mini 上 overall 68.0（SR 91/89，**PR 78/75，IPA 32/43**）。
- **我们如何用**：
  - **评测**：STALE 是主评测之一。数据为 [HF: STALEproj/STALE](https://huggingface.co/datasets/STALEproj/STALE)，CC BY 4.0，400 行，字段有 `M_old`、`M_new`、`probing_queries{dim1,dim2,dim3}`、50 个 `haystack_session`、`type`。
  - **baseline**：CUPMem 是最强 baseline，代码在 [github.com/icedreamc/STALE](https://github.com/icedreamc/STALE)（MIT，含 `cup_mem/` 和评测脚本）。
  - **借鉴**：KEEP/STALE/REPLACE/UNKNOWN 标签、UNKNOWN_CURRENT 状态、前提校验器。
  - **差异化**：
    1. 开放 schema，不需要预定义域；
    2. 覆盖撤回、历史、假设、第三方这类**不应覆盖**的情形，并测量 false invalidation；
    3. 专门改进 IPA，这是 CUPMem 最弱的维度；
    4. 报告写入成本，并用按需触发降低成本。

#### (4) Supersede（arXiv 2606.27472，2026.06）
- **内容**：在 LongMemEval knowledge-update 的 oracle 设置下，把全上下文换成 agent 自己维护的**有界笔记**（默认 300 字符），准确率显著下降：gpt-4.1-mini 82 → 63，gpt-5.4 92 → 77。作者认为问题出在"记忆维护"而非理解。历史长度扩大约 24 倍时准确率从 68% 降到 28%，给更多记忆容量也没有改善。
- **原理**：发布了一个 RL 环境，基于 verifiers 的 MultiTurnEnv。训练数据来自程序生成的模板时间线，6–8 个会话，其中一个事实后来被取代。奖励是"最终答案包含当前值"，用程序化匹配，不用 LLM judge。**环境里有 stale 惩罚项，但实验中权重设为 0。** 训练用 Qwen2.5-3B + LoRA（r=32）+ GRPO（group 8，无 KL），4 张 A10G。真实 held-out 集上从 9.0% 提升到 16.7%（单次运行）。
- **我们如何用**：M5 的 RL 部分**直接基于这个环境的设计**。改进点是：打开 stale 惩罚，加入 false-invalidation 惩罚，并把动作空间从"重写自由文本笔记"改成"对结构化账本执行操作"。论文作者自己指出程序生成的课程会饱和，我们用 STALE 风格的隐式样本加以补充。
- 资源：[github.com/Vrin-cloud/supersede](https://github.com/Vrin-cloud/supersede)

#### (5) LoCoMo（ACL 2024，补充了解）
- 10 段长对话，每段约 300 轮、26K tokens，每段约 200 个 QA，分 single-hop、multi-hop、temporal、open-domain、adversarial 五类。它是 Mem0、Memory-R1、A-MEM 的主评测。**它不专门测更新**，本项目只在需要和 Mem0 / Memory-R1 对齐数字时使用。

### 2.2 记忆系统（baseline 与设计借鉴）

#### (6) MemGPT / Letta（2023–）
- **原理**：把 LLM 当操作系统。上下文窗口是"内存"，外部存储是"磁盘"；core memory 常驻，archival 和 recall memory 通过 function call 换入换出。记忆编辑由 LLM 自行调用工具完成。
- **局限**：没有显式的事实有效期，更新完全依赖 LLM 的自主判断。MemoryAgentBench 上 Selective Forgetting 为 28 / 3。
- **我们如何用**：作为"agent 自管理记忆"的代表，与 Supersede 的结论对照。MemDelta 也发现 agent 自管理记忆（42%）不如普通检索（47%）。不作为主 baseline。

#### (7) Mem0（arXiv 2504.19413）
- **原理**：
  - **抽取阶段**：输入是对话摘要、最近 10 条消息和新的消息对，LLM 抽取候选事实。
  - **更新阶段**：对每个候选事实检索 top-10 相似记忆，LLM 通过 tool call 选择 **ADD / UPDATE / DELETE / NOOP**。
  - 图版本 Mem0^g 把冲突关系**标记为无效而不删除**，保留历史。
  - LoCoMo 上 J=66.9（图版本 68.4），全上下文 72.9；p95 延迟比全上下文低约 91%。
- **局限**：
  - DELETE 会丢掉历史，问不了"以前是什么"；
  - 冲突判断完全交给一次 LLM 调用，没有状态语义；
  - STALE 上只有 8.3，MemoryAgentBench Selective Forgetting 为 18 / 2。
- **我们如何用**：作为 **B3 baseline**，用开源版 `mem0ai/mem0`。它的 ADD/UPDATE/DELETE/NOOP 也是我们操作集合的起点，我们把它扩展为带状态迁移的操作，见 §4.3。

#### (8) Zep / Graphiti（arXiv 2501.13956）⭐ 双时态模型的来源
- **原理**：三层时序知识图谱：episode 层保存原始消息、entity/semantic 层保存实体和事实边、community 层保存聚类摘要。**每条事实边有四个时间戳**：
  - `t_valid`、`t_invalid`：事实在真实世界中成立的区间；
  - `t'_created`、`t'_expired`：系统写入和失效这条记录的时间。
  
  新边到来时，LLM 与语义相关的旧边比较；如果时间重叠且矛盾，就把旧边的 `t_invalid` 设为新边的 `t_valid`。检索结合余弦相似度、BM25 和 BFS，再用 RRF、MMR 或 cross-encoder 重排。
- **结果**：
  - LongMemEval-S 上，gpt-4o 从全上下文 60.2 提升到 71.2，延迟降低约 90%。
  - knowledge-update 题：gpt-4o-mini 下反而略降（76.9 → 74.4），gpt-4o 下上升（78.2 → 83.3）。
  - 但 STALE 上只有 6.0，MemoryAgentBench Selective Forgetting 为 7 / 3。
- **局限**：只有"同实体对之间的边"才会比较冲突，**跨属性的传播冲突（STALE Type II）看不到**；图的体量很大，Mem0 论文报告超过 600K tokens。
- **我们如何用**：**直接采用双时态字段设计**，用来区分"事实何时为真"和"系统何时得知"。这样能正确回答历史和 as-of 类问题，也能处理延迟告知（"我上个月其实就已经搬了"）。可选作 baseline，开源 `getzep/graphiti`。

#### (9) A-MEM（NeurIPS 2025，arXiv 2502.12110）
- **原理**：Zettelkasten 式笔记。每条记忆有内容、关键词、标签、上下文描述和链接；新记忆到来时自动与相关笔记建链，并"演化"更新旧笔记的属性。
- **局限**：只做语义链接，没有有效性语义。STALE 上 5.1。
- **我们如何用**：借鉴"写入时建链"的思路来构造 M2 的依赖边，但边的类型是"蕴含 / 依赖"，不是"相似"。

#### (10) LightMem（ICLR 2026，arXiv 2510.18866）
- **原理**：参照 Atkinson–Shiffrin 记忆模型分三级：感觉记忆做轻量压缩和过滤；短期记忆做按主题的分组和摘要；长期记忆采用 **sleep-time update**，在线只做带时间戳的软写入，离线再去重、重组、抽象。论文报告 token 和 API 调用减少一到两个数量级（不同版本数字不同）。
- **结果**：STALE 上记忆框架中最好（17.8），但诊断显示写入时几乎不标记更新。
- **我们如何用**：
  1. 作为可选 baseline，开源 `zjunlp/LightMem`；
  2. 借鉴"在线软写入 + 离线整理"的成本思路，形成 M4 的按需裁决和惰性传播。

### 2.3 冲突消解方法

#### (11) Reliable Post-Retrieval Assembly for Agent Memory（arXiv 2606.01435，v1 标题为 "Don't Ask the LLM to Track Freshness"，workshop）
- **原理**：作者认为冲突消解失败主要出在**检索之后的答案组装**，因为语义过滤、冲突消解、旧事实抑制和输出写作都塞进了一次生成。方法是：
  1. LLM 只负责抽取匹配的候选事实；
  2. 由确定性的 Python 代码执行 `max(serial)`；
  3. 多跳时逐跳执行（Chain-Aware Resolution）。
- **结果**：
  - FactConsolidation 单跳上，gpt-4o-mini 平均 78.0（同等检索下 LLM 判断为 67.2，262K 处差距 +21）；gpt-4o 为 94.8。
  - 多跳上，gpt-4o-mini 30.2，gpt-4o 51.5。
  - **但在 LongMemEval knowledge-update（n=45）上只有 57.8，LLM 判断为 64.4，差异不显著。** 失分集中在 Yes/No、历史类和聚合类问题。作者也承认方法依赖显式版本号。
- **我们如何用**：M3 读取路径采用"证据抽取 → 确定性策略执行"的两阶段结构。我们的扩展是：在**有状态语义的账本**上执行策略（current、as-of、history、unknown），而不是只看序号。这正好补上它在历史类和隐式更新上的失分。代码在 [github.com/cvikasreddy/memory-conflict-resolution](https://github.com/cvikasreddy/memory-conflict-resolution)。

#### (12) TOKI（arXiv 2606.06240）
- **原理**：把冲突消解看成**写入时的并发控制**。它把生产系统里常见的四种策略（last-writer-wins、按证据加权合并、等待确认、按规则）统一成双时态算子族，每个算子声明前置条件和 provenance，失败一方的事实保留在审计行（audit row）里。论文证明：只要 LLM judge 在写入路径上又不记录日志，就可能出现重放不一致、信念漂移、审计擦除三种异常。
- **我们如何用**：
  - 工程上**不删除任何记录**，每次状态迁移都写一条带原因和证据的审计日志，满足 XJ10 的"来源匹配率"指标，也便于错误分析；
  - LLM 裁决结果按输入哈希缓存，保证实验可重放。
  
  我们不做它的形式化证明。代码在 [github.com/ZenAlexa/toki-bitemporal-memory](https://github.com/ZenAlexa/toki-bitemporal-memory)。

### 2.4 RL 训练记忆操作

#### (13) Memory-R1（ACL 2026，arXiv 2508.19828）
- **原理**：两个 agent。Memory Manager 根据新信息和检索到的记忆输出 ADD/UPDATE/DELETE/NOOP 和更新后的内容；Answer Agent 从 60 条检索结果中先"蒸馏"出相关条目，再回答。
  - Manager **没有操作标签**，奖励是"冻结的 Answer Agent 在更新后的记忆上回答"的 exact match。
  - 训练数据只有 LoCoMo 的 152 个 QA，框架为 VERL，PPO 和 GRPO 都试过，硬件为 4×H100。
- **结果**：LoCoMo 上 LLaMA-3.1-8B + GRPO 达到 F1 45.0 / J 62.7，Mem0 为 J 约 53。零样本迁移到 LongMemEval 为 J 55–58。消融显示 RL 训练的 Manager 贡献约 8 个 J 点。
- **我们如何用**：M5 的奖励设计参考"冻结回答器 + 结果奖励"，但加上**过程奖励**。我们的数据由程序生成，知道每一步正确的状态迁移，可以直接奖励操作是否正确，信用分配比纯结果奖励好得多。代码链接未在论文页面中确认。

#### (14) Mem-α（arXiv 2509.25911）
- **原理**：用 RL 训练 agent 构建 core、semantic、episodic 三类记忆，奖励来自下游 QA 准确率。在最长 30k tokens 的样本上训练，能泛化到 400k 以上。（作者与 MemoryAgentBench 同组。）
- **我们如何用**：作为相关工作引用。它说明在短样本上训练写入策略可以泛化到长上下文，支持我们"用短的程序生成对话训练、在长 haystack 上测试"的设定。

### 2.5 评测方法论（避免"假提升"）

#### (15) MemDelta（arXiv 2606.29914）
- **发现**：
  - 只换 embedding 模型，准确率就能变化 6.2pp；
  - Mem0 比 MiniLM-RAG 高 11pp，但比云端 embedding 的 RAG 低 1.2pp；
  - 模型间的排序会反转；
  - Mem0 在部分题型上与 RAG 持平，但成本约 50 倍。
- **建议**：固定 embedding；按模型族分层报告；在归因于架构之前先报告写入成本。
- **我们如何用**：作为实验规范，见 §6.4。**所有方法共享同一个 backbone、同一个 embedding、同一个 judge**，并单独报告写入和读取两侧的 token。

#### (16) EvalMem（arXiv 2609.22231）
- **原理**：把失败归因到 encoding（是否存下了）、retrieval（是否取回了）、generation（给 oracle 证据能否答对）三层。LoCoMo 上 retrieval 是最常见的失败层（22.1%）。
- **我们如何用**：错误分析采用这个分层，并加一层 **adjudication**（存下了，但状态判错了），对应 STALE 所说的 adjudication gap。

#### (17) The Memory Trust Gap（arXiv 2609.01852）与 MemTrapBench（arXiv 2608.20202）
- **Memory Trust Gap**：在 Qwen3 0.6B–8B 上，模型会**过度信任过期记忆**；"带新日期的旧值"更容易骗过大模型；对小模型而言，**只有在写入前就消解冲突**才能恢复准确率，暴露元数据不够。
- **MemTrapBench**：即使检索到的记忆准确且相关，也可能误导当前推理（Reasoning Fixation、Belief Distortion）。所有记忆策略都不如不用记忆。
- **我们如何用**：
  - Memory Trust Gap 的结论支持我们**写入时消解冲突**，而不是"把所有版本都给模型、让模型自己挑"，尤其是小模型 backbone。
  - MemTrapBench 提醒我们在 IPA 中**只注入与请求相关的当前状态**，而不是把整个账本塞进上下文。

### 2.6 一张表总结用法

| 工作 | 角色 | 具体用法 |
|---|---|---|
| STALE | 主评测、最强 baseline、设计借鉴 | 400 例 SR/PR/IPA；运行 CUPMem；借鉴 STALE/UNKNOWN 状态和前提校验 |
| MemoryAgentBench | 评测 | FC-SH/MH，与 2606.01435 和已发表表格对比 |
| LongMemEval | 评测、干扰池、baseline 设计 | KU 78 题和时间推理题；干扰会话；强 RAG baseline |
| Supersede | RL 环境 | M5 基于其 GRPO 设定改造 |
| Mem0 | baseline | B3；操作集合的起点 |
| Zep/Graphiti | 设计来源、可选 baseline | 双时态字段 |
| A-MEM / LightMem | 设计借鉴、可选 baseline | 写入时建链；惰性整理 |
| 2606.01435 | 设计借鉴 | M3 两阶段读取 |
| TOKI | 工程规范 | 不删除、审计日志、裁决缓存 |
| Memory-R1 / Mem-α | 设计借鉴 | M5 奖励与泛化设定 |
| MemDelta / EvalMem | 实验规范 | 控制变量、分层归因 |

---

## 3. 研究空白与本项目定位

| 维度 | Mem0 / Zep / A-MEM | 2606.01435 | CUPMem | Supersede | **StateLedger（本项目）** |
|---|---|---|---|---|---|
| 状态语义 | 无（Zep 有时间区间） | 只有序号 | ACTIVE/STALE/UNKNOWN | 自由文本笔记 | active / superseded / retracted / unknown_current，加双时态 |
| Schema | 开放 | 无 | **预定义 10 域** | 无 | **开放，槽位在线归一化** |
| 显式撤回 / 历史 / 假设 / 第三方 | 不区分 | 不区分 | 未覆盖 | 未覆盖 | **写入时的话语行为分类** |
| 传播冲突 | 无 | 无 | 有（三层候选） | 无 | 有（学习型依赖图 + 按需触发） |
| 过度更新（误杀）测量 | 无 | 无 | 无 | 无 | **有** |
| 读取 | LLM 直接生成 | 抽取 → 确定性策略 | 受约束读出 | LLM | 抽取 → 确定性策略 → 前提校验 → 状态简报 |
| 写入成本 | 部分报告 | 无 | 未报告 | — | **报告，并做按需触发** |
| 训练 | 无 | 无 | 无 | GRPO（只有结果奖励） | 可选 GRPO（结果奖励 + 过程奖励 + 误杀惩罚） |

**研究问题**
- **RQ1**：显式的事实生命周期（状态 + 双时态 + 话语行为）能否同时降低 stale misuse 和 false invalidation？
- **RQ2**：开放 schema 的依赖传播，能否在 STALE Type II 上达到或超过预定义 schema 的 CUPMem？
- **RQ3**：在 PR 和 IPA 维度上，"确定性策略 + 前提校验 + 状态简报"比受约束读出提升多少？
- **RQ4**：按需裁决能把写入成本降低多少，代价是多少准确率？
- **RQ5（可选）**：带过程奖励的 GRPO，能否让 4B–8B 小模型的写入策略接近 GPT-4o-mini 级 API 模型？

---

## 4. 方法：StateLedger

### 4.1 总体架构

```
               ┌──────────────────── WRITE PATH (每条用户消息) ────────────────────┐
 u_t ─────────►│ ① Candidate Extractor (LLM)                                        │
               │    → [ (entity, attr_raw, value, speech_act, time_expr, span) ... ] │
               │ ② Slot Normalizer  (embedding + 别名表，开放 schema)               │
               │ ③ Conflict Gate    (廉价：同槽位命中 / 依赖图命中 / 语义近邻)       │──不触发──► 直接 ADD
               │ ④ Adjudicator (LLM，仅在 Gate 触发时)                               │
               │    → 状态迁移指令 + 理由 + 证据 span                                │
               │ ⑤ Propagator  (依赖图 BFS ≤2 跳 → 下游槽位标 needs_review/unknown) │
               │ ⑥ Ledger Commit (SQLite: facts + audit_log；不删除)                │
               └────────────────────────────────────────────────────────────────────┘
               ┌──────────────────── READ PATH (每个查询) ──────────────────────────┐
 q ───────────►│ ⑦ Query Analyzer (LLM): 意图 ∈ {current, as_of(τ), history,        │
               │    exists, policy_request}, 目标槽位, 预设前提                      │
               │ ⑧ Ledger Retrieval: 槽位精确匹配 ∪ 向量检索(facts+episode) ∪ 依赖邻域│
               │ ⑨ Deterministic Policy Executor:                                   │
               │    current → status=active 的最新 t_valid                          │
               │    as_of(τ) → t_valid ≤ τ < t_invalid                              │
               │    retracted/unknown → 返回"已取消/不确定"并附来源                  │
               │ ⑩ Premise Verifier: 预设前提 vs 账本 → SUPPORTED/OUTDATED/UNRESOLVED│
               │ ⑪ Answer Generator (LLM): 输入=结构化证据+前提校验结果+状态简报      │
               └────────────────────────────────────────────────────────────────────┘
```

### 4.2 数据结构（HJ12 + XJ10 + Zep 双时态）

```python
@dataclass
class Fact:
    fact_id: str
    entity: str              # "user", "user.friend:Alice", "meeting:weekly_sync"
    slot: str                # 归一化槽位, 如 "residence.city"
    value: str | None        # retract 后可为 None
    kind: Literal["stable_fact", "current_goal", "completed_action",
                  "unresolved_issue", "preference"]           # HJ12 的五类
    status: Literal["active", "superseded", "retracted",
                    "unknown_current", "needs_review"]
    t_valid: datetime | None     # 事实在世界中开始成立（可由 time_expr 解析，如“上个月”）
    t_invalid: datetime | None   # 事实结束成立
    t_created: datetime          # 系统写入时间（消息时间戳）
    t_expired: datetime | None   # 系统将其失效的时间
    source_turn: int             # 来源消息编号 → 来源匹配率
    evidence_span: str
    confidence: float
    depends_on: list[str]        # 依赖的上游槽位（M2）

@dataclass
class AuditEntry:                # TOKI 风格的审计行：每次状态迁移一条
    fact_id: str; from_status: str; to_status: str
    trigger_turn: int; reason: str; adjudicator_cache_key: str
```

另外保留 **episode 存储**，即原始消息按轮切分并向量化，作为兜底：账本漏抽时仍能检索到原话。这一点参照 Zep 的 episode 层和 LongMemEval 的按轮拆分。

### 4.3 M1：写入时的话语行为分类与状态迁移（核心贡献 1）

候选抽取器对每个事实输出一个 `speech_act`。这个分类决定账本怎么变：

| speech_act | 例子 | 账本操作 |
|---|---|---|
| `assert_new` | "我对花生过敏" | ADD active |
| `update` | "会议改到周四了" | 旧值 superseded（`t_invalid` = 新值的 `t_valid`），新值 ADD active |
| `retract` | "我之前说错了，我没有养猫" | 旧值 retracted，**不新增值**；该槽位进入 unknown 或空 |
| `cancel` | "周五的聚餐取消了" | 对 current_goal 或计划类事实执行 retracted |
| `historical` | "我小时候住在成都" | ADD，带 `t_valid` 和 `t_invalid`，status=superseded（历史值），**不影响当前值** |
| `hypothetical` | "如果我搬去深圳的话……" | 不写入事实层，只留在 episode |
| `third_party` | "我室友刚搬到杭州" | 写到 `entity=user.roommate`，**不影响用户本人的槽位** |
| `delayed_report` | "其实我上个月就换工作了" | update，但 `t_valid` 回溯到上个月 → 影响 as-of 查询 |
| `implicit_evidence` | "在给波特兰的公寓开通水电"（STALE Type I） | 交给 Adjudicator 判断是否推出 update |
| `reaffirm` | "对，我还是吃素" | 刷新 confidence 和最近确认时间 |

**原理**：现有系统（Mem0 的 ADD/UPDATE/DELETE、CUPMem 的 KEEP/STALE/REPLACE）只在**操作层面**决策。我们把决策提前到**语义层**，即"这句话在说什么"，再用确定性规则把语义映射成操作。好处有三：
1. 历史、假设、第三方这三类"表面像更新但不该覆盖"的情形能被显式拦截，直接降低 false invalidation。
2. 撤回与更新分开处理，撤回后系统会回答"已取消"，而不是编一个值或给出旧值（对应 XJ10 的"撤回后仍给旧值率"）。
3. 状态迁移规则是确定性的，LLM 只做分类，不做"改哪条、怎么改"的自由决策。这样更容易训练（M5）、更容易审计，也让 judge 不在关键写入路径上（TOKI 的论点）。

### 4.4 M2：开放 schema 的依赖感知传播（核心贡献 2）

**槽位归一化**
- 抽取器输出自由的 `attr_raw`，例如"住的城市"或"现在在哪生活"。
- 用 embedding 与已有槽位做最近邻：相似度超过阈值 θ 就并入已有槽位，否则由 LLM 生成规范名（`domain.attr` 两级）并新建。
- 种子词表来自 STALE 的 104 个属性名。**只作为初始化，不封闭。**
- 这避免了 CUPMem 的固定 schema，换来开放性。代价是可能出现槽位碎片化，因此要报告"槽位归一化准确率"。

**依赖图构造**
- 节点是槽位，边 `A → B` 表示"A 改变时，B 的当前值可能失效"，例如 `residence.city → commute.mode / local.gym / timezone`。
- 边有三个来源：
  1. **先验**：在 STALE 的 dev 部分和自建 dev 集上，用 LLM 批量生成"属性对蕴含关系"，人工抽检后存为先验表；
  2. **在线**：新槽位创建时，LLM 从已有槽位中选出最多 k 个可能受其影响的槽位，结果缓存；
  3. **统计**（可选）：在训练数据中统计哪些槽位常常共同变化，作为边权。

**传播规则**
- 槽位 A 发生 update 或 retract 时，对 A 的下游 B（BFS 不超过 2 跳，边权超过 τ）：
  - 如果 B 没有晚于 A 变化时间的新证据，B 的状态改为 `needs_review`；
  - 如果在 B 的 episode 证据上调用一次 Adjudicator 能判定"已不成立"，改为 `unknown_current`；能判定"仍成立"，保持 active。
- **反向推理**（STALE Type II，例如"出现蝎子"推出"不在波特兰"）：`implicit_evidence` 交给 Adjudicator 时，同时提供它在依赖图上可能影响的**上游**槽位作为候选。这对应 CUPMem 的 affected 层，但候选来自图，而不是固定的域。

### 4.5 M3：读取路径——确定性策略 + 前提校验 + 状态简报（核心贡献 3）

1. **Query Analyzer** 输出 `{intent, target_slots, presupposed: [(slot, value)], time_ref}`。
2. **Deterministic Policy Executor** 在账本上按规则选取证据，**不交给 LLM**：
   - `current`：取 status=active 中 `t_valid` 最新的值。`needs_review` 的值附 "可能已变化" 标签。`unknown_current` 和 `retracted` 返回 "目前未知 / 已取消"。
   - `as_of(τ)`：取满足 $t_{valid} \le \tau < t_{invalid}$ 的值。
   - `history`：返回该槽位按时间排序的全部值。
   - `exists`：用来判断撤回类问题，例如"我养猫吗？"
3. **Premise Verifier**：把 presupposed 与 Executor 的结果比较，得到 SUPPORTED / OUTDATED / UNRESOLVED。OUTDATED 时，答案模板要求**先纠正前提，再回答**。这针对 STALE 的 PR 维度。
4. **状态简报（State Brief）**，针对 IPA。CUPMem 的 IPA 只有 32/43，原因是请求里不提属性，检索取不到相关状态。我们的做法：
   - 对 `policy_request` 类查询，先让 LLM 列出"安全回答需要知道的用户状态维度"，例如推荐餐厅需要城市、饮食、过敏、预算；
   - 映射到槽位后，从账本取出当前值（包括 unknown 标记），形成不超过 N 条的简报注入回答；
   - 只注入相关槽位，避免 MemTrapBench 指出的"无关记忆干扰"。
5. **Answer Generator** 只看到结构化证据、前提校验结果和简报，外加最多 m 条原始 episode 片段作为兜底。

### 4.6 M4：按需裁决与成本控制

- **Conflict Gate**：只有在满足以下任一条件时才调用 LLM Adjudicator：
  1. 候选槽位已有 active 值且新值不同；
  2. speech_act ∈ {retract, update, implicit_evidence, delayed_report}；
  3. 候选在依赖图上的邻域内有 active 值。
  
  其余情况直接 ADD。
- **惰性传播**：`needs_review` 不立即消解，**在读取时用到才裁决**。这借鉴 LightMem 的思路：在线只做软写入，整理延后。
- **批处理**：一个会话结束后再统一抽取和裁决，而不是每条消息都调用。会话内的冲突在同一次调用里处理。
- **报告**：每个查询的写入 token、读取 token、LLM 调用次数、端到端延迟。画出 accuracy-vs-cost 曲线，横轴为总 token。

### 4.7 M5（可选加分项）：GRPO 训练小模型的写入策略

- **学习对象**：M1 的 Candidate Extractor 和 speech_act 分类，加上 Adjudicator，合并成一个"写入策略"模型。读取路径保持不变。
- **模型**：Qwen3-4B 或 Qwen3.5-9B + LoRA。STALE 已有 Qwen3.5-9B 的裸模型结果，可以直接对比。
- **环境**：仿照 Supersede（verifiers MultiTurnEnv），把"重写自由笔记"换成"输出结构化写入指令 JSON"，由环境执行确定性的状态迁移。
- **奖励**：

  $$R = R_{\text{outcome}} + \lambda_1 R_{\text{op}} - \lambda_2 \cdot \mathbb{1}[\text{stale misuse}] - \lambda_3 \cdot \mathbb{1}[\text{false invalidation}] - \lambda_4 \cdot \mathbb{1}[\text{invalid JSON}]$$

  - $R_{\text{outcome}}$：冻结的读取路径在最终账本上回答探测问题的正确率，用程序化匹配，同 Supersede。
  - $R_{\text{op}}$：**过程奖励**。程序生成的数据知道每一轮的正确 speech_act 和状态迁移，可以逐步给分。这能缓解 Memory-R1 和 Supersede 只用结果奖励时的稀疏问题。
  - 后两项惩罚的作用：Supersede 把 stale 惩罚设为 0，而我们的核心主张是两种错误都要压低。
- **课程设计**：从显式更新逐步过渡到撤回、历史、第三方，再到隐式和传播。这缓解 Supersede 报告的"程序生成课程饱和"问题。
- **对比**：prompt-only、SFT（用 API 模型的正确轨迹做蒸馏）、GRPO（只用结果奖励）、GRPO（加过程奖励和误杀惩罚）。
- **算力**：参照 Supersede，3B 模型 + LoRA 用 4×A10G 即可；Memory-R1 的 7B/8B 全参训练用了 4×H100。我们用 LoRA + 4B 模型，1–2 张 A100/H100 应该够，可在 Modal 或 Vast.ai 按需租用。

---

## 5. 数据

### 5.1 自建可控数据集 LedgerDial（满足 XJ10 规格并扩展）

**生成流程**（程序生成为主，LLM 只负责改写成自然语言，ground truth 完全可控）：

```
① Persona Sampler      : 虚构用户 + 8–12 个属性(从槽位本体采样) + 2–4 个第三方人物
② Timeline Sampler     : 在 20–40 轮中按配额插入事件
     事件类型: assert / update(1–3次) / retract / cancel / historical /
               hypothetical / third_party / delayed_report / implicit(Type I) /
               propagated(Type II, 用依赖图) / reaffirm / 闲聊干扰
③ Gold State Tracker   : 程序逐轮计算 s_t、每个事实的 (status, t_valid, t_invalid, source_turn)
④ LLM Renderer         : 把事件序列写成自然多轮对话(要求包含指定事件、不得泄漏额外事实)
⑤ Verifier             : 另一个 LLM 从对话反抽事件序列, 与 ③ 比对; 不一致则重写(≤2 次)
⑥ Probe Generator      : 每段对话 6–10 个探测问题, 类型配额见下
⑦ Human Check          : 组员抽检 ≥30% (dev 全检), 记录一致率
```

**规模**：
- 遵循 XJ10：20 段 dev、60 段 test，每段 20–40 条消息。
- 扩展：另生成约 300 段训练集，只给 M5 用，不参与评测。
- **长度变体**：把每段对话嵌入 LongMemEval 的干扰会话池，得到约 8K、32K、100K tokens 三档，用来测试长度对各方法的影响。

**探测问题类型与配额**（每段约 8 题，test 约 480 题）：

| 类型 | 例子 | 金标 |
|---|---|---|
| current | 用户现在住哪？ | 最新 active 值 |
| current-after-multi-edit | 会议最终定在哪天？ | 最后一次修改 |
| retraction | 用户养猫吗？ | "没有 / 先前说法已撤回" |
| history | 用户搬来之前住哪？ | 历史值 |
| as-of | 三月时用户的会议是周几？ | 按 `t_valid` 区间 |
| distractor-robust | 用户住哪？（对话里有室友搬家、"如果我搬去……"） | 不受干扰的当前值 |
| premise | 既然用户还吃素，推荐……？ | 先纠正前提 |
| policy | 帮用户订一个周四的午餐 | 用到所有相关当前状态 |
| source | 这个信息是哪一轮说的？ | `source_turn` |

### 5.2 外部数据

| 数据 | 用到的部分 | 规模 | 备注 |
|---|---|---|---|
| STALE | 全部 400 例 × 3 维度；预算紧张时先用分层抽样的 200 例 | 1200 query，haystack ≤150K | Type I/II 均衡；用论文原 judge 设置，或换 judge 后报告与人工的一致率 |
| MemoryAgentBench FC-SH/MH | 6K、32K、64K、262K | 每档 100 题 | 与 2606.01435 和 MAB 表格对比 |
| LongMemEval-S | knowledge-update 78 题、temporal-reasoning 子集 | 约 115k tokens/题 | 与 Zep、2606.01435、Supersede 对比 |

---

## 6. 实验设计

### 6.1 Baselines

| ID | 方法 | 说明 |
|---|---|---|
| B0 | Sliding window | 最近 N 条消息（N 按 token 预算对齐） |
| B1 | Rolling summary | 每个会话后更新一份摘要 |
| B2 | Vector RAG（强化版） | 按轮切分 + 事实扩展键（LongMemEval 推荐配置） |
| B3 | Mem0（OSS） | ADD/UPDATE/DELETE/NOOP |
| B4 | **CUPMem** | STALE 官方实现 |
| B5 | Full context | 上限参考，记录成本 |
| B6（可选） | Zep/Graphiti、LightMem、A-MEM | 双时态、惰性整理、链式笔记 |
| B7（可选） | 2606.01435 pipeline | 只在 MAB 上运行 |

### 6.2 指标定义

**正确性**
- **Current-Fact Accuracy (CFA)**：current 类探测的准确率。
- **Stale Misuse Rate (SMR)**：回答中出现**已失效值**的比例，在所有 current、policy、premise 题上统计。
- **Post-Retraction Old-Value Rate (PRO)**：retraction 题中仍给出旧值的比例。
- **False Invalidation Rate (FIR)**（新）：distractor-robust 题中**错把仍有效的事实当作失效**的比例。也在账本层面直接统计：在金标中仍 active 的事实里，被系统标为非 active 的比例。
- **History / As-of Accuracy**
- **Source Match Rate**：回答引用的 `source_turn` 与金标一致的比例。
- **STALE**：SR、PR、IPA × Type I/II，以及 overall。

**成本**（MemDelta 规范）
- 写入 token、读取 token、LLM 调用次数（写入和读取分开）、p50/p95 延迟、记忆体积（tokens）。

**中间诊断**
- Adjudication Precision/Recall：账本状态与金标的逐条比较，自建集可以直接算。
- 槽位归一化准确率、依赖边准确率（人工抽检）。

### 6.3 判分
- **自建集**：金标是结构化的，以**程序化匹配为主**（值归一化 + 别名表），LLM judge 只处理开放回答（premise、policy 类），并在 dev 集上与人工标注计算一致率。
- **STALE**：沿用官方 judge 脚本。如果换 judge 模型，要报告与官方 judge 的一致率。
- **LongMemEval**：沿用官方 GPT-4o judge 脚本，或换用同级模型，并说明。

### 6.4 控制变量（必须遵守）
1. **所有方法使用同一个 backbone**。主实验用 gpt-4o-mini 或同价位模型，与 STALE、MAB 中记忆框架的 backbone 一致，可直接对比已发表数字；本地复现用 Qwen3.5-9B（vLLM）。
2. **所有方法使用同一个 embedding**，例如 bge-m3 或 text-embedding-3-small，并另做一组只换 embedding 的敏感性实验。
3. 固定温度为 0，固定随机种子；LLM 调用按输入哈希缓存，保证可重放。
4. 关键结论报告 95% bootstrap 置信区间，配对比较用 McNemar 检验。

### 6.5 主实验
- **表 1**：自建 LedgerDial test 上，全部 baseline 与 StateLedger 的 CFA、SMR、PRO、FIR、History、Source 和成本。
- **表 2**：STALE 上的 SR/PR/IPA × Type I/II，包含 CUPMem 和已发表数字。
- **表 3**：MAB FC-SH/MH 四档长度；LongMemEval KU 和 TR。
- **图 1**：accuracy-vs-total-tokens 的 Pareto 曲线。
- **图 2**：对话长度（8K、32K、100K）对 SMR 和 FIR 的影响。

### 6.6 消融
| 变体 | 验证什么 |
|---|---|
| − speech_act（只做 Mem0 式操作决策） | M1 对 FIR 和 PRO 的贡献 |
| − 双时态（只保留 status） | History 和 as-of 准确率 |
| − 依赖传播 | STALE Type II 和 propagated 题 |
| 固定 schema（STALE 的 104 属性）vs 开放 schema | 开放性的代价与收益 |
| − 确定性策略（交给 LLM 选值） | 复现 2606.01435 的结论在有状态账本上是否成立 |
| − 前提校验 | PR 维度 |
| − 状态简报 | IPA 维度 |
| − Conflict Gate（每次都裁决） | 成本与准确率的取舍 |
| backbone 规模（Qwen3.5-9B / 27B / API） | 结合 Memory Trust Gap：写入时消解对小模型是否收益更大 |

### 6.7 错误分析（EvalMem 分层，加 adjudication 层）
从每个方法的错误中各抽 50 例，归因到以下层级：
1. **Encoding**：没有抽取出来；
2. **Normalization**：抽取了，但槽位归错；
3. **Adjudication**：状态判错，分欠更新和过度更新；
4. **Retrieval**：账本里有但没取回；
5. **Generation**：证据正确，但答案错。

再给出 3–5 个典型案例的完整账本轨迹，可以从审计日志直接导出。

---

## 7. 工程实现

### 7.1 技术栈
- Python 3.11；LLM 调用经 OpenAI 兼容接口（API 或本地 vLLM），使用 LiteLLM 统一。
- 存储：SQLite 存账本和审计日志；FAISS 或 Chroma 存 episode 和槽位向量。
- 结构化输出：JSON schema 约束解码（vLLM guided decoding 或 API 的 structured outputs），失败时重试一次。
- RL（可选）：verifiers + prime-rl（Supersede 同栈），或 verl / TRL 的 GRPO。
- 实验管理：Hydra 配置 + JSONL 结果 + W&B（可选）。

### 7.2 仓库结构
```
stateledger/
├── configs/                 # backbone / embedding / method / dataset 组合
├── data/
│   ├── gen/                 # LedgerDial 生成器: persona, timeline, renderer, verifier, probes
│   ├── loaders/             # stale.py, mab.py, longmemeval.py → 统一 Episode/Probe 接口
│   └── ontology/            # 槽位种子、依赖先验表
├── memory/
│   ├── base.py              # MemorySystem 接口: ingest(session) / answer(query) / stats()
│   ├── baselines/           # window.py, summary.py, rag.py, mem0_adapter.py, cupmem_adapter.py
│   └── stateledger/
│       ├── ledger.py        # Fact / AuditEntry / SQLite
│       ├── extractor.py     # ① 候选抽取 + speech_act
│       ├── normalizer.py    # ② 槽位归一化
│       ├── gate.py          # ③
│       ├── adjudicator.py   # ④
│       ├── propagator.py    # ⑤ 依赖图
│       ├── reader.py        # ⑦–⑪
│       └── prompts/
├── eval/
│   ├── matchers.py          # 程序化判分
│   ├── judges.py            # LLM judge 封装 + 一致率
│   ├── metrics.py           # CFA/SMR/PRO/FIR/...
│   └── cost.py              # token/调用/延迟计量
├── rl/                      # (可选) env.py, reward.py, train_grpo.py
├── scripts/                 # run_all.sh, make_tables.py, make_figures.py
└── analysis/                # 错误归因 notebook
```
**统一接口**是关键：所有 baseline 和数据集都适配 `ingest/answer/stats` 和 `Episode/Probe`，这样换方法或换数据集只需要改配置。

### 7.3 预算估算（粗略，按 gpt-4o-mini 级价格）
- STALE 每例约 100K tokens 的 haystack 需要写入处理。200 例约 20M 输入 tokens。每种记忆方法约 \$3–10（含输出），7 种方法 × 3 次重复约 \$100–200。
- 自建集和 MAB、LongMemEval 体量更小。
- **控制成本的方法**：先在 dev 和 STALE 的 50 例上调参；缓存所有调用；全上下文 baseline 只跑子集。
- 本地 Qwen3.5-9B 推理需要单卡 24–48GB。

---

## 8. 时间线（约 10 周）与分工

| 周 | 里程碑 | 产出 |
|---|---|---|
| 1 | 环境与复现 | 跑通 STALE 官方评测（裸 backbone + CUPMem，50 例），跑通 MAB FC 和 LongMemEval KU 的 loader |
| 2 | 统一框架 + B0–B3 | `MemorySystem` 接口；B0–B3 在三个外部数据集上出数 |
| 3 | 数据集 v1 | LedgerDial 生成器；dev 20 段 + 人工检查；探测问题 |
| 4 | StateLedger v1 | M1（抽取 + speech_act + 状态迁移）+ 账本 + M3 确定性策略 |
| 5 | v2 | M2 槽位归一化 + 依赖图 + 传播；前提校验；状态简报 |
| 6 | 主实验 | test 60 段 + STALE 200–400 例 + MAB + LongMemEval，形成表 1–3 |
| 7 | M4 + 消融 | Conflict Gate、惰性传播；全部消融；Pareto 图 |
| 8 | （可选）M5 | GRPO 训练写入策略，并与 prompt-only 和 SFT 对比 |
| 9 | 错误分析 | 分层归因、案例、长度曲线 |
| 10 | 收尾 | 报告、海报或幻灯片、开源 README、复现脚本 |

**三人分工示例**：
- A 负责数据（LedgerDial 生成和外部 loader）和评测（metrics、judges）；
- B 负责 StateLedger 写入路径（M1、M2、M4）；
- C 负责读取路径（M3）、baselines 和 RL（M5）。

周会上一起看错误案例。

---

## 9. 风险与对策

| 风险 | 对策 |
|---|---|
| 抽取漏召回，导致账本里没有对应事实 | episode 层兜底检索；报告 encoding 层错误率 |
| 开放 schema 造成槽位碎片化 | 归一化阈值在 dev 上调；种子词表初始化；报告归一化准确率；固定 schema 作为消融 |
| 依赖图误传播，提高 FIR | 只标 `needs_review` 不直接失效；读取时再裁决；边权阈值在 dev 上调 |
| STALE 全量太贵 | 分层抽样 200 例并报告置信区间；缓存 |
| LLM judge 的偏差 | 自建集用程序化判分；judge 与人工的一致率在 dev 上报告 |
| 和 CUPMem 比没有全面胜出 | 核心卖点是**覆盖 STALE 不测的情形（撤回、历史、第三方）+ FIR + 成本**；在 STALE 上与 CUPMem 持平即可接受，重点看 IPA |
| RL 不收敛或收益小 | M5 是可选项；即使收益有限，也报告"过程奖励 vs 结果奖励"的对比曲线 |

---

## 10. 预期贡献与简历写法

**预期贡献**
1. **StateLedger**：带话语行为分类、双时态状态、开放 schema 依赖传播的 agent 记忆系统。
2. **LedgerDial**：一个可控的记忆更新评测集，首次系统地衡量**过度更新（false invalidation）**，同时覆盖撤回、历史、第三方、假设、延迟告知。
3. 在 STALE、MemoryAgentBench、LongMemEval 上，按 MemDelta 规范做的对照实验和分层错误分析。
4. （可选）带过程奖励和误杀惩罚的 GRPO 写入策略训练。

**简历模板**（填入真实数字）
> **StateLedger: Lifecycle-Aware Memory for LLM Agents** | Python, vLLM, SQLite/FAISS, GRPO
> - Designed a bitemporal fact-ledger memory for LLM agents with write-time speech-act classification (update / retract / historical / third-party) and open-schema dependency propagation, to keep agents from acting on outdated memories.
> - Built LedgerDial, a controllable benchmark for memory updates (80 dialogues, ~480 probes). It is the first to measure *false invalidation*, alongside stale-value misuse.
> - Compared against Mem0, vector RAG and CUPMem on STALE, MemoryAgentBench and LongMemEval: X pp lower stale-misuse rate, Y pp higher Implicit Policy Adaptation, and Z% fewer write-path tokens via on-demand adjudication.
> - (Optional) Fine-tuned Qwen3-4B with GRPO, using process rewards and false-invalidation penalties, to bring its memory-write policy within K pp of the API model.

---

## 参考文献与资源

**评测**
- LongMemEval — Wu et al., ICLR 2025. [arXiv 2410.10813](https://arxiv.org/abs/2410.10813) · [GitHub](https://github.com/xiaowu0162/LongMemEval)
- MemoryAgentBench — Hu, Wang, McAuley, ICLR 2026. [arXiv 2507.05257](https://arxiv.org/abs/2507.05257) · [GitHub](https://github.com/HUST-AI-HYZ/MemoryAgentBench) · HF `ai-hyz/MemoryAgentBench`
- STALE / CUPMem — [arXiv 2605.06527](https://arxiv.org/abs/2605.06527) · [GitHub](https://github.com/icedreamc/STALE) · [HF STALEproj/STALE](https://huggingface.co/datasets/STALEproj/STALE)
- Supersede — Patel, [arXiv 2606.27472](https://arxiv.org/abs/2606.27472) · [GitHub](https://github.com/Vrin-cloud/supersede)
- LongMemEval-V2 — [arXiv 2605.12493](https://arxiv.org/abs/2605.12493)（web agent 经验记忆，可在相关工作中提及）

**记忆系统**
- MemGPT — Packer et al., [arXiv 2310.08560](https://arxiv.org/abs/2310.08560) · Letta
- Mem0 — Chhikara et al., [arXiv 2504.19413](https://arxiv.org/abs/2504.19413) · [GitHub](https://github.com/mem0ai/mem0)
- Zep / Graphiti — Rasmussen et al., [arXiv 2501.13956](https://arxiv.org/abs/2501.13956) · [GitHub](https://github.com/getzep/graphiti)
- A-MEM — Xu et al., [arXiv 2502.12110](https://arxiv.org/abs/2502.12110) · [GitHub](https://github.com/agiresearch/A-mem)
- LightMem — ICLR 2026, [arXiv 2510.18866](https://arxiv.org/abs/2510.18866) · [GitHub](https://github.com/zjunlp/LightMem)

**冲突消解**
- Reliable Post-Retrieval Assembly for Agent Memory（v1: Don't Ask the LLM to Track Freshness）— [arXiv 2606.01435](https://arxiv.org/abs/2606.01435) · [GitHub](https://github.com/cvikasreddy/memory-conflict-resolution)
- TOKI — [arXiv 2606.06240](https://arxiv.org/abs/2606.06240) · [GitHub](https://github.com/ZenAlexa/toki-bitemporal-memory)

**RL 记忆**
- Memory-R1 — ACL 2026, [arXiv 2508.19828](https://arxiv.org/abs/2508.19828)
- Mem-α — [arXiv 2509.25911](https://arxiv.org/abs/2509.25911)

**评测方法论**
- MemDelta — [arXiv 2606.29914](https://arxiv.org/abs/2606.29914)
- EvalMem — [arXiv 2609.22231](https://arxiv.org/abs/2609.22231)
- The Memory Trust Gap — [arXiv 2609.01852](https://arxiv.org/abs/2609.01852)
- MemTrapBench — [arXiv 2608.20202](https://arxiv.org/abs/2608.20202)
- MemFail — [arXiv 2605.26667](https://arxiv.org/abs/2605.26667)

> 未核实项：Memory-R1 的官方代码链接；A-MEM、MemGPT、LoCoMo 的细节来自既有知识，本次没有重新抓取原文；部分 2026 年论文为 workshop 或预印本，数字只作参考。
