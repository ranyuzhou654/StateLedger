# Step 06：按外部评审修订方案

- 日期：2026-10-20
- 对应计划：方案修订（PROJECT_PROPOSAL.md 修订版第 2 周）

## 目标

根据外部评审（`docs/StateLedger_Proposal_Review_and_Revision_Plan.md`，GPT 撰写）和 Step 03–05 的实测结果修订方案，具体包括：

- 收窄创新主张；
- 修正生命周期语义；
- 缩小 MVP 范围；
- 重写实验设计和时间线；
- 让 Markdown 方案、STORY 和两份 LaTeX proposal 的说法一致。

本步只改文档，不改代码。

## 做了什么

- `docs/StateLedger_Proposal_Review_and_Revision_Plan.md`：评审原文入库，作为修订依据。
- `docs/PROJECT_PROPOSAL.md`：大幅重写（约 650 行）。
  - §2 相关工作基本保留，修改了各篇的"我们如何用"，并新增 §2.6，介绍 3 篇重叠工作；
  - §0、§1、§3–§11 全部重写。
- `docs/STORY.md`：
  - 故事里的"撤回"拆成纠错（从来没养过猫）和撤回证据（周会是不是周四拿不准）；
  - 依赖传播改为"可能已变化，被问到时提示"；
  - 固定科目，开放科目延期；
  - 写入成本作为第二个研究问题，并引用 CUPMem 的实测；
  - 删除"第一份测过度更新的卷子"的说法。
- `docs/proposal/proposal.tex`、`proposal_onepage.tex`：按新的定位重写正文，并重新编译 PDF。
  - 完整版：正文 1 页，参考文献在第 2 页；
  - 严格一页版：正文和 9 条参考文献合计 1 页。
- `docs/proposal/references.bib`：新增 3 条（deng2026stale、sun2026stateauditor、long2026memtrace），作者和标题都对照 arXiv 摘要页核对过。

## 流程

1. **逐条核对评审意见**：评审新提到 3 篇 2026 年论文，先核对每篇的摘要，确认它们实际做了什么。
   - **2610.10265**（Deng & Sinchaisri）：研究 false merge，即修订被归错槽位后悄悄删掉了当前值。这本质上是一种过度更新，所以"首次测量 false invalidation"的说法不成立。但它研究的是**槽位分配**层面的误删，不涉及话语语义。
   - **2608.01619 StateAuditor**（Sun & He）："LLM 提议 + 确定性代码校验"，在回答阶段修复 IPA，在 STALE 上提高 5.0 pp。这说明这个结构已有先例；IPA 也已经有人专门处理。
   - **2606.17328 MemTrace**（Long et al.）：以"类型化事实"为评测单元。"按事实出题"已经不新了。
2. **判断哪些意见采纳、哪些需要根据实测修正**（结论见下表）。
3. **修订各文档**：重写 PROJECT_PROPOSAL，修改 STORY，重写两份 LaTeX，并编译检查页数。
   ```bash
   cd docs/proposal
   latexmk -pdf proposal.tex
   latexmk -pdf proposal_onepage.tex
   latexmk -c proposal.tex proposal_onepage.tex
   rm -f *-blx.bib
   ```

**评审意见的处理**：

| 评审意见 | 处理 | 落实位置 |
|---|---|---|
| "首次测量 false invalidation"过宽（P0） | 采纳。改为"区分改变状态与不改变状态的话语，能否在不增加 stale misuse 的前提下降低 false invalidation" | PROPOSAL §0、§3.1；两份 PDF |
| retract 混合了纠错、真实变化和撤回证据（P0） | 采纳。拆成 temporal_update（含变为否定）、correction、evidence_withdrawal，另加 reaffirmation；"未知"改为读取时推导，不作为事实行的状态 | PROPOSAL §1.2、§4.3；STORY；Step 07 改数据 |
| M1–M5 范围过大（P0） | 采纳。MVP = M1 + M3（current、history）+ LedgerDial；M2、M5 移到 Future Work | PROPOSAL §0、§4.7 |
| 双时态定义不完整（P1） | 采纳。区分 valid time 和 knowledge time，`known_as_of` 作为扩展 | PROPOSAL §4.4 |
| append-only 的说法与实现冲突（P1） | 采纳方案 B：带版本的事实表 + 审计日志，不声称严格的 append-only | PROPOSAL §4.4、§2.3 TOKI |
| 槽位相似度合并和依赖传播是启发式的（P1） | 采纳。使用受控槽位；不自动传播；以后扩展时称为 LLM-assisted | PROPOSAL §4.7；STORY |
| PDF 和 Markdown 对裁决器的描述不一致（P1） | 采纳。统一为三条触发规则 | PROPOSAL §4.1；两份 PDF |
| 统计单元未定义（P1） | 采纳。按对话做 clustered bootstrap；FIR、MUR 在账本层定义 | PROPOSAL §6.3、§6.4 |
| 增加 LLM 自由更新对照 | 采纳，并作为**必做的 B3**：同一抽取 prompt、同一 backbone | PROPOSAL §6.1、§6.2 |
| STALE 作为 P1 外部 benchmark | **修正**：Step 04 中 CUPMem 在 STALE 上已达到 80.9（IPA 76/75），我们的 M1 不是为隐式冲突设计的，所以 STALE 改为"不退化检查 + 成本对照"，不作为要赢的 benchmark | PROPOSAL §2.1、§5.2 |
| M4 作为第 7 周的可选扩展 | **修正**：实测 CUPMem 每例约 870 次调用，是全上下文的 9 倍，成本缺口最确定，所以升为 **RQ2** | PROPOSAL §3.2、§4.6 |
| 10 周计划从第 1 周开始 | **修正**：按实际进度重排。STALE 和 LedgerDial v1 已完成，但记忆系统还没开始写，backbone 也被封 | PROPOSAL §7、§9 |
| PDF 中 55.2% 和 68.0% 容易混淆 | 采纳。明确前者是"最强的裸模型"，后者是"专门设计的记忆方法" | 两份 PDF |

## 结果

- PROPOSAL、STORY 和两份 PDF 的定位、方法、指标和时间线现在一致。
- 新的研究问题：
  - **RQ1**：话语分类 + 确定性迁移 vs LLM 自由更新，比较 FIR 和 SMR；
  - **RQ2**：从不裁决、总是裁决、按需裁决的成本与准确率。
- 没有新的实验结果。

## 踩坑记录

- **评审只看到了最初的方案文档**，不知道 Step 03–05 的实测结果。因此不能照单全收，有 3 条需要根据实测修正（见上表）。这也说明评审意见要先核对，再决定是否采纳，包括它引用的论文：3 篇都读过摘要后才写进方案。
- **完整版 PDF 第一次编译时正文溢出到第 2 页**。删掉 Memory-R1/Supersede 那句话，并压缩方法描述后，正文回到 1 页以内。
- **同一篇论文的作者名在评审中是缩写**（"Long et al."），写 BibTeX 前到 arXiv 核对了完整作者列表。

## 遗留问题与下一步

- 新引用的 3 篇论文只读了摘要，写最终报告前要读全文，特别是 2610.10265 对 false merge 的定义，以及 StateAuditor 的调用预算对照。
- `[Team Members]` 仍需替换。
- 下一步（Step 07）：按 §4.3 的新语义改 LedgerDial 生成器，包括新事件类型、"以前有没有过"类问题、逐轮迁移金标、表述家族，然后重新生成 dev。
