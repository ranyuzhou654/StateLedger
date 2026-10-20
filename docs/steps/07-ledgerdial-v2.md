# Step 07：LedgerDial v2（新的生命周期语义 + 逐轮迁移金标 + 表述风格）

- 日期：2026-10-20
- 对应计划：PROJECT_PROPOSAL.md 修订版 §4.3、§5.1；第 2 周

## 目标

按 Step 06 修订后的语义重写 LedgerDial 生成器，并重新生成 dev 集。具体要做到：

- 把原来的 `retract` 拆成三种不同的结局：纠错、变为否定、撤回证据，并加上再次确认；
- 区分"明确否定"（NONE）和"未知"（UNKNOWN），"未知"只在读取时推导；
- 加入"以前有没有过"类问题，用来区分纠错和真实变化；
- 导出**逐轮的期望迁移**，用于账本层评测（FIR、MUR、迁移准确率）；
- 去掉自动依赖传播（M2 已延期）；
- 引入表述风格：dev 用 direct 和 conversational，indirect 留给 test。

## 做了什么

- `stateledger/ledgerdial/timeline.py`：
  - 事件类型改为与方案一致：assertion、reaffirmation、temporal_update（值为 NONE 表示"不再有"）、late_update、correction（`new_value` 为替代值或 NONE）、evidence_withdrawal、historical、hypothetical、third_party、filler。
  - 存在类槽位（宠物、过敏）的三种结局按 `seed % 3` 轮流分配，保证每个 split 内的数量均衡。
  - 新增"说错了并给出正确值"的纠错链，概率 0.35，例如"我说住 Boston 是口误，其实一直住 Denver"。
  - 新增再次确认，概率 0.7。
  - 删除"搬家导致通勤失效"这条链，通勤改为普通的值槽位。
  - `sample_spec(id, seed, styles)` 按 `seed % len(styles)` 分配表述风格。
- `stateledger/ledgerdial/gold.py`：
  - `track()` 返回 `(ledger, transitions)`。ledger 中每个版本带 `status`（active/superseded/retracted）、valid_from/valid_to、source_turn 和 recorded_turn。
  - transitions 是每一轮应当执行的操作列表：open / supersede / retract / add_past / confirm。
  - 纠错时，被纠正的版本改为 retracted，替代值从原版本的 valid_from 起生效（因为它"一直如此"）。
  - `current_value()` 在有 active 版本时返回其值（可能是 NONE）；讨论过但没有 active 版本时返回 UNKNOWN。
  - 新增 `ever_value()`：变为否定时返回原来的值，纠错时返回 NONE，撤回证据时返回 UNKNOWN。
  - 删除 `unknown_current` 状态和依赖传播。
- `stateledger/ledgerdial/probes.py`：新增 temporal_negation、ever_after_negation、correction、ever_after_correction、evidence_withdrawal、reaffirmed 六类题，删除 propagated 题。金标是 NONE 或 UNKNOWN 的题，以及 premise 题，标为需要 LLM judge。
- `stateledger/ledgerdial/ontology.py`：通勤槽位去掉 `depends_on`，加上 `past_q`；宠物和过敏加上 `ever_q`。
- `stateledger/ledgerdial/render.py`：每种新类型都有对应的渲染指令，同时检查用户消息里的关键词（纠错看替代值，变为否定看原值）；校验标签加上 reaffirm、correction、uncertain；风格随对话一起传给渲染器。
- `prompts/ledgerdial_render.txt`：新增纠错、撤回证据、变化、确认的框架规则，以及三种风格的定义。
- `prompts/ledgerdial_verify.txt`：新的 10 类标签。
- `scripts/gen_ledgerdial.py`：新增 `--styles` 参数（默认 `direct,conversational`）；输出中加入 `style` 和 `transitions`。
- `tests/test_ledgerdial.py`：重写为 9 个测试，包括三种结局的 current/ever 读取、带替代值的纠错回溯、不改变状态的话语、晚报回溯、确定性、每题唯一、结局均衡、风格均衡。全部 15 个测试通过。
- `data/ledgerdial/dev.jsonl`：用 v2 重新生成（v1 留在 git 历史里）。

**三种结局的金标对照**（单元测试 `test_three_ways_a_pet_claim_can_end`）：

| 用户后来说 | 事件 | 现在有猫吗 | 以前有过猫吗 |
|---|---|---|---|
| "I don't have those two goldfish anymore." | temporal_update → NONE | NONE | 有（原来的值） |
| "it was never true that I have a cat named Miso" | correction → NONE | NONE | NONE |
| "I'm not sure if that shellfish allergy I mentioned is accurate" | evidence_withdrawal | UNKNOWN | UNKNOWN |

## 流程

```bash
.venv/bin/python -m pytest -q tests
# 先用 3 个 seed 试渲染，三种结局各一个，人工查看表达是否到位
.venv/bin/python scripts/gen_ledgerdial.py --split dev --n 20 --seed-base 2000 --workers 2
```

- seed 从 v1 的 1000 起改为 2000 起，避免和 v1 混淆。test 集以后使用另一个 seed 段，并加上 `--styles direct,conversational,indirect`。
- 生成器仍然是 gemini-3.1-flash-lite（免费层，每分钟 15 次）。重新生成一次约 21 分钟，大部分时间在等 429 退避。

## 结果

`data/ledgerdial/dev.jsonl`（294KB）：

| 项 | 数值 |
|---|---|
| 对话 | 20 段，每段 32–40 条消息；direct 10 段、conversational 10 段 |
| 事件 | assertion 150、filler 76、temporal_update 53（其中 6 个变为否定）、historical 20、correction 16（7 个否定 + 9 个带替代值）、reaffirmation 15、hypothetical 13、evidence_withdrawal 7、third_party 7、late_update 6 |
| 探测题 | 268 道：current_after_update 46、history 46、as_of 32、premise 27、historical_robust 20、distractor_robust 20、stable 20、correction 16、reaffirmed 15、ever_after_correction 7、evidence_withdrawal 7、temporal_negation 6、ever_after_negation 6 |
| 金标 | 241 道是具体值，20 道是 NONE，7 道是 UNKNOWN；214 道程序匹配，54 道需要 LLM judge |
| 校验 | 第一遍 6/363 轮不合格，修复后全部通过（0/363） |

**人工抽查**：试渲染的 3 段对话加上 conversational 风格下的 6 个高风险轮次，框架都正确。例如：

- 纠错："I realized I made a mistake earlier when I said I had a cat; I actually don't have a cat named Miso at all."
- 撤回证据："I'm actually not sure if that shellfish allergy I mentioned earlier is accurate, so I need to double-check with my doctor."
- 变为否定："I'm sad to say I don't have those two goldfish anymore."

## 踩坑记录

- **随机抽风格会导致不均衡**：第一次生成时 direct 14 段、conversational 6 段。改为按 seed 轮流分配，并加了测试。
- **免费层限速让重新生成变慢**：第二次生成要重新渲染一半对话（风格变了，缓存 key 也变了），用时约 21 分钟，前台命令超时后转入后台。以后生成 test（60 段）预计需要 1 小时左右，最好直接在后台运行。
- **"不再有"和"未知"必须分开表示**：v1 用 `NONE` 同时表示"撤回后没有值"和"明确没有"，这样无法测出撤回证据和纠错的区别。v2 中 NONE 是一个可以存储的否定值；UNKNOWN 不存储，只在读取时推导。
- **纠错不等于变化**：带替代值的纠错（"一直住 Denver"）中，替代值的 valid_from 要回溯到被纠正值的 valid_from。否则 as-of 题会错误地认为用户"在某天之前住 Boston"。
- **小瑕疵（未处理）**：有一轮纠错消息里，用户顺带请求"推荐不需要照顾宠物的爱好"，助手列了几个爱好。这些是助手的建议，不是用户的事实，没有违反校验规则；但如果被测系统把它们当成用户爱好，就会出错。先记录下来，人工检查时留意。

## 遗留问题与下一步

- **人工全检**（方案要求 dev 全检）：363 轮还需要组员逐条过一遍，记录一致率。特别注意纠错、撤回证据、变为否定、第三方这几类。
- **类型样本量偏少**：third_party 只有 7 段、late_update 只有 6 段、evidence_withdrawal 只有 7 题，dev 上的置信区间会很宽。生成 test 时可以考虑给这些类型设最低配额。
- test 集（60 段，seed 段另选，加入 indirect 风格）还没有生成。
- 按用户要求，Step 08（评测器 + baseline）和 Step 09（StateLedger MVP）暂不开始。
