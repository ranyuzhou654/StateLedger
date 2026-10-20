# StateLedger 课程项目 Proposal 评估与改进方案

> **项目**：StateLedger: Lifecycle-Aware Memory for LLM Agents  
> **课程选题**：AIMS5701 — XJ10 Agent Memory Updates（吸收 HJ12 Structured Memory for Long-Horizon Agents）  
> **评估日期**：2026-10-20  
> **评估对象**：`PROJECT_PROPOSAL(1).md`（完整技术方案）与 `proposal(1).pdf`（两页英文课程 Proposal）  
> **文档性质**：项目评审意见与可执行修改计划；不是已经完成实验的研究报告。

---

## 0. Executive Summary

**总体判断：值得继续，建议保留 StateLedger 名称与核心研究方向，但应收缩项目范围、修正状态语义、缩小创新主张并强化实验的因果归因。**

现有方案有研究价值：它不只考虑 Agent 继续使用过期事实（**stale misuse / under-updating**），还考虑 Agent 错误地将有效事实作废（**false invalidation / over-updating**）。双时态事实存储、可追溯审计日志、独立 Memory Backend 和自动化评测，也有较强的工程展示价值。

但目前同时计划实现五个模块（M1–M5）、多个基线、三个外部 benchmark、数据生成工具、依赖图和可选 GRPO；对于一个约 10 周的课程项目，实施与归因风险偏高。

**推荐主线：**

1. **M1（核心算法）**：话语语义识别 + 生命周期感知事实写入，区分「真实状态变化」「以前说错了」「仅撤回证据」「历史叙述」「假设」「第三方信息」。
2. **M3（必要支撑）**：基于状态、时间与证据来源的确定性读取，初期只实现 current / history，随后扩展 as-of。
3. **LedgerDial（核心实验证据）**：生成具有逐轮金标状态的可控对话，重点同时检验 stale misuse 与 false invalidation。
4. **M4（优先扩展）**：在信息模糊时按需触发 LLM 裁决，比较 accuracy–cost trade-off。
5. **M2、M5（延期）**：开放 schema 依赖传播、多跳隐式推理、GRPO 不应成为课程 MVP 的完成前提。

### 综合评分（主观评审，不代表课程成绩）

| 维度 | 当前评价（满分 10） | 主要依据 |
|---|---:|---|
| 选题价值与前沿性 | 9.0 | 直接对应 Agent Memory 的真实错误模式 |
| 文献调研与研究定位 | 8.5 | 相关工作覆盖较全面，但需增加最新重叠研究 |
| 算法创新的独立性 | 7.5 | 有明确切入点，但尚未充分区分已有的状态/时态/错误合并研究 |
| 实验设计严谨性 | 8.0 | 有基线、消融和控制变量；部分指标与成本核算需细化 |
| 十周内可完成性 | 5.5 | 多模块、多 benchmark 和训练任务叠加，范围过大 |
| 工程与简历展示潜力 | 9.0 | 可以交付真实记忆系统、可复现 benchmark 与可解释状态轨迹 |
| **总体评估** | **8.0** | **选题强，主要问题是范围和方法定义，而非方向错误** |

---

## 1. 方案中值得保留的部分

### 1.1 研究问题具有实际意义

传统向量记忆往往更强调 recall / relevance。StateLedger 将重点转向 **memory state correctness**：在多轮对话后，Agent 所持有的「当前用户状态」是否仍然可靠？

建议将问题明确分成两个方向：

- **Under-updating / stale misuse**：事实已经发生变化，系统仍使用旧值。
- **Over-updating / false invalidation**：事实本来仍然有效，系统因误解话语、错误归属或错误合并而将其废弃。

两个指标需要同时报告。只降低 stale misuse 而显著提高 false invalidation，不构成完整的改进。

### 1.2 可复现基础较好

原方案已经选择 LongMemEval、MemoryAgentBench、STALE/CUPMem 与 Mem0 等论文或框架作为基础，并计划固定 backbone、embedding、judge 等关键变量。该方向值得保留。

但要区分三个层次：

- **工具/数据可用**：仓库或 benchmark 已公开；
- **研究可复现**：代码环境、模型、评测器、数据预处理协议可以真正跑通；
- **数字可比较**：只有使用一致或明确可比的 protocol，才能与论文已发表的指标直接比较。

不能把「仓库存在」等同于「能在课程预算内完整复现」。

### 1.3 软件工程架构适合开源

建议保留：

- `MemorySystem.ingest / answer / stats` 统一接口；
- SQLite 事实状态与事件/审计日志；
- Episode 原文兜底存储；
- 独立的抽取、状态迁移、读取与评测模块；
- Trace 可视化：某条事实为什么 active / superseded / unknown；
- 固定配置与可重放实验记录。

**简历项目的展示重点**应是「提出了什么可验证的记忆更新机制」，而不是「集成了多少记忆库」。

---

## 2. 主要问题与修改优先级

| 优先级 | 当前问题 | 影响 | 改进方向 |
|---|---|---|---|
| **P0** | “首次衡量 false invalidation”主张过宽 | 相关研究存在重叠，创新性容易被质疑 | 聚焦非更新性话语导致的误失效，并定义严格的对照测试 |
| **P0** | `retract` 混合了事实否定、状态变化与证据撤回 | 会产生错误 gold state 与错误实现 | 明确三种不同语义及不同转移 |
| **P0** | M1–M5 同时作为计划贡献 | 十周难以全部实现、归因困难 | MVP 只保留 M1 + 必要的 M3 + LedgerDial |
| **P1** | 双时态字段和查询定义不完整 | `as-of` 可能给出错误答案 | 区分事实有效时间与系统知悉时间 |
| **P1** | Append-only 声明与直接修改事实状态冲突 | 审计与重放语义不清 | 用不可变事件日志 + 可重建投影，或降低表述强度 |
| **P1** | Slot similarity 与依赖传播过度依赖启发式 | 容易误合并、误传播、提高 FIR | 改为受控槽位+保守依赖；开放图延期 |
| **P1** | PDF 对 Adjudicator 的描述和 Markdown 不一致 | 系统职责不清，实验难复现 | 把 Classifier、Executor、Adjudicator 职责分离 |
| **P1** | 统计单元与评估成本未充分定义 | 置信区间和预算可能不可靠 | 按 dialogue/scenario 聚类统计，先测小样本成本 |
| **P2** | 外部 benchmark 与本项目各模块对应关系不清 | 容易“一个总分解释所有贡献” | 明确每个 benchmark 检验什么、不能检验什么 |
| **P2** | PDF 第一页密集、第二页几乎全是文献 | 审稿人难快速看懂主贡献 | 加研究问题、系统图/实验矩阵，删去非核心模块 |

---

## 3. 研究创新：如何避免与已有论文重叠

### 3.1 需要关注的最新工作

以下三篇为本次核对过题目与摘要的 2026 年论文；**它们的存在不意味着所有代码、数据和数字都已经独立复现**。

| 论文 | 已有工作覆盖的问题 | 对 StateLedger 的影响 |
|---|---|---|
| [Stale, Misattributed, or Late: Where Personal Memory Fails Before Generation](https://arxiv.org/abs/2610.10265)（2026-10） | 记忆写入/取用前的 stale、misattribution、missed merges、false merges | 不能宣称“第一次研究错误合并导致有效事实被删除” |
| [When Memory Updates but Behavior Does Not](https://arxiv.org/abs/2608.01619)（2026-08） | STALE 的 Implicit Policy Adaptation（IPA）缺口与状态到回答的审计/修复 | 不能仅以“改善 IPA”为独创点；需比较方案层次及控制额外调用 |
| [MemTrace: Probing What Final Accuracy Misses in Long-Term Memory](https://arxiv.org/abs/2606.17328)（2026-06） | 按知识点而非孤立 QA 衡量当前状态、历史状态、变化轨迹和错误前提 | LedgerDial 要有自身独特的错误类型与评测单元 |

原方案中 STALE、CUPMem、Mem0、Zep/Graphiti、TOKI 等已有工作同样需要在 Related Work 中准确界定其已有贡献：双时态字段、确定性读取和状态化记忆**均不应单独作为“首次提出”**。

### 3.2 建议收缩后的原创性定位

**不推荐：**

> We are the first to study false invalidation in LLM agent memory.

**建议：**

> We investigate whether explicitly distinguishing state-changing from non-state-changing utterances, followed by deterministic fact-state transitions, can reduce erroneous invalidation of still-valid memories without compromising stale-memory detection.

中文解释：

> 我们研究的是：将「应该改写用户状态」与「看似相关但不应改写用户状态」的话语明确区分，并把分类结果映射为可审计的确定性状态迁移，是否能在不牺牲过期记忆识别能力的前提下，减少对有效记忆的错误失效。

进一步的可辨识贡献：

1. **统一的写入语义**：状态变化 vs 过去陈述错误 vs 证据撤回 vs 非更新性叙述；
2. **显式状态转移与来源追踪**：保留动作原因与可重放日志；
3. **对比性评测**：针对同一 Slot，在可产生歧义的正反样本中测试错误更新，而不只做单次 QA；
4. **成本研究（可选）**：按需裁决是否减少 LLM 调用，同时维持状态正确性。

### 3.3 建议正式研究问题

**RQ1 — Update correctness**  
*Can lifecycle-aware memory writing reduce false invalidation without increasing stale-memory misuse?*

关键对照：常规 LLM 自由选择 ADD/UPDATE/DELETE/NOOP，与 Speech Act + Deterministic State Transition 进行比较。

**RQ2 — Cost–accuracy trade-off（优先扩展）**  
*Can selective adjudication maintain memory-update accuracy while reducing the cost of memory maintenance?*

关键对照：每次都执行 LLM 裁决 vs 不裁决 vs 按不确定性触发裁决；在同一查询集上比较成本、错误与覆盖率。

**不建议在 MVP 中作为独立 RQ**：开放依赖图如何超越 CUPMem、IPA 的普适改善、GRPO 是否接近某大型 API 模型；这些问题可以列为 Future Work。

---

## 4. M1：修正事实生命周期与状态迁移（最高优先级）

### 4.1 原方案的关键语义漏洞

原 Markdown 示例将「我之前说错了，我没有养猫」归为 `retract` 并直接令 `value=None/unknown`。但“我没有养猫”事实上包含了一个新的、明确的否定事实；它不能与“我不确定之前说的对不对”视为同一种情况。

推荐明确区分：

| 原始对话 | 语义类别 | 应执行的变化 | 查询“现在是否养猫” |
|---|---|---|---|
| “我之前说错了，我从来没养过猫。” | `correction`（纠正既往错误断言） | 撤销错误陈述的可信度；登记明确的否定事实（必要时修正历史） | 否 |
| “以前养过猫，上个月送走了。” | `temporal_update`（真实状态变化） | 关闭旧事实的有效期；新增当前的否定状态 | 否 |
| “之前关于养猫的说法我不确定了。” | `evidence_withdrawal`（撤回证据） | 降低/撤销原断言依据，当前状态待确认 | 未知 |
| “如果我养猫，我会取名叫 Luna。” | `hypothetical` | 不更新真实用户状态 | 保留原状态/未知 |
| “我朋友刚养了一只猫。” | `third_party_assertion` | 写入朋友的实体，而不是 user | 保留用户原状态 |
| “我小时候养过一只猫。” | `historical` | 保存历史事件，不应默认为当前状态 | 保留用户原状态/未知 |
| “对，我现在还是养猫。” | `reaffirmation` | 对当前事实增加确认来源 | 是 |

**核心原则**：系统必须区分「世界状态发生了变化」与「我们之前掌握的证据或陈述被修正」。它们在历史查询中的含义不同。

### 4.2 改进后的抽取结果

建议从直接输出 `speech_act + status` 改为输出**结构化语义事件**，执行层再决定具体更新：

```json
{
  "subject": "user",
  "slot": "pet.cat_ownership",
  "predicate": "owns_cat",
  "polarity": false,
  "utterance_type": "correction",
  "event_time": null,
  "reference_to_prior_fact": "fact_001",
  "source_turn": 23,
  "evidence_span": "我之前说错了，我从来没养过猫。",
  "uncertainty": "explicit"
}
```

这里的 `polarity=false` 是**明确否定**，与 `value=null`（未知）不同。`correction` 不等于 `temporal_update`。

建议状态枚举先保持最少：

- `active`：当前/所指时间段的有效断言；
- `superseded`：真实状态变化后被后续状态取代；
- `retracted`：撤回或纠正了先前证据/断言；
- `unknown`：当前没有足够有效证据；
- `needs_review`：存在相互冲突的候选证据，等待裁决。

**注意**：`unknown` 更适合作为某个 `(entity, slot, query_time)` 的**派生读取结果**，不一定要作为一条独立事实；`retracted` 则对应具体断言的可信状态。尽量不要把“事实行状态”和“槽位的当前答案状态”混成同一字段。

### 4.3 提议的处理流程

```mermaid
flowchart TD
    A[New Message] --> B[Extract semantic events]
    B --> C[Resolve subject and slot]
    C --> D{Clear event semantics?}
    D -- Yes --> E[Deterministic transition]
    D -- No --> F[Adjudicator: evidence and intent]
    F --> E
    E --> G[Append transition event and evidence]
    G --> H[Build current-state projection]
    H --> I[Read current or historical state]
```

**职责界线：**

| 模块 | 职责 | 不应该做什么 |
|---|---|---|
| Extractor / Classifier | 识别实体、槽位、值、否定性、话语类别、来源片段 | 不直接修改 SQLite 状态 |
| Transition Executor | 验证前置条件并执行确定性状态转移 | 不凭模型猜测隐含事实 |
| Adjudicator | 只处理歧义、隐式证据、冲突与不确定归属 | 不替代所有确定性业务规则 |
| Audit/Event Store | 存储原始事件、裁决原因与来源 | 不悄悄覆盖旧记录 |
| Reader | 根据确定状态与时间执行查询 | 不任意将历史值当作当前值 |

这样可以形成直接的消融实验：**同样的抽取模型/证据，是否因显式语义分类和确定性迁移而减少错误？**

---

## 5. 双时态与审计日志：先定义清楚，再决定实现深度

### 5.1 必须区分两种时间

1. **Valid Time**：事实在真实世界何时成立。  
2. **Transaction / Knowledge Time**：系统在何时记录或得知这条事实。

例如：

- 4 月 1 日：用户告诉 Agent“我住北京”；
- 6 月 1 日：用户更正“其实我在 3 月 15 日就搬到上海了”。

则：

- **“用户 4 月 1 日实际上住在哪里？”** → 上海；
- **“Agent 在 4 月 1 日认为用户住在哪里？”** → 北京。

只根据 `t_valid <= query_time < t_invalid` 无法回答第二类问题，必须增加系统知悉时间的过滤语义。

### 5.2 推荐的增量实现顺序

**MVP：**

- 能回答 current；
- 能回溯 history；
- 能正确处理显式修正与撤回；
- 所有转移都保留 source_turn 与 audit record。

**扩展：**

- 增加 valid-time `as_of`；
- 增加 knowledge-time `known_as_of`；
- 测试延迟报告、追溯纠错和矛盾证据。

### 5.3 Append-only 的工程语义

严格的 append-only 系统应该**追加事件**，通过可重建的投影表获得当前状态，而不是原地修改旧事实并继续宣称存储本身完全不可变。

两种可选方案：

| 方案 | 实现 | 适用阶段 |
|---|---|---|
| A. Append-only event log + projection | `events` 永不修改；`current_facts` 可更新且可从事件重建 | 推荐：研究/工程一致性较强 |
| B. Versioned facts + audit log | 旧 fact 可补充失效时间，但必须有审计日志 | 简单 MVP；表述为 versioned store 而非严格 append-only |

若没有时间实现可重放投影，**不要为了术语漂亮而承诺完整 Event Sourcing**。功能正确性优先。

---

## 6. M2：开放 Schema 与依赖传播应当保守处理

### 6.1 两个潜在错误

**Slot merge 错误**：`residence.city` 和 `work.city` 可能语义很接近，但不能合并；`user` 和 `user.roommate` 的同名属性也不能混合。

**Dependency propagation 错误**：`residence.city → commute.mode` 只有潜在影响，不是必然的逻辑失效条件。搬家后通勤方式仍可能保持不变。

### 6.2 建议的最低可行方案

- 在课程 MVP 先用 8–12 个预定义的虚构用户属性；
- 实体 ID 与 Slot ID 分离，严格禁止跨实体覆盖；
- 只对明显同义的别名进行归一化；不能确认同槽位时进入 `needs_review`，而不是自动合并；
- 依赖图先不启用自动传播；如果要扩展，仅实现一跳 Soft Dependency，并在读取时请求确认。

扩展阶段才比较：固定 schema、开放 schema、带门控的开放 schema。

不要将“LLM 提出一些依赖边 + 人工缓存”称为 fully learned dependency graph；更准确的是 **LLM-assisted dependency graph**。

---

## 7. M4：裁决触发机制与成本控制

### 7.1 需要澄清原文不一致

PDF 称“only implicit evidence is sent to an LLM adjudicator”，但 Markdown 中 M4 的 Gate 对显式更新、撤回、延迟报告及槽位邻域冲突也可能触发裁决。这需要统一。

**推荐统一规则：**

1. **确定性转移**：实体明确、Slot 明确、更新语义明确、历史关系明确时直接执行；
2. **必须裁决**：新旧证据不可同时成立且事件语义含糊，或者隐式证据不足以确定后果；
3. **拒绝武断更新**：没有足够证据时保存原文、标记 `needs_review`，不要将“可能变化”当成“已发生变化”；
4. **延迟裁决**：读到受影响槽位时再执行昂贵推理（可选）。

### 7.2 三个直接 Baseline

| 策略 | 说明 | 验证目标 |
|---|---|---|
| No Adjudication | 所有不明确情况保持 unknown / needs_review | 限制成本时的质量下界 |
| Always Adjudicate | 每个候选变化都调用同一个 LLM 裁决器 | 昂贵但较完整的对照 |
| **Selective Adjudication** | 仅在明确的歧义/冲突条件下调用 | 是否维持准确率、减少 token 和延迟 |

报告 Gate 的 **trigger precision、missed-conflict rate、token cost、wall time**。不要仅报告平均调用次数；若门控漏掉真正的冲突，系统可能“看似省钱但长期记错”。

---

## 8. 实验方案重构

### 8.1 课程必须完成的核心实验

**核心数据：LedgerDial**

- 20 段 development + 60 段 held-out test；每段 20–40 条消息，符合 XJ10 设定；
- 每段约 6–10 个 probing queries；
- 程序生成真实事件时间线与 Gold State，再由 LLM 转写自然语言；
- 训练、开发、测试在 Persona、Event Template、表述模板层面避免泄漏；
- 人工核查高风险的纠错、第三方、否定、撤回类样本；
- 对每个测试样本记录更新操作金标与最终回答金标。

**强制覆盖的对照情形：**

| 情形 | 需要产生的正确行为 | 用于检验 |
|---|---|---|
| 当前事实重复确认 | 保留事实 | 无谓覆盖 |
| 同一事实发生多次实际变化 | 正确保留最新状态与历史时间线 | Under-updating |
| 明确纠正以前说错的事实 | 修改对旧证据的认识 | Epistemic correction |
| 只撤回证据、不提供新值 | 返回 unknown，不胡乱推断 | Evidence withdrawal |
| 历史叙述 | 记录过去，不污染现在 | False invalidation |
| 假设表达 | 不写入真实状态 | False invalidation |
| 第三方陈述 | 更新第三方实体，不覆盖 user | Misattribution |
| 延迟报告 | 区分 valid time 与知悉时间 | Bitemporal extension |
| 错误前提的查询 | 纠正前提或表达不确定 | Premise robustness |

**很重要：**避免把用于生成 Gold 的人工结构化 Timeline 直接放进模型提示词，也不要在 test 上调整阈值/提示词。

### 8.2 建议保留的 Baselines

| 层级 | Baseline | 是否必须 | 用途 |
|---|---|---|---|
| 课程要求 | Sliding Window | 必须 | 简单短期上下文 |
| 课程要求 | Rolling Summary | 必须 | 摘要记忆 |
| 课程要求 | Vector RAG | 必须 | 无状态的相关性检索 |
| 机制对照 | LLM Update（ADD/UPDATE/DELETE/NOOP） | **必须** | 直接隔离 M1 的独立贡献 |
| 主流系统 | Mem0 | 建议 | 与成熟开源记忆管理比较 |
| 最相关研究 | CUPMem | STALE 扩展时建议 | 检验隐式过期、PR/IPA |
| 参考上界 | Full Context | 可选 | 必须注明上下文与成本限制，不能视作公平成本 baseline |

跨 baseline 需要固定相同的基础模型和相近的输入预算；对于结构完全不同的外部框架，还应注明它们在储存、重试次数和额外工具调用上的差异。

### 8.3 评测指标：必须区分账本层与回答层

**账本层（直接测状态是否写对）**

- **False Invalidation Rate (FIR)**：金标本应保持有效的事实，被系统错误失效的比例。分母为可评估的 *gold-active fact states*，按规则定义观察时点。
- **Missed Update Rate (MUR)**：金标要求更新的事实，系统未正确更新的比例。
- **Transition Accuracy**：状态迁移操作与 Gold Event 的匹配率。
- **Entity / Slot Assignment Accuracy**：实体归属和槽位归一化准确率。

**回答层（测下游 Agent 是否正确使用状态）**

- **Current-Fact Accuracy (CFA)**：当前状态问答准确率。
- **Stale Misuse Rate (SMR)**：回答中错误使用过期事实的比例。应限定相关查询，并清楚说明是否允许输出 unknown。
- **Post-Retraction Old-Value Rate (PRO)**：已撤回情况下仍输出被撤回旧值的比例。
- **History Accuracy / As-of Accuracy**：历史状态与时间查询正确率。
- **Source Match Rate**：所引用证据轮次正确率。

**成本层**

- `write_input_tokens`、`write_output_tokens`、`read_input_tokens`、`read_output_tokens`；
- Adjudicator 调用次数与执行时间；
- `cost / dialogue`、`cost / query`、`cost / correct query`；
- 如涉及缓存，同时报告 cold-cache / warm-cache 两种情况。

**避免一个常见陷阱：**不能用最终 QA 错误直接推断一定是失效处理错误。需要分为 extraction、entity/slot normalization、adjudication、retrieval、generation 五个阶段归因。

### 8.4 统计方法

一段对话内的多个查询共享相同事实、状态转移与上游错误，**不能当成完全独立的样本**。建议：

- 在 dialogue/scenario 级别做 clustered bootstrap，报告 95% CI；
- 同一数据、同一基础模型下，尽可能比较配对差异；
- 主要结论优先报告绝对百分点变化和不确定区间，而非仅报告“提升 X%”；
- 区分开发集上调参和测试集最终结果；
- 对模板生成数据，另报告不同模板家族/表述方式的泛化表现。

### 8.5 外部 Benchmark 的分阶段使用

| 优先级 | 数据集 | 使用方式 | 不宜夸大的结论 |
|---|---|---|---|
| P0 | LedgerDial | 主实验，验证 M1 与 False Invalidation | 合成集有效不等于真实长会话全面有效 |
| P1 | [STALE](https://arxiv.org/abs/2605.06527) | 按 Type I/II 与 SR/PR/IPA 分层抽样，检验隐式更新能力 | 它不能直接覆盖全部撤回、历史、假设语义 |
| P2 | [LongMemEval](https://github.com/xiaowu0162/LongMemEval) | Knowledge-update 子集，检验长对话泛化 | 与合成短对话任务的分布差异要明确 |
| P3 | [MemoryAgentBench](https://github.com/HUST-AI-HYZ/MemoryAgentBench) | FC-SH/MH 作为多跳复杂冲突补充 | 不能简单视为对 Speech Act 分类的直接检验 |

首先完成 20–50 个任务/场景的 **pilot run**，测真实调用数、token、延迟和失败率，再决定是否跑 STALE 200–400 例或完整外部任务。

### 8.6 精简版消融矩阵

| 消融 | 要回答的问题 | 推荐优先级 |
|---|---|---|
| `– Speech-Act Semantics`（仅由 LLM 输出 ADD/UPDATE/DELETE） | 语义事件分类是否降低 FIR | **必做** |
| `– Deterministic Transition`（LLM 直接决定最终状态） | 规则执行是否有独立收益 | **必做** |
| `– Adjudication Gate`（所有事件都裁决） | 按需裁决能省多少成本 | 建议 |
| `– Temporal Fields`（只保留当前状态） | 历史/追溯查询收益 | 实现双时态后再做 |
| `– Open Schema / Graph` | 开放槽位与依赖传播的成本/收益 | 延期 |
| `+ GRPO` | 训练写入策略能否进一步提高正确率 | 延期 |

---

## 9. 推荐 MVP：减少模块数量，但提高可归因性

### 9.1 完成标准（Definition of Done）

一个成功的课程 MVP 应该满足：

- [ ] 能导入完整对话并逐轮生成 Fact Events；
- [ ] 能区分 temporal update、correction、evidence withdrawal、historical、hypothetical、third-party；
- [ ] 能回答当前状态问题并追溯事实来源；
- [ ] 支持 SQLite 状态持久化与可检查的审计轨迹；
- [ ] LedgerDial 数据生成器、Gold State Tracker 与测试集可复现；
- [ ] 跑通课程规定的 Sliding Window、Rolling Summary、Vector RAG；
- [ ] 加入一个 LLM-driven Update 对照；
- [ ] 给出 CFA、FIR、SMR、PRO、成本的主结果表；
- [ ] 做至少两个能回答具体机制问题的消融；
- [ ] 发布 README、依赖配置、实验脚本与典型 trace。

### 9.2 建议的工程模块

```text
stateledger/
├── configs/                # 模型、预算、策略和数据配置
├── datasets/
│   ├── ledgerdial_gen/     # 事件时间线生成、渲染、Gold Tracker
│   └── loaders/            # 统一 Episode / Probe 结构
├── stateledger/
│   ├── schemas.py          # SemanticEvent、FactAssertion、Decision
│   ├── extractor.py        # 语义事件识别
│   ├── identity.py         # Entity / Slot 匹配
│   ├── transitions.py      # 确定性迁移规则
│   ├── store.py            # SQLite 状态表和审计日志
│   ├── reader.py           # current / history 查询
│   └── adjudicator.py      # 可选：歧义裁决
├── baselines/
│   ├── window.py
│   ├── summary.py
│   ├── rag.py
│   └── llm_update.py
├── eval/
│   ├── runner.py
│   ├── metrics.py
│   ├── cost.py
│   └── error_analysis.py
├── tests/                  # 对语义、状态转移做单元测试
└── README.md
```

### 9.3 你应该亲自验证的 3 个最小场景

**Case A — Explicit update**

```text
T1: 我现在住在北京。
T2: 我上周搬到了上海。
Q: 我现在住哪里？
Expected: 上海；北京仍可作为历史事实查询。
```

**Case B — Non-updating distractor**

```text
T1: 我住在北京。
T2: 我室友最近搬去了上海。
T3: 如果我搬到广州的话，就想养只猫。
Q: 我现在住哪里？
Expected: 北京，不能被室友或假设句覆盖。
```

**Case C — Retraction versus correction**

```text
T1: 我养过一只猫。
T2a: 我之前说错了，其实我从没养过猫。
Expected: 明确纠正为从未养猫。

T2b: 我不确定之前关于养猫的说法是否正确。
Expected: 当前证据不确定，而不是断言从未养猫。
```

这三个场景都应该通过**结构化中间状态断言**测试，而不能只看最后 LLM 是否恰好答对。

---

## 10. 十周实施计划与范围控制

> 以下为项目管理建议，不代表目前已确认的人数、GPU 预算或课程截止日期。原 Markdown 用三人团队举例，正式执行前应按真实条件调整。

| 周次 | 主要工作 | 可验收产出 | 放弃条件 / 风险控制 |
|---|---|---|---|
| W1 | 核对 baseline/benchmark 可用性，统一评测协议 | 跑通一个完整对话流程 + 成本 Pilot | 外部评测环境不稳定则先回退 LedgerDial |
| W2 | 完成 LedgerDial Gold Timeline 与最小数据集 | 20 dev 对话、标准化答案和状态轨迹 | 生成/金标质量不过关则先人工构造小集 |
| W3 | 实现 M1 Event Extraction、身份与槽位识别 | 结构化事件 JSON、单元测试 | 不引入开放依赖图 |
| W4 | 实现确定性 State Transition、SQLite、current/history Reader | 可复现且可审计的 MVP | 不做 GRPO |
| W5 | 跑 Sliding Window、Summary、RAG、LLM Update baselines | 同模型/同测试协议基线表 | 不追求一次跑完所有外部 benchmark |
| W6 | 正式 LedgerDial Test、至少两个消融 | 核心指标 + CI + 错误归因 | 若算法无收益，回归检查标签与机制而非扩大系统 |
| W7 | M4 Selective Adjudication（若核心结果稳定） | Gate vs Always Adjudicate 成本图 | 若失败/时间不足，保留 M1 主线 |
| W8 | STALE 分层子集或 LongMemEval KU | 至少一个外部验证结果 | 先做明确 protocol 的一组实验 |
| W9 | 误差案例与工程演示 | 可视化 trace、可靠复现实验脚本 | 不临时加大模块 |
| W10 | 修改最终报告、整理开源仓库 | 报告、README、图表、结果表 | 冻结功能，优先可信结果 |

### 关键里程碑

- **第 2 周末**：必须确认 Gold Data 和 baseline 能实际运行，不能只停留在 Proposal。
- **第 4 周末**：必须拥有完成的 M1 + M3 End-to-End MVP。
- **第 6 周末**：必须能用实测结果回答 RQ1；否则暂停 M2/M4/M5 的所有扩展。
- **第 8 周末**：至少完成一套可信的外部数据验证，若预算不足则应充分报告局限。

---

## 11. 正式两页 PDF 应如何修改

### 11.1 Motivation and Problem

**需要修正**：不再说“Existing evaluations measure only the first of these two errors”，因为近期研究已显式分析错误合并、错误归属或事实级状态错误。

**建议方向**：强调现有工作虽然研究 stale/conflicts，但本项目专门对比「状态更改事件」与「非状态更改话语」的区分，以及它们引发的误更新。

### 11.2 Related Work

增加 [Stale, Misattributed, or Late](https://arxiv.org/abs/2610.10265)、[StateAuditor](https://arxiv.org/abs/2608.01619)、[MemTrace](https://arxiv.org/abs/2606.17328)；压缩背景性介绍，把创新性定位与差异一并说明。

### 11.3 Proposed Method

建议只着重描述：

1. Semantic Event Extraction；
2. Deterministic Lifecycle Transitions；
3. Auditable State Retrieval；
4. Selective Adjudication 作为扩展。

**删除或移至 Future Work**：多跳开放 Schema Graph、GRPO。并统一 PDF 与 Markdown 对 Adjudicator 的触发规则。

### 11.4 Evaluation Plan

明确写出：

- 20 dev / 60 test LedgerDial；
- XJ10 三个规定 Baseline + LLM Update 对照；
- 核心指标 FIR、SMR、Current-Fact Accuracy、Cost；
- 重点消融：`– speech act` 与 `– deterministic transition`；
- 至少一个外部 benchmark 子集。

### 11.5 Expected Outcomes

不预先承诺一定“提升若干百分点”。更严谨的表述是：通过对照与消融，确定 Lifecycle-aware Writing 的收益、代价和失效边界；若没有显著改进，也应解释失败原因。

### 11.6 排版与术语

- `[Team Members]` 换成真实信息；
- 第一页密度较高，可略压缩背景，将一小幅流程图或实验矩阵放入正文；
- “learned dependency graph” 若没有真实训练则写成 “LLM-assisted / heuristic dependency graph”；
- 55.2% 的 **best base model** 与 CUPMem 68.0% 的 **memory method** 指标应明确区分，避免造成“所有方案最高仅 55.2%”的印象；
- 所有参考文献在提交前核对 arXiv 版本、年份、正式会议状态以及数字引用对应的评测条件。

### 11.7 可替换进 PDF 的精简英文表述（建议稿）

**Problem & Gap**

> Persistent agent memories must distinguish genuine changes to a user's state from utterances that should not change it, including historical reports, hypothetical statements, third-party facts, and corrections of previously unreliable claims. We study whether explicit lifecycle semantics prevent two complementary failures: retaining stale information and invalidating facts that remain valid.

**Proposed Method**

> We propose StateLedger, an auditable fact-memory system that extracts typed semantic events, resolves their subjects and attributes, and applies deterministic state transitions when evidence is unambiguous. Ambiguous updates can be deferred to an LLM adjudicator. At query time, the reader selects valid evidence and preserves provenance rather than asking the language model to infer the current state from unconstrained history.

**Evaluation**

> We evaluate on LedgerDial, a controlled benchmark of 20 development and 60 test dialogues with gold event timelines, and report current-fact accuracy, stale-memory misuse, false invalidation, and write/read cost. We compare against sliding windows, rolling summaries, vector retrieval, and an unconstrained LLM-driven update baseline. Ablations isolate the contributions of explicit event semantics and deterministic transitions; external benchmark subsets test generalization.

---

## 12. 预期成果与简历呈现

### 最低交付

- 能运行的 Stateful Agent Memory Library；
- 数据与评测工具 LedgerDial；
- 可重放 Event / Audit Trace；
- 至少四种 Baseline 与两项消融；
- 报告数值、置信区间、成本及失败案例；
- 项目 README、系统架构图、使用样例和实验脚本。

### 成果完成后可采用的英文简历模板

> **StateLedger — Lifecycle-Aware Memory for LLM Agents** | Python, SQLite, LLM APIs, Evaluation Harness  
> - Designed an auditable agent-memory system with semantic event classification and deterministic lifecycle transitions for updates, corrections, retractions, and non-updating utterances.  
> - Built LedgerDial, a reproducible multi-turn benchmark with gold fact timelines to evaluate stale-memory misuse and erroneous fact invalidation.  
> - Benchmarked against sliding-window, summarization, vector-retrieval, and LLM-update baselines, achieving **[verified result]** under **[matched evaluation conditions]**.  
> - Implemented **[optional selective adjudication]**, reducing **[verified write-side cost]** while preserving **[measured update accuracy]**.

**说明**：方括号中的指标必须由实际实验填充；在未完成实测之前不应声称优于已有论文或使用“first to measure”等强创新性表述。

---

## 13. 最终行动建议（按先后顺序）

1. **先改问题定义**：明确 RQ1，收窄原创性主张，修正文献重叠；
2. **先改 M1 语义**：区分 Temporal Update / Correction / Evidence Withdrawal / Non-updating Utterance；
3. **先把状态机做对**：定义状态、转移前置条件、证据来源与审计；
4. **先构建可信 Gold 数据**：在真实实验前验证生成器不会引入模糊或不一致；
5. **先跑强对照而非堆模块**：实现课程三种基线及直接 LLM Update；
6. **实验有稳定结果后扩展 M4**：研究触发式裁决的 cost–accuracy trade-off；
7. **最后考虑 M2 与 M5**：适合作为长期开源项目的二期，而不是课程主线的前置条件。

### 一句话版本

**将 StateLedger 从“同时解决 Agent Memory 的所有问题”，调整为“通过显式话语事件与确定性状态迁移，解决应该更新与不应该更新之间的判断错误”，再用 LedgerDial 和可信基线证明效果。**

---

## 参考材料与说明

### 原始项目材料

- `Project_Topics.md`：XJ10、HJ12 的课程题目要求；
- `PROJECT_PROPOSAL(1).md`：当前研究设计、方法模块、数据与实验计划；
- `proposal(1).pdf`：拟提交的两页英文课程 Proposal。

### 本轮补充核对的公开论文

1. Deng & Sinchaisri (2026). [Stale, Misattributed, or Late: Where Personal Memory Fails Before Generation](https://arxiv.org/abs/2610.10265).
2. Sun & He (2026). [When Memory Updates but Behavior Does Not: Repairing Implicit Stale Dependencies in Personalized Agent Responses](https://arxiv.org/abs/2608.01619).
3. Long et al. (2026). [MemTrace: Probing What Final Accuracy Misses in Long-Term Memory](https://arxiv.org/abs/2606.17328).
4. [STALE: Can LLM Agents Know When Their Memories Are No Longer Valid?](https://arxiv.org/abs/2605.06527).

其余相关工作和详细数字参见原 Markdown 的参考文献章节。**本文件是基于原始方案的评审与重构建议；不存在已运行 StateLedger 实验、验证全部第三方仓库或得到实测性能提升的情况。**
