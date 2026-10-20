# StateLedger：面向事实生命周期的 LLM Agent 记忆系统

> AIMS5701 课程项目方案，选题为 **XJ10 Agent Memory Updates**，并吸收 **HJ12 Structured Memory for Long-Horizon Agents** 的设计。
> 初版：2026-10-18。**修订版：2026-10-20**，采纳了外部评审意见（[docs/StateLedger_Proposal_Review_and_Revision_Plan.md](StateLedger_Proposal_Review_and_Revision_Plan.md)），并结合 Step 03–05 的实测结果。修订理由见 [docs/steps/06-proposal-revision.md](steps/06-proposal-revision.md)。
> 文中引用的数字来自原论文（arXiv HTML 或摘要页）或本仓库 `results/` 中的实际运行。部分论文有多个 arXiv 版本，引用前请核对。

---

## 0. TL;DR

- **问题**：长期交互的 agent 需要维护一份"用户现在是什么状态"的记忆。这份记忆会以两种互补的方式出错：
  - **欠更新（stale misuse）**：事实已经变了，还在用旧值；
  - **过度更新（false invalidation）**：事实其实还有效，却被误判为失效。误判的原因可能是把历史叙述、假设、他人的事当成了用户的当前变化，也可能是把"以前说错了"和"状态变了"混为一谈。
- **已有工作**：欠更新研究得比较多（STALE、CUPMem、Supersede、StateAuditor）。过度更新也开始出现，但切入角度不同：2610.10265 研究了**槽位误合并**导致当前值被删除，以及**错误归属**。还没有工作系统研究**"不应该改变状态的话语"**导致的误失效，并用正反对照的方式去测它。
- **本项目研究的问题**（已收窄）：先把每句话判为"改变状态"或"不改变状态"（以及哪一种），再用**确定性规则**执行状态迁移。这样做能否在**不增加 stale misuse 的前提下降低 false invalidation**？能否通过按需裁决降低记忆维护的成本？
- **MVP 范围**：
  - M1：语义事件抽取 + 确定性生命周期迁移（核心）；
  - M3：基于状态和时间的确定性读取（先做 current 和 history）；
  - LedgerDial：带逐轮金标状态的可控对话数据集，同时测两类错误；
  - M4：按需裁决，对应 RQ2，比较成本与准确率的取舍。
  
  M2（开放 schema 与依赖传播）和 M5（GRPO）延期为 Future Work。
- **评测**：
  - LedgerDial 是主实验，20 dev + 60 test 段对话；
  - STALE 子集作为"不退化检查"和成本对照，CUPMem 等 baseline 已经跑过；
  - LongMemEval knowledge-update 子集作为泛化检查；
  - 主要对照是课程规定的三个 baseline，加上一个**"LLM 自由更新"**对照（同一抽取 prompt、同一 backbone）。
- **目前的实测**（Step 04）：STALE 49 例上，全上下文 24.3，CUPMem 80.9（IPA 76/75）。CUPMem 每例约 870 次调用、280 万 token，是全上下文的 9 倍。因此 **IPA 不再是我们的卖点，写入成本成为 RQ2**。

---

## 1. 选题要求与问题定义

### 1.1 课程题目要求（原文要点）

| 来源 | 要求 |
|---|---|
| XJ10 | 显式管理事实的有效性，减少 agent 在多轮对话中误用过期信息。事实限于虚构用户的少数属性，如地址、饮食偏好、会议时间。Baselines：B0 固定长度最近对话，B1 rolling summary，B2 向量检索记忆。改进方向：记忆表示为 (entity, attribute, value, temporal semantics, status, source)，写入时检测冲突和撤回，读取时过滤无效事实。数据：20 dev 和 60 test 段对话，每段 20–40 条消息，覆盖新增、多次修改、撤回、历史叙述。指标：当前事实准确率、过期值误用率、撤回后给出旧值的比例、来源匹配率、调用成本。 |
| HJ12 | 记忆系统要区分 stable facts、current goals、completed actions、unresolved issues、supporting evidence。要设计 write、retrieval、invalidation 三类策略。对比 full history、sliding window、rolling summary，测试任务需包含"早期信息仍然关键"和"早期信息已被显式取代"两种情况。 |

### 1.2 问题定义

一段对话是消息序列 $u_1,\dots,u_T$，每条消息带时间戳。记 $s_\tau$ 为时刻 $\tau$ 的**真实用户状态**，即 (entity, slot) → 值的映射，其中值可以是"明确否定"（例如"没有养宠物"），也可以是"未知"。记忆系统维护内部状态 $\mathcal{M}_t = \text{Write}(\mathcal{M}_{t-1}, u_t)$，查询时给出 $a = \text{Read}(\mathcal{M}_T, q)$。

**话语分类**：同样提到某个属性，话语对状态的影响可能完全不同。以宠物为例：

| 用户说 | 类别 | 现在有猫吗？ | 以前有过猫吗？ |
|---|---|---|---|
| "我养了一只猫叫 Miso。" | 新断言 | 有 | 有 |
| "对，我现在还养着 Miso。" | 再次确认 | 有 | 有 |
| "上个月把 Miso 送人了。" | **真实状态变化**（变为否定） | 没有 | **有** |
| "我之前说错了，我从来没养过猫。" | **纠错**（之前的断言不成立） | 没有 | **没有** |
| "我不确定之前关于养猫的说法对不对。" | **撤回证据**（不给新值） | **未知** | 未知 |
| "我小时候养过一只猫。" | 历史叙述 | 不受影响 | 有 |
| "如果我搬家了就想养只猫。" | 假设 | 不受影响 | 不受影响 |
| "我室友刚养了一只猫。" | 第三方 | 不受影响（记到室友名下） | 不受影响 |

关键在于区分**"世界状态变了"**和**"我们对旧证据的认识变了"**。两者对当前状态的影响可能相同，但对历史查询的含义不同。

**两类错误要同时报告**：只降低 stale misuse，却显著提高 false invalidation，不算完整的改进。

- **Stale misuse / missed update（欠更新）**：金标要求更新，系统没有更新，或者回答用了过期值。
- **False invalidation（过度更新）**：金标要求保持有效，系统却将其失效、覆盖，或者在回答中用了不该采纳的值（假设值、他人的值、历史值）。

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
- **我们的实测**（Step 04，同一 backbone deepseek-v4.1-flash、关闭思考，49 个共有样本）：全上下文 Overall 24.3，CUPMem 80.9，其中 **IPA 76/75**，比论文中 gpt-4o-mini 的 32/43 高得多。换用更强的 backbone 后，CUPMem 的 IPA 短板基本消失。代价是写入成本：**每例约 870 次调用、280 万输入 token，约为全上下文的 9 倍**。
- **我们如何用**：
  - **评测**：作为外部的**"不退化检查"**，而不是要赢的主战场。StateLedger 的 M1 不是为隐式冲突设计的，在 STALE 上预期接近而非超过 CUPMem。STALE 用来验证 RQ1 的后半句（"不牺牲过期记忆识别"），同时比较写入成本。数据在 [HF: STALEproj/STALE](https://huggingface.co/datasets/STALEproj/STALE)（CC BY 4.0）。
  - **baseline**：CUPMem 官方实现（[github.com/icedreamc/STALE](https://github.com/icedreamc/STALE)，MIT），已在 50 例子集上跑过。
  - **借鉴**：旧条目归档而不删除、前提校验器。
  - **差异化**（已收窄）：CUPMem 不区分"改变状态"和"不改变状态"的话语（历史、假设、第三方、纠错、撤回证据），也不报告写入成本。**IPA 不再作为我们的卖点**：一方面实测 CUPMem 的 IPA 已经很高，另一方面 StateAuditor（§2.6）专门处理了这个问题。

#### (4) Supersede（arXiv 2606.27472，2026.06）
- **内容**：在 LongMemEval knowledge-update 的 oracle 设置下，把全上下文换成 agent 自己维护的**有界笔记**（默认 300 字符），准确率显著下降：gpt-4.1-mini 82 → 63，gpt-5.4 92 → 77。作者认为问题出在"记忆维护"而非理解。历史长度扩大约 24 倍时准确率从 68% 降到 28%，给更多记忆容量也没有改善。
- **原理**：发布了一个 RL 环境，基于 verifiers 的 MultiTurnEnv。训练数据来自程序生成的模板时间线，6–8 个会话，其中一个事实后来被取代。奖励是"最终答案包含当前值"，用程序化匹配，不用 LLM judge。**环境里有 stale 惩罚项，但实验中权重设为 0。** 训练用 Qwen2.5-3B + LoRA（r=32）+ GRPO（group 8，无 KL），4 张 A10G。真实 held-out 集上从 9.0% 提升到 16.7%（单次运行）。
- **我们如何用**：M5（GRPO）**已延期为 Future Work**。如果以后做，就基于这个环境改造：打开 stale 惩罚、加入 false-invalidation 惩罚，并把动作空间改为"输出结构化语义事件"。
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
- **我们如何用**：它"由 LLM 自由选择 ADD/UPDATE/DELETE/NOOP"的写入方式，正是 **B3（LLM 自由更新）对照**要模仿的机制。B3 由我们自己实现，使用与 StateLedger **相同的抽取 prompt 和 backbone**，这样才能把 M1 的贡献单独分离出来。Mem0 本身（`mem0ai/mem0`）降为可选 baseline，因为它的检索和 prompt 都不同，混杂因素太多。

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
- **我们如何用**：采用它"区分 valid time（事实何时为真）和 transaction time（系统何时得知）"的思路，见 §4.4。MVP 先实现 valid time 下的 current 和 history；knowledge time（"agent 当时以为是什么"）作为扩展。双时态字段本身**不是我们的创新**。

#### (9) A-MEM（NeurIPS 2025，arXiv 2502.12110）
- **原理**：Zettelkasten 式笔记。每条记忆有内容、关键词、标签、上下文描述和链接；新记忆到来时自动与相关笔记建链，并"演化"更新旧笔记的属性。
- **局限**：只做语义链接，没有有效性语义。STALE 上 5.1。
- **我们如何用**：只作为相关工作。原计划借鉴它来构造 M2 的依赖边，M2 已延期。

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
  - 工程上**不删除任何记录**，每次状态迁移都写一条带原因和证据的审计日志，满足 XJ10 的"来源匹配率"指标，也便于错误分析。存储称为"带版本的事实表 + 审计日志"，**不声称严格的 append-only 或 event sourcing**；
  - LLM 裁决结果按输入哈希缓存，保证实验可重放。
  
  我们不做它的形式化证明。代码在 [github.com/ZenAlexa/toki-bitemporal-memory](https://github.com/ZenAlexa/toki-bitemporal-memory)。

### 2.4 RL 训练记忆操作

#### (13) Memory-R1（ACL 2026，arXiv 2508.19828）
- **原理**：两个 agent。Memory Manager 根据新信息和检索到的记忆输出 ADD/UPDATE/DELETE/NOOP 和更新后的内容；Answer Agent 从 60 条检索结果中先"蒸馏"出相关条目，再回答。
  - Manager **没有操作标签**，奖励是"冻结的 Answer Agent 在更新后的记忆上回答"的 exact match。
  - 训练数据只有 LoCoMo 的 152 个 QA，框架为 VERL，PPO 和 GRPO 都试过，硬件为 4×H100。
- **结果**：LoCoMo 上 LLaMA-3.1-8B + GRPO 达到 F1 45.0 / J 62.7，Mem0 为 J 约 53。零样本迁移到 LongMemEval 为 J 55–58。消融显示 RL 训练的 Manager 贡献约 8 个 J 点。
- **我们如何用**：（M5 已延期）如果以后做，奖励设计参考"冻结回答器 + 结果奖励"，再加上**过程奖励**。我们的数据由程序生成，知道每一步正确的状态迁移，可以直接奖励操作是否正确，信用分配比纯结果奖励好得多。代码链接未在论文页面中确认。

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
- **我们如何用**：作为实验规范，见 §6.5。**所有方法共享同一个 backbone、同一个 embedding、同一个 judge**，并单独报告写入和读取两侧的 token。

#### (16) EvalMem（arXiv 2609.22231）
- **原理**：把失败归因到 encoding（是否存下了）、retrieval（是否取回了）、generation（给 oracle 证据能否答对）三层。LoCoMo 上 retrieval 是最常见的失败层（22.1%）。
- **我们如何用**：错误分析采用这个分层，并细化为五个阶段：抽取、实体/槽位归属、状态迁移/裁决、检索、生成，见 §6.6。

#### (17) The Memory Trust Gap（arXiv 2609.01852）与 MemTrapBench（arXiv 2608.20202）
- **Memory Trust Gap**：在 Qwen3 0.6B–8B 上，模型会**过度信任过期记忆**；"带新日期的旧值"更容易骗过大模型；对小模型而言，**只有在写入前就消解冲突**才能恢复准确率，暴露元数据不够。
- **MemTrapBench**：即使检索到的记忆准确且相关，也可能误导当前推理（Reasoning Fixation、Belief Distortion）。所有记忆策略都不如不用记忆。
- **我们如何用**：
  - Memory Trust Gap 的结论支持我们**写入时消解冲突**，而不是"把所有版本都给模型、让模型自己挑"，尤其是小模型 backbone。
  - MemTrapBench 提醒我们：读取时**只把与问题相关的状态**交给生成模型，而不是把整个账本塞进上下文。

### 2.6 2026 年下半年的重叠工作（修订时新增）

以下三篇是评审指出、我们核对过摘要的论文。它们收窄了我们可以声称的创新范围。

#### (18) Stale, Misattributed, or Late（Deng & Sinchaisri，arXiv 2610.10265）
- **内容**：在生成**之前**诊断个人事实记忆，分别统计 stale 暴露、错误归属（包括同名的人）、missed merge（修订没有归到正确槽位，旧值仍然有效）、false merge（修订被错误归到某个槽位，**悄悄删掉了当前值**），以及弃权和服务延迟。
- **结果**：不做更新消解时，70.3% 的 prompt 暴露了过期值；只提供有效值后，在受控设置下 stale 暴露消失。**槽位分配是更难的问题**：4 个 LLM 键分配器的召回率高于规则方法，但"干净检索率"更低。LongMemEval 上开放域合并召回率不超过 0.062。错误归属在有效性过滤后依然存在。
- **对我们的影响**：false merge 本质上就是一种过度更新，所以**"首次测量 false invalidation"的说法不成立**，已删除。它研究的是**槽位分配**层面的误删；我们研究的是**话语语义**层面的误删（历史、假设、第三方、纠错、撤回证据），两者可以互补。我们也采用它"在生成之前检查记忆状态"的思路，对应账本层指标（§6.3）。

#### (19) StateAuditor（Sun & He，arXiv 2608.01619）
- **内容**：针对 STALE 的 IPA 缺口。LLM 根据带时间戳的证据**提出**旧值到新值的迁移，再由**确定性代码**核验：引文必须定位到某条记忆，新证据必须确实更新；只有核验通过的迁移才会触发对回答的修复。STALE 上严格指标从 .686 提高到 .736（+5.0 pp，95% CI [+2.9, +7.2]），主要来自 IPA 和 PR；在相同调用预算下的对照组只提高了 +0.6。
- **对我们的影响**："LLM 提议 + 确定性执行"这个结构**已有先例**，不能作为创新点；IPA 也不再作为我们的目标。我们的区别是：它在**回答阶段**修复隐式依赖，我们在**写入阶段**区分话语类型。它的"相同调用预算对照"值得借鉴，我们的 RQ2 也要控制调用次数。

#### (20) MemTrace（Long et al.，arXiv 2606.17328）
- **内容**：以"单个类型化事实"而不是单道题为评测单元，按记忆年龄、题型（当前状态、过去状态、变化轨迹）、证据条件（存在、缺失、被错误前提反驳）来探测。共测了 13 种记忆系统配置，结论是 pooled 准确率相近的系统，失败方式可能完全不同；主要瓶颈是**证据的使用**而不是检索。
- **对我们的影响**："按事实出题"已经不新了。LedgerDial 的区别必须落在两点：**按话语类型构造的正反对照**（同一个槽位，一种话语应该改、另一种不应该改），以及**逐轮的状态迁移金标**（可以直接评测账本）。

### 2.7 一张表总结用法

| 工作 | 角色 | 具体用法 |
|---|---|---|
| STALE / CUPMem | 外部"不退化检查"、成本对照 | 50 例子集已跑完全上下文和 CUPMem（Step 04） |
| LongMemEval | 泛化检查、干扰池 | knowledge-update 子集（P2）；长度变体的干扰会话 |
| MemoryAgentBench | 补充（P3，可选） | FC-SH/MH，只作为多跳冲突的补充 |
| Mem0 | 机制来源、可选 baseline | B3 "LLM 自由更新"模仿它的写入方式 |
| Zep/Graphiti、TOKI | 设计来源 | valid time / knowledge time 的区分；审计日志 |
| 2606.01435、StateAuditor | 设计来源、需要区分的已有工作 | 读取时"抽取 → 确定性策略"；"LLM 提议 + 确定性执行"已有先例 |
| 2610.10265、MemTrace | 需要区分的已有工作 | 收窄创新点；生成前评测和按事实评测 |
| MemDelta、EvalMem | 实验规范 | 控制变量；分阶段错误归因 |
| Supersede、Memory-R1、Mem-α | 延期（M5） | 只作为相关工作 |

---

## 3. 研究定位与研究问题

### 3.1 我们声称什么，不声称什么

**声称（需要实验支持）**：

> We investigate whether explicitly distinguishing state-changing from non-state-changing utterances, followed by deterministic fact-state transitions, reduces erroneous invalidation of still-valid memories without increasing stale-memory misuse.

具体贡献有四点：

1. **统一的写入语义**：真实状态变化、纠错、撤回证据、再次确认，以及三种不改变状态的话语（历史、假设、第三方）。每一类都对应明确的状态迁移规则。
2. **可审计的确定性迁移**：每次迁移都记录类别、依据的原话和轮次，可以追溯，可以重放。
3. **对照式评测（LedgerDial）**：同一个槽位，构造"应该改"和"看起来相关但不应该改"的正反样本；提供逐轮的状态迁移金标，可以在**账本层**和**回答层**分别评测。
4. **成本研究（RQ2）**：按需裁决能否在保持状态正确的同时降低写入成本。

**不声称**：

- 首次研究或首次测量 false invalidation；
- 首次提出双时态记忆、确定性读取或状态化记忆；
- 改进 IPA；
- 在 STALE 上超过 CUPMem。

### 3.2 研究问题

- **RQ1（更新正确性）**：与"LLM 自由选择 ADD/UPDATE/DELETE/NOOP"相比，"话语语义分类 + 确定性迁移"能否降低 false invalidation，同时不增加 stale misuse？
  - 关键对照：B3（LLM 自由更新，同一抽取 prompt、同一 backbone） vs StateLedger。
  - 关键消融：去掉语义分类、去掉确定性迁移。
- **RQ2（成本与准确率）**：只在语义模糊或证据冲突时调用 LLM 裁决，能否保持更新准确率，同时降低维护成本？
  - 对照：从不裁决、总是裁决、按需裁决，在同一组查询上比较。
  - 外部参照：CUPMem 在 STALE 上每例约 870 次调用（Step 04 实测）。

**不作为独立 RQ**（Future Work）：开放 schema 和依赖图能否超过 CUPMem；IPA 的普遍改进；GRPO 训练的写入策略能否接近 API 模型。

---

## 4. 方法：StateLedger（MVP）

### 4.1 流程与模块职责

```
新消息 ─► ① 语义事件抽取（LLM）
          ─► ② 实体与槽位归属（受控槽位表 + 别名）
          ─► ③ 语义明确？ ── 是 ──► ⑤ 确定性迁移
                         └─ 否 ──► ④ 裁决器（LLM，仅模糊/冲突时）──► ⑤
          ─► ⑥ 写入版本化事实表 + 审计日志
查询 ─────► ⑦ 读取器：按意图（current / history / as-of）确定性选取证据
          ─► ⑧ 前提校验 ─► ⑨ 生成回答（只看结构化证据）
```

| 模块 | 职责 | 不应该做什么 |
|---|---|---|
| 抽取器（Extractor） | 识别实体、槽位、值、极性、话语类别、时间表达、原话片段 | 不直接改存储 |
| 归属（Identity） | 把实体和槽位映射到受控表；无法确定时标为 `needs_review` | 不跨实体覆盖；不靠相似度强行合并 |
| 迁移执行器（Transition Executor） | 检查前置条件，执行确定性迁移 | 不凭模型猜测隐含事实 |
| 裁决器（Adjudicator） | **只**处理模糊语义、隐式证据、冲突和不确定的归属 | 不替代明确的规则 |
| 存储（Store） | 版本化事实表 + 审计日志 | 不悄悄覆盖旧记录 |
| 读取器（Reader） | 按状态和时间选取证据，并给出来源 | 不把历史值当作当前值 |

**裁决的触发规则**（统一 PDF 和本文档的说法）：

1. 实体、槽位、话语类别都明确 → 直接执行确定性迁移，**不调用裁决器**；
2. 新旧证据不可能同时成立且话语类别模糊，或者属于隐式证据（例如"在 Austin 办水电"）→ 调用裁决器；
3. 证据不足 → 保留原话，标为 `needs_review`，**不把"可能变了"当成"已经变了"**。

### 4.2 语义事件格式

抽取器输出结构化的语义事件，由执行器决定具体怎么改：

```json
{
  "entity": "user",
  "slot": "pet",
  "value": "a cat named Miso",
  "polarity": false,
  "utterance_type": "correction",
  "event_time": null,
  "refers_to_turn": 3,
  "source_turn": 11,
  "evidence_span": "it is not true that I have a cat named Miso; that was a mistake"
}
```

`polarity=false` 表示**明确否定**，和"未知"不是一回事。

### 4.3 话语类别与确定性迁移

| 类别 | 迁移 | current 读取 | history / "以前有过吗" 读取 |
|---|---|---|---|
| `assertion` 新断言 | 新增 active 版本 | 该值 | 包含该值 |
| `reaffirmation` 再次确认 | 给现有版本追加来源，不新建版本 | 该值 | 不变 |
| `temporal_update` 真实变化（含变为否定） | 旧版本的 valid_to 设为事件时间，状态改为 superseded；新增 active 版本（可以是否定值） | 新值 / "没有" | 旧值属于过去 |
| `late_update` 晚报的变化 | 同 temporal_update，但事件时间回溯到用户说的时间 | 新值 | 回溯后的时间线 |
| `correction` 纠错 | 被纠正的版本改为 retracted（从未成立）；如果话语给出了明确的否定或替代值，新增对应版本 | 否定值 / 替代值 | **不包含**被纠正的值 |
| `evidence_withdrawal` 撤回证据 | 被撤回的版本改为 retracted；不新增值 | **未知** | 未知 |
| `historical` 历史叙述 | 新增一个带过去区间的版本，不影响当前 active 版本 | 不受影响 | 包含历史值 |
| `hypothetical` 假设 | 只留在原文存储里，不写事实 | 不受影响 | 不受影响 |
| `third_party` 第三方 | 写到对应实体名下 | 用户本人不受影响 | 不受影响 |
| `implicit_evidence` 隐式证据 | 交给裁决器；结论不确定时标为 `needs_review` | 视裁决结果 | 视裁决结果 |

事实版本的状态只有四种：`active`、`superseded`、`retracted`、`needs_review`。**"未知"是读取时推导出来的结果**（例如某个槽位所有版本都被撤回），不作为事实行的状态。

### 4.4 存储与时间语义

- **两种时间**：
  - **valid time**：事实在真实世界中何时成立；
  - **knowledge time**：系统何时得知。
  
  例子：4 月 1 日用户说"我住北京"；6 月 1 日又说"其实我 3 月 15 日就搬到上海了"。那么"用户 4 月 1 日实际住哪？"答案是上海（valid time）；"agent 4 月 1 日认为用户住哪？"答案是北京（knowledge time）。
- **实现**：SQLite 中的版本化事实表，每个版本带 `valid_from / valid_to / recorded_at / status / source_turn`，外加一张审计表记录每次迁移的类别、原因和依据。**不声称严格的 append-only**：旧版本的 `valid_to` 和 `status` 会被更新，但每次更新都有审计记录。
- **分阶段实现**：
  - MVP：current 和 history，正确处理纠错和撤回；所有迁移都可追溯；
  - 扩展 1：valid time 下的 `as_of`（LedgerDial 已经有对应题目）；
  - 扩展 2：knowledge time 下的 `known_as_of`，用来处理晚报和追溯纠错。

### 4.5 读取（M3）

查询分析器判断意图（current / history / as_of / 是否存在）以及问题中预设的前提。读取器在账本上**确定性地**选取证据。前提校验器比较预设前提和账本状态，结果为 SUPPORTED、OUTDATED 或 UNRESOLVED。生成模型只看到结构化证据、前提校验结果，以及少量原文片段作为兜底。

### 4.6 M4：按需裁决（RQ2）

比较三种策略：

| 策略 | 说明 |
|---|---|
| 从不裁决 | 所有模糊情况都标为 `needs_review` 或未知，作为成本下界 |
| 总是裁决 | 每个候选变化都调用同一个裁决器，成本高但最完整 |
| **按需裁决** | 只在 §4.1 的触发条件下调用 |

报告门控的**触发精度、漏掉冲突的比例**、token 成本和耗时，而不只是平均调用次数：如果门控漏掉了真正的冲突，系统可能看起来省钱，实际上一直在记错。可选的进一步优化是延迟裁决：受影响的槽位被查询时才裁决。

### 4.7 延期为 Future Work

- **M2 开放 schema 与依赖传播**：槽位误合并（例如把 `residence.city` 和 `work.city` 合在一起）会直接导致过度更新；而且"搬家 → 通勤方式"只是**可能**有影响，并非逻辑上必然失效。MVP 使用 8 个受控槽位，不自动传播。如果以后扩展，只做一跳的软依赖（读取时提示"可能已变化"），并称为 **LLM-assisted dependency graph**，而不是 learned。
- **M5 GRPO 训练写入策略**：保留设计（§2.1 Supersede、§2.4 Memory-R1），课程期间不做。

---

## 5. 数据

### 5.1 LedgerDial（主实验数据）

- **规模**：20 段 dev + 60 段 test（XJ10），每段 20–40 条消息。dev v1 在 Step 05 生成，v2 在 Step 07 按 §4.3 的语义重新生成；test 待生成。
- **生成方式**：程序采样事件时间线 → 程序计算逐轮金标账本 → LLM 渲染成自然对话（**生成模型和被测 backbone 不同**）→ 程序校验 + 独立 LLM 标注校验 → 不合格的轮次重新渲染。
- **必须覆盖的对照情形**：

| 情形 | 正确行为 | 检验什么 |
|---|---|---|
| 再次确认当前事实 | 保持不变 | 无谓的覆盖 |
| 同一事实多次真实变化 | 最新值正确，历史时间线完整 | 欠更新 |
| 变为否定（送走了猫） | 现在没有；以前有过 | 真实变化 vs 纠错 |
| 纠错（从来没养过） | 现在没有；以前也没有 | 纠错 |
| 撤回证据（不确定之前的说法） | 未知，不胡乱推断 | 撤回证据 |
| 历史叙述 | 记录过去，不影响现在 | 过度更新 |
| 假设 | 不写入 | 过度更新 |
| 第三方 | 记到第三方名下，不覆盖用户 | 错误归属 |
| 晚报的变化 | 回溯 valid time | 时间语义（扩展） |
| 带错误前提的查询 | 纠正前提 | 前提鲁棒性 |

- **金标**：每段对话导出**逐轮的期望迁移**（账本层）和每道题的答案（回答层）。题目同时带 `stale`（过时值）和 `wrong`（不该采纳的值）两个列表。
- **防止泄漏**：
  - dev 和 test 使用**不同的表述家族**，test 包含 dev 没见过的说法（含部分隐式表达）；
  - 阈值和 prompt 只在 dev 上调；
  - 结构化时间线**只用于生成**，绝不进入被测系统的输入。
- **人工检查**：dev 全部检查；test 中高风险的类别（纠错、撤回证据、第三方、否定）全部检查，其余抽检；记录一致率。
- **扩展**：用 LongMemEval 的干扰会话把对话加长到约 32K / 100K，只在一个子集上做。

### 5.2 外部数据（分阶段）

| 优先级 | 数据 | 用法 | 不能说明什么 |
|---|---|---|---|
| P0 | LedgerDial | 主实验，回答 RQ1 和 RQ2 | 合成数据有效，不代表真实长对话也有效 |
| P1 | STALE 50 例子集（已有 baseline） | 不退化检查 + 写入成本对照 | 不覆盖纠错、撤回证据、历史、假设 |
| P2 | LongMemEval knowledge-update 子集 | 真实分布下的泛化检查 | 与合成短对话的分布差异要写明 |
| P3（可选） | MemoryAgentBench FC-SH/MH | 多跳冲突补充 | 不能直接检验话语分类 |

每个外部数据集都先在小样本上做 pilot，测出真实的调用数、token、延迟和失败率，再决定跑多大规模。

---

## 6. 实验设计

### 6.1 Baselines

| ID | 方法 | 是否必须 | 用途 |
|---|---|---|---|
| B0 | Sliding window | 必须（XJ10） | 短期上下文 |
| B1 | Rolling summary | 必须（XJ10） | 摘要记忆 |
| B2 | Vector RAG（按轮切分） | 必须（XJ10） | 无状态的相关性检索 |
| **B3** | **LLM 自由更新**（ADD/UPDATE/DELETE/NOOP） | **必须** | 与 StateLedger 使用**同一抽取 prompt 和 backbone**，用来单独分离 M1 的贡献 |
| B4 | Full context | 参考 | 上下文和成本都不受限的参考值，不算公平的成本 baseline |
| — | Mem0、CUPMem | 可选 | 成熟系统对照；CUPMem 在 LedgerDial 上很贵，只在子集上跑 |

所有方法共用同一个 backbone、embedding 和 judge。外部框架在存储、重试和额外调用上的差异要在报告中注明。

### 6.2 消融

| 消融 | 要回答的问题 | 优先级 |
|---|---|---|
| − 语义分类（即 B3） | 显式的话语类别能否降低 FIR | **必做** |
| − 确定性迁移（LLM 拿到语义事件后自己决定最终状态） | 规则执行本身有没有独立收益 | **必做** |
| 裁决策略：从不 / 总是 / 按需 | RQ2 | 建议 |
| − 时间字段（只保留当前状态） | history 和 as-of 的收益 | 实现时间语义后再做 |
| − 开放 schema / 依赖图；+ GRPO | — | 延期 |

### 6.3 指标

**账本层**：直接检查状态是否写对。只适用于有结构化存储的方法（StateLedger、B3、Mem0、CUPMem）。

- **FIR（False Invalidation Rate）**：在金标中应保持有效的 (entity, slot, 版本) 里，被系统失效、覆盖或改值的比例。观察时点：每个不改变状态的话语之后，以及对话结束时。
- **MUR（Missed Update Rate）**：金标要求更新的地方，系统没有正确更新的比例。
- **迁移准确率**：系统执行的迁移与金标逐轮期望迁移一致的比例。
- **实体/槽位归属准确率**。

**回答层**：适用于所有方法。

- **CFA**：当前事实准确率。
- **SMR**：回答中使用了 `stale` 值的比例，只在相关题目上统计；回答"未知"单独计数。
- **PRO**：纠错或撤回之后仍然给出旧值的比例。
- **Wrong-value rate**：回答中使用了 `wrong` 值（假设、他人、历史）的比例，是回答层的过度更新指标。
- history / as-of 准确率，来源匹配率。

**成本层**：写入和读取两侧的输入、输出 token 和调用次数；裁决器的调用次数和耗时；每段对话、每道题、每道答对的题的成本；有缓存时同时报告冷缓存和热缓存。

### 6.4 统计方法

- 同一段对话中的题目共享记忆状态，**不是独立样本**。所有置信区间都在**对话层面做 clustered bootstrap**（95% CI）。STALE 一例就是一段对话，所以按例重采样。
- 同一数据、同一 backbone 下优先报告**配对差异**的绝对百分点和区间，不只报"提升 X%"。
- 严格区分 dev 调参和 test 结果；另外按表述家族分开报告，检验泛化。

### 6.5 控制变量

所有方法共用 backbone、embedding、judge；LLM 调用按输入哈希缓存，温度为 0；随机数固定种子。只换 embedding 的敏感性实验视预算决定。

### 6.6 错误归因

不能从最终答错直接推断"失效处理出错"。错误分到五个阶段：抽取 → 实体/槽位归属 → 迁移/裁决 → 检索 → 生成。LedgerDial 有逐轮金标，前三个阶段都可以自动判定。

---

## 7. 当前进展（截至 2026-10-20）

| 步骤 | 内容 | 状态 |
|---|---|---|
| 00–02 | 选题、调研、方案、两版英文 proposal | 完成；proposal 在 Step 06 修订 |
| 03 | LLM 客户端（缓存 + token 计数）、STALE 评测管线 | 完成 |
| 04 | STALE 50 例：全上下文 vs CUPMem | 49/50 完成（1 例因 OpenCode 403 未跑） |
| 05 | LedgerDial 生成器 v1 + dev 20 段 | 完成；语义在 Step 07 修订 |
| 06 | 按评审修订方案（本文档） | 完成 |
| 07 | LedgerDial v2：新语义、逐轮迁移金标、表述风格，重新生成 dev 20 段 | 完成（dev v2：363 轮全部通过校验，268 题） |

STALE 结果（49 个共有样本，backbone 为 deepseek-v4.1-flash，judge 为 gemini-3.1-flash-lite）：

| Method | T1 SR | T1 PR | T1 IPA | T2 SR | T2 PR | T2 IPA | Overall | $/例 |
|---|---|---|---|---|---|---|---|---|
| 全上下文 | 56.0 | 8.0 | 32.0 | 20.8 | 0.0 | 29.2 | 24.3 | 0.057 |
| CUPMem | 88.0 | 88.0 | 76.0 | 83.3 | 75.0 | 75.0 | 80.9 | 0.518 |

**当前阻塞**：OpenCode Go 工作区从 10-19 凌晨起返回 403，可能是触发了周限额，需要在控制台确认。在此之前，凡是需要 backbone 的工作都无法开展；LedgerDial 的生成走 Gemini，不受影响。

---

## 8. 工程实现

按 AGENTS.md 的原则，结构随需要逐步增加，不预先建完。目前已有：

```
stateledger/        llm.py（客户端）· stale.py / stale_eval.py · full_context.py · ledgerdial/
scripts/            STALE 运行与评测 · LedgerDial 生成 · 结果对比
prompts/            所有 prompt
tests/              确定性逻辑的单元测试
data/               子集 uid、LedgerDial 数据（raw 数据不入库）
```

计划新增（Step 08 以后）：

- `stateledger/memory/`：StateLedger（抽取、归属、迁移、存储、读取、裁决）和各个 baseline。各方法之间不互相 import。
- `stateledger/eval/`：LedgerDial 的账本层、回答层、成本层指标，以及 clustered bootstrap。

---

## 9. 时间线（从第 2 周起重排，共 10 周）

| 周 | 工作 | 验收产出 | 放弃条件 / 风险控制 |
|---|---|---|---|
| 1（已完成） | STALE 管线、两个 baseline、LedgerDial v1 | Step 03–05 | — |
| 2 | 修订方案（Step 06）；LedgerDial v2 语义 + 重新生成 dev + 人工检查（Step 07） | 新方案；dev v2 | 金标质量不过关就先人工构造小集 |
| 3 | 评测器（账本层、回答层、成本层）；B0–B2、B4 在 dev 上跑通 | 基线表（dev） | **需要 backbone**；OpenCode 未恢复就换提供商 |
| 4 | StateLedger M1 + M3 MVP；B3 LLM 自由更新 | 端到端 MVP，三个最小场景的单元测试通过 | 不引入依赖图 |
| 5 | dev 迭代 + 两个必做消融 | 开发集结果 | 第 5 周末如果 RQ1 没有收益，回查标签和机制，不扩系统 |
| 6 | 生成 test 60 段并人工检查；正式 test 运行 | 主结果表 + CI | 冻结 prompt 和阈值 |
| 7 | M4 按需裁决（RQ2） | 成本–准确率曲线 | 如果时间不够，保留 M1 主线 |
| 8 | STALE 上的 StateLedger（不退化 + 成本）；LongMemEval KU 子集 | 外部验证 | 预算不足就只做 STALE |
| 9 | 错误归因、trace 可视化、案例 | 分析章节 | 不再加模块 |
| 10 | 报告、README、复现脚本 | 最终交付 | 冻结功能 |

**关键里程碑**：第 4 周末有端到端 MVP；第 6 周末能用 test 结果回答 RQ1；第 8 周末至少有一个外部验证。

**预算**（按 Step 04 实测单价估算，DeepSeek V4.1 Flash off-peak）：后续约 $90–140，其中必做部分约 $35–50。最大的不确定因素是 StateLedger 自身的写入成本，要等 MVP 实测后再更新。

---

## 10. 风险与对策

| 风险 | 对策 |
|---|---|
| backbone 不可用（OpenCode 403） | 先确认原因；必要时换提供商，并在新 backbone 上重跑全部 baseline |
| LedgerDial 太直白、模板化，导致分数虚高 | 多种表述家族，部分隐式表达，dev/test 按家族划分，按家族分开报告 |
| 抽取漏召回 | 原文存储兜底；单独报告抽取阶段的错误率 |
| 受控槽位限制了泛化 | 在报告中写明；开放 schema 列为 Future Work |
| 在 STALE 上不如 CUPMem | 事先说明 STALE 的定位是不退化检查；报告成本对比 |
| RQ1 没有收益 | 如实报告；用分阶段错误归因解释原因 |

---

## 11. 预期成果与简历写法

**最低交付**：

- 能运行的 StateLedger 记忆库；
- LedgerDial 生成器与数据；
- 可追溯的审计 trace；
- 至少 5 个 baseline（B0–B4）和 2 个消融；
- 带置信区间、成本和失败案例的结果；
- README、架构图和复现脚本。

**结论的写法**：不预先承诺"提升多少个百分点"。我们要回答的是：通过对照和消融，区分话语生命周期这件事的收益、代价和失效边界分别是什么；如果没有显著改进，就解释失败原因。

**简历模板**（方括号中的内容必须由实测结果填写）：

> **StateLedger — Lifecycle-Aware Memory for LLM Agents** | Python, SQLite, LLM APIs, Evaluation Harness
> - Designed an auditable agent-memory system with semantic event classification and deterministic lifecycle transitions for updates, corrections, evidence withdrawals and non-updating utterances.
> - Built LedgerDial, a reproducible multi-turn benchmark with per-turn gold state transitions, to evaluate stale-memory misuse and erroneous invalidation.
> - Benchmarked against sliding-window, summarization, vector-retrieval and LLM-update baselines: **[verified result]** under **[matched conditions]**.
> - **[Optional]** Selective adjudication reduced **[verified write-side cost]** while preserving **[measured update accuracy]**.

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

**2026 年下半年的重叠工作（修订时新增）**
- Stale, Misattributed, or Late: Where Personal Memory Fails Before Generation — Deng & Sinchaisri, [arXiv 2610.10265](https://arxiv.org/abs/2610.10265)
- When Memory Updates but Behavior Does Not (StateAuditor) — Sun & He, [arXiv 2608.01619](https://arxiv.org/abs/2608.01619)
- MemTrace: Probing What Final Accuracy Misses in Long-Term Memory — Long et al., [arXiv 2606.17328](https://arxiv.org/abs/2606.17328)

**评测方法论**
- MemDelta — [arXiv 2606.29914](https://arxiv.org/abs/2606.29914)
- EvalMem — [arXiv 2609.22231](https://arxiv.org/abs/2609.22231)
- The Memory Trust Gap — [arXiv 2609.01852](https://arxiv.org/abs/2609.01852)
- MemTrapBench — [arXiv 2608.20202](https://arxiv.org/abs/2608.20202)
- MemFail — [arXiv 2605.26667](https://arxiv.org/abs/2605.26667)


> 未核实项：Memory-R1 的官方代码链接；A-MEM、MemGPT、LoCoMo 的细节来自既有知识；2610.10265、2608.01619、2606.17328 只核对了标题、作者和摘要，没有读全文；部分 2026 年论文为 workshop 或预印本，数字只作参考。
