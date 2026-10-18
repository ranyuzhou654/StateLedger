# Step 02：严格一页版 Proposal

- 日期：2026-10-18
- 对应计划：开题提交材料。代码工作顺延到 Step 03。

## 目标

在 Step 01 的版本（正文一页、参考文献另起一页）之外，再做一份**正文和参考文献合计严格一页**的压缩版。原版保留不动。

## 做了什么

- 新增 `docs/proposal/proposal_onepage.tex` 和编译好的 `proposal_onepage.pdf`。与原版共用 `references.bib`，不复制 bib。
- 正文从约 900 词压缩到约 650 词：
  - 五节结构保持不变；
  - 删掉 MemGPT、LightMem、TOKI 三处引用，以及与主线关系较弱的句子（例如 query analyzer 的细节、错误归因的具体层级）；
  - 合并评测一节中重复的数据集描述。
- 参考文献从 14 条减到 11 条。改用 `biblatex`，作者超过 3 人时缩写为 "et al."，字号 `\scriptsize`。Memory-R1（13 位作者）这类长条目因此只占两行。
- 去掉页码（`\thispagestyle{empty}`），页边距从 0.75in 改为 0.7in。

## 流程

1. 复制原版结构，逐节删减，保证每个论点仍有对应引用。
2. 编译：
   ```bash
   cd docs/proposal
   latexmk -pdf proposal_onepage.tex
   latexmk -c proposal_onepage.tex
   rm -f proposal_onepage-blx.bib proposal_onepage.run.xml
   ```
3. 用 `pdftotext` 确认 PDF 只有 1 页，且最后一行是参考文献；渲染成图片目测版式；确认日志中没有未定义的引用。

## 结果

- `proposal_onepage.pdf`：1 页。正文五节，参考文献 11 条，页面底部留有少量空白。

## 踩坑记录

- **biber 在本机无法运行**。报错为 `biber: extracting arm64 binary with lipo failed`，是 MacTeX 2024 自带的 biber 在 Apple Silicon 上解包失败。
  - 解决：biblatex 改用 `backend=bibtex`。日志里会出现一条 "Using fall-back bibtex backend" 的警告，属于正常现象，不影响输出。
  - 如果以后需要 biber 独有的功能，可以执行 `sudo tlmgr update biber`，或用 Homebrew 安装 biber。
- **`sorting=none` 与 bibtex 后端不兼容**。加上这个选项后，日志一直报 "There were undefined references" 和 "Please (re)run BibTeX"，多跑几遍也不会消失，虽然 PDF 里的引用编号显示正常。
  - 解决：去掉 `sorting=none`，使用默认的按作者姓名排序。正文中引用编号不再按出现顺序递增，这在学术文档中是常见做法。
- **biblatex 会生成额外的中间文件**，即 `*-blx.bib` 和 `*.run.xml`，`latexmk -c` 不会清掉它们，需要手动删除。`.gitignore` 已忽略 `*.bbl`、`*.aux` 等，这两个文件现已加入 `.gitignore`。

## 遗留问题与下一步

- 两个版本中的 `[Team Members]` 都需要替换为真实姓名。
- 以后改动方案时，两个 `.tex` 要同步修改。如果只需要提交一个版本，建议以本压缩版为准。
- 下一步（Step 03）：搭最小代码骨架（LLM 客户端 + 缓存 + token 计数），跑通 STALE 上裸 backbone 和 CUPMem 的 50 例评测。
