# Step 01：英文一页正式 Proposal（LaTeX）

- 日期：2026-10-18
- 对应计划：开题提交材料。代码工作顺延到 Step 02。

## 目标

把中文方案 `docs/PROJECT_PROPOSAL.md` 压缩成一份英文的正式 project proposal，满足以下要求：
- 学术写作风格，用连贯段落，不用要点列表；
- 正文在对应位置引用具体文献；
- 正文控制在一页以内，参考文献另起一页（这是课程 proposal 的常见约定）。

## 做了什么

- `docs/proposal/proposal.tex`：正文分五节，依次为 Motivation and Problem、Related Work、Proposed Method、Evaluation Plan、Expected Outcomes。
- `docs/proposal/references.bib`：14 条 BibTeX，全部在正文中引用。
- `docs/proposal/proposal.pdf`：编译结果。正文 1 页，参考文献 1 页。
- `.gitignore`：加入 LaTeX 中间文件（`*.aux`、`*.log`、`*.bbl` 等）。
- `docs/PROJECT_PROPOSAL.md`：更新 arXiv 2606.01435 的论文标题（见踩坑记录）。

## 流程

1. **确认工具链**。本机已安装 MacTeX，`pdflatex`、`latexmk`、`bibtex` 都可用。
2. **核对引用元数据**。逐篇打开 arXiv 摘要页，核对标题和完整作者列表，包括 STALE、2606.01435、LightMem、Memory-R1、Mem0、Zep、A-MEM、LongMemEval。其余条目（MemGPT、DeepSeekMath、MemoryAgentBench、Supersede、TOKI、MemDelta）使用前一步调研时已确认的信息。
3. **组织内容**。每节对应中文方案的一部分：
   - 动机一节引用 STALE、MemoryAgentBench、LongMemEval 和 Supersede 的关键数字；
   - 相关工作一节按"记忆系统 → 冲突消解 → RL → 评测方法"的顺序串成一段；
   - 方法一节把 M1–M5 写成连续的叙述；
   - 评测一节写数据集、baseline、指标和控制变量。
4. **排版**。`article` 10pt、0.75in 页边距、Times 字体；`natbib` 数字引用（`abbrvnat`）；用 `titlesec` 压缩节标题间距；参考文献用 `\footnotesize`。
5. **编译**：
   ```bash
   cd docs/proposal
   latexmk -pdf proposal.tex
   latexmk -c        # 清理中间文件
   ```
6. **检查**。用 `pdftotext` 确认第 1 页以正文结尾、第 2 页只有参考文献；把第 1 页渲染成图片目测版式。日志中没有未定义引用。

## 结果

- `proposal.pdf`：2 页，第 1 页为正文，第 2 页为参考文献（14 条）。
- 正文约 900 词。

## 踩坑记录

- **同一篇论文在不同版本中标题不同**。arXiv 2606.01435 的 v1 标题是 "Don't Ask the LLM to Track Freshness"，当前摘要页标题是 "Reliable Post-Retrieval Assembly for Agent Memory: Separating Evidence Extraction from Policy Execution"。
  - 解决：BibTeX 使用当前标题，中文方案里两个标题都写上，避免以后找不到这篇论文。
- **正文放不进一页时，先删内容，不要缩字号**。第一次编译时正文刚好占满第 1 页，参考文献落到第 2 页。没有通过缩小字号或页边距硬塞，而是保留"正文一页 + 参考文献另起"的格式。
  - 如果课程要求"含参考文献共一页"，需要把正文删减约三分之一。优先压缩 Related Work，再合并 Expected Outcomes。
- **BibTeX 中没被引用的条目不会出现在 PDF 里**。The Memory Trust Gap 最初也写进了 bib，但正文没有引用，所以已从 bib 中删掉，保持两边一致。
- **作者列表不要凭记忆写**。Memory-R1 的作者有 13 位，其中 Jinhe Bi 容易漏掉。所有条目都已对照 arXiv 页面核对。

## 遗留问题与下一步

- 标题下方的 `[Team Members]` 需要替换为真实姓名和学号。
- 若课程有指定模板或字数限制，需要相应调整。
- 下一步（Step 02）：搭最小代码骨架（LLM 客户端 + 缓存 + token 计数），用 STALE 官方脚本跑通裸 backbone 和 CUPMem 的 50 例评测。
