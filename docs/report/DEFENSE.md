# StateLedger 答辩提纲

[中文报告](StateLedger-Report-ZH.pdf) · [英文报告](StateLedger-Report.pdf) · [一页摘要](StateLedger-Brief-ZH.pdf) · [A1 中文海报](../poster/stateledger_zh.pdf) · [A1 英文海报](../poster/stateledger.pdf)

## 三分钟中文讲解

### 从一条真实的实验轨迹开始

用户 3 月 25 日说在 Cedar & Pine Studio 工作，4 月 11 日又提起 2017 年在 Lumen Analytics 的经历。问他现在在哪上班，直接让模型维护记忆的基线给出了旧雇主。新消息明明是回忆，却覆盖了当前事实。换一种情况，用户今天才告诉你三周前就换了工作，还需要把过去这三周的记录改过来。

我们研究的是，智能体能否在发生真实变化时及时更新，在遇到回忆、假设、转述时保留仍然有效的记忆。

### 方法和实验

StateLedger 把每条事实记成一系列版本。版本同时保存两种时间，事实何时生效，以及系统在第几轮得知它。模型从本轮用户消息中提取人物、属性、取值和语义。执行器按语义更新账本。真实变化保留旧历史，纠错撤销错误记录，撤回证据则让事实变为不确定。冲突或含糊的候选可再交给模型复核。回答时根据问题选择所需版本。

我们用了 20 段开发对话。原评测 60 段里有 18 段做过早期试跑，因此又先固定方法和主要比较，再生成另外 60 段复验。九种方法使用同一 Qwen3-4B 骨干。检索共用 BGE-M3，回答由 Gemini 评分。每个区间都按整段对话配对抽样。

### 三个发现

第一，复验里，StateLedger 答对 784 题中的 705 题，基线 B3 答对 521 题。只看有失效候选值的 394 题，旧值误用从 74 次降至 8 次。直接检查账本，活动事实错误率也下降了 12.34 个百分点。

第二，Qwen 的优势最清楚地出现在已经记对的事实上。面对后来的干扰，两种方法事前都正确的 89 处事实，StateLedger 丢失 1 处，B3 丢失 73 处。反过来，跟踪 665 个版本第一次写入，StateLedger 还比 B3 多错 13 个。换成 Phi，情况反过来，首先改善的是第一次写入。

第三，按需裁决比每个候选都复核少用 36.7% 的写入调用，答对总数相同。但完全跳过裁决只少答对两题。当前查询量下，写入加读取的总 token 仍高于全文。

### 结论

固定属性、需要追溯新旧值时，版本账本值得用。遇到开放属性，要保留原始证据。LongMemEval 知识更新的 78 题中，开放账本答对 37 题，直接检索用户原话答对 64 题。对只能确定大致时间的陈述，也应保留这种不确定性。

## Two-minute English version

On March 25, a user tells the assistant they work at Cedar & Pine Studio. On April 11, they mention a job they had back in 2017. Our free-update baseline now gives the old employer as the current one. A genuine job change creates the opposite problem. If the user reports it late, even a question about last week may need a different answer.

StateLedger stores versions of facts, with an effective date and a record of when the system learned each fact. A language model extracts candidates. Rules distinguish a change from a correction, a withdrawal or a recollection. The reader selects the version that fits the question.

We developed on 20 synthetic English dialogues. After an initial evaluation, we fixed our methods and measured nine systems on another 60 dialogues from the same generator. They shared the same four-bit Qwen backbone. We resampled entire dialogues to compare methods.

In that replication, StateLedger with selective review answered 705 of 784 questions correctly. The free-update baseline answered 521. On 394 questions with an invalid alternative, stale uses fell from 74 to eight.

The most revealing comparison tracks facts that both systems got right before a distracting remark. StateLedger lost one of 89. The baseline lost 73. Yet StateLedger made more mistakes when it first encountered a fact.

Selective review used 36.7 percent fewer write calls than reviewing every candidate. Skipping review entirely cost only two correct answers. The observed volume of questions did not cover the cost of writing the ledger.

Our clearest finding is that a typed version history can protect facts through distractions. For unfamiliar attributes, we would keep the original text accessible. On LongMemEval knowledge updates, direct retrieval outperformed our open-topic adapter.

## 现场演示

打开阅读包的 `index.html`，选择“逐题追溯”。无需网络。三个例子均来自复验，具体原文、日期和回答可在查看器中复核。轮次从 0 起算。

| 题号 | 操作 | 想说明的事 |
|---|---|---|
| `replication-01-p9` | 从第 12 轮移动到第 18 轮，核对当前雇主 | 讲过去的工作经历不该改写现职。比较原 B3 和补充写入说明的 B3-P，后者保住了当前雇主 |
| `replication-19-p10` | 对 3 月 5 日这个固定日期，比较第 13、14 轮 | 3 月 16 日才得知变化，账本把有效起点回填到 2 月 23 日。B3 最后选了旧公司，却被原判接受。报告附录 F 说明复核分歧 |
| `replication-29-p2` | 看第 4 轮用户消息，再对照生成器时间线 | 2 月 28 日用户说已经换工作，但未说具体日期。系统和标注不一致，文本本身也不足以唯一确定 2 月 25 日的雇主 |

源码目录可先运行 `python3.11 -S -m scripts.replay_trace --html` 生成同一份查看器。

在筛选菜单选以 R 开头的三个选项，可以分别查看补充指令、改写问题或开放历史记录后正误发生变化的例子。先看原回答，再看右侧“补充实验”展开的对照。按研究需要保留所有方向的变化。

还可以选择“写入补读后正误变化”或“所问属性曾从闲聊补写”。例如，搜索 `replication-06-p9`，展开右侧“空候选补读与直接执行”。用户请助手代拟面试后的邮件，系统却把 job 当作了雇主。左侧第 0 轮能核查原话。右侧依次给出直接执行、补读、仅补城市和雇主的回答。限制属性也没挡住这个错误。这里重读发生在写入时，另一个对照是回答时回看原文。

## 常见追问

| 问题 | 可以直接回答的要点 | 报告位置 |
|---|---|---|
| 89 处是从哪里来的？ | 复验有 120 次干扰。先限制在干扰前两种方法都记对的位置，剩 89 次。单列未筛选结果，避免把条件损失率推广到全部事实。 | 第 6 节 |
| FIR 真能表示误删吗？ | 原口径也计入从未写对的值，还会在后续轮次重复计错。因此另按每个版本计一次。复验中由对变错的版本为 3 对 99。 | 第 5、7 节及附录 G |
| 如果从来不更新，岂不也能保住旧值？ | 把最后一轮改成明确更新，同一前文下要求两个方向都答对。四种方法都答对了 120 次显式更新，保持分支只有 Selective 与 Never 各 94 次、全文 90 次、B3 为 11 次。 | 第 13 节 |
| 如果给 B3 更好的提示词呢？ | 只补充写入说明，活动检查错误从 511 降到 384，缩小了约一半的差距。起初记对后再出错的检查从 333 降为 76，起初已错的检查却从 178 上升到 308。Selective 有 259 次错误。最终答对数依次为 521、614、705。Selective 比改过说明的基线多答对 91 题，其中 55 题来自历史和日期。Phi 的 B3 用同一说明反而从 831 升到 955 次错误。 | 附录 G、L |
| 判分器会对相同回答给出不同判决吗？ | 会。复验 B3-P 有 365 条回答与本题至少一种主方法完全相同，沿用同题原判。改用跨题缓存会改变其中两条判决，少答对 1 题，多 2 次干扰值误用，过期误用不变。 | 附录 L、第 [82 步](../steps/82-same-probe-grades.md) |
| B3 是否少拿了一组信息？ | B3 自由选操作，输入表示、执行方式和读取方式都不同。补做相同读法、交叉读取器和固定候选实验。同用 M3 时，Selective 仍多答对 113 题。仅给四操作模型增加预测类别的收益不稳定。 | 第 9 节 |
| 误用少是否只是更爱说不知道？ | 复核覆盖两组全部风险题。R 中基线误用的 78 题，Selective 答对 73、误用 4、弃答 1。所有有明确答案的风险题中，不必要弃答为 12 对 1，确有代价。 | 附录 F |
| 为什么不让模型反复读到有发现为止？ | Qwen 复验中，直接执行、补读一次和仅补城市与雇主分别答对 703、746、739 题，误填 2、100、20 次，旧值误用 9、15、13 次。限制属性减少 80 次误填，少答对的 7 题只分布在 5 段。这是事后分析。 | 附录 N、O |
| 为什么审查器没带来明显净提升？ | 复验与不审查相比改对 4 题、改错 2 题。无候选时审查器无事可做。策略间差值接近零，未预设非劣界值，不能声称等效。 | 第 10 节及附录 C |
| 什么时候更省 token？ | 按复验的固定历史和题型，约每段 22.03 题时与全文相交，实测每段 13.07 题。输入输出等权，无价格、时延和线上费用推断。 | 第 11 节及附录 B |
| 问句换种说法会怎样？ | 同一账本的 784 题从 705 题答对降到 622 题。检索已知问法并核对前提后为 697 题。78 组正反前提在解析层从 77 组降至 0 组、再恢复到 74 组。判错前提仍有可能生成正确答案。 | 第 15 节 |
| 高分是否来自题型？ | 有影响。普通当前题上，Selective 为 236/250，B3 为 240/250，全文为 234/250。相比全文多答对的 97 题中，70 题净增来自历史和日期。 | 附录 H |
| 为什么没有直接展示 719/784？ | 从未写入任何版本时回读全文，答对总数提高到 719，但旧值误用升至 11。它是独立测试的回读策略，主比较仍取原先锁定的系统。 | 第 15 节 |
| STALE 的 80.9% 是本方法的成绩吗？ | 它来自早期 DeepSeek 骨干上的 CUPMem，在共同的 49 例上按六格宏平均。当次未跑 StateLedger。新检验用 Qwen 和固定的 50 个样例，账本通过 25/150，原话检索 18/150，两者差值区间跨过零。 | 第 17 节 |
| 换模型还成立吗？ | 只在 Phi 上复验了写入。活动事实错误 509 对 831，第一次写错的版本 111 对 215。双方初始都对的 387 个版本里，终点丢失 33 对 22。保留优势依赖模型，不能用 Phi 推断回答正确率。 | 附录 I |
| 是否已有人工盲评？ | 没有。Gemini 判分，Codex 辅助遮蔽复核，两者可能共享偏差。R 中 180 条正确性抽样有 168 条一致。 | 第 18 节及附录 E、F |
| 能否用代码补救日期错误？ | 说清天数时，按原文回算让 Qwen 正确还原完整日期变更的次数从 28/120 增至 120/120。用户只说“大约两周前”，同一句话可以对应两个日期。在 A、R 原始 2,118 轮上，新增规则没有改变任何抽取候选。 | 附录 K |
| 能恢复过去的状态就说明日期正确吗？ | 每个前缀均可重放。若只看生效日早于报告日的 12 次变更，账本仅 2 次同时还原前一天和当天的值。11 次的文本生成提示舍掉了不足一周的天数。 | 第 2、12 节及附录 J、K |
