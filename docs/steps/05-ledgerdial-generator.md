# Step 05：LedgerDial 数据生成器 + dev 集（20 段）

- 日期：2026-10-19
- 对应计划：PROJECT_PROPOSAL.md §5.1（自建可控数据集），第 3 周

## 目标

实现方案中的 LedgerDial 生成管线（persona → timeline → gold state → probes → 渲染 → 校验），生成符合 XJ10 规格的 dev 集：

- 20 段对话，每段 20–40 条消息；
- 覆盖新增、多次修改、撤回、历史叙述，以及 STALE 不考的假设、第三方、晚报的变化和传播失效。

完成标准：

- gold 状态完全由程序计算；
- 每一轮对话都通过两层校验；
- 生成的数据可以确定性复现（固定 seed + LLM 缓存）。

## 做了什么

新增 `stateledger/ledgerdial/` 包，共 5 个模块；除渲染外都是纯确定性代码。

| 文件 | 作用 |
|---|---|
| `ontology.py` | 8 个槽位（城市、通勤、饮食、雇主、爱好、周会时间、宠物、过敏）的取值池、事实模板、问题模板和匹配关键词 `keyword()`。依赖关系只有一条：`commute.mode` 依赖 `residence.city` |
| `timeline.py` | 采样用户名和事件时间线。先生成若干条有序的"链"（例如先断言有宠物，之后撤回），再随机交错并插入闲聊轮；之后给每轮分配日期，并解析每个事件的有效区间（历史事件放在多年前，晚报的变化把生效时间往前推几周） |
| `gold.py` | 把事件重放成双时态账本，状态有 active / superseded / retracted / unknown_current 四种。提供 `current_value()` 和 `value_at()` |
| `probes.py` | 从时间线和账本生成探测问题。每题记录 `gold`，以及两类错误答案：`stale`（曾经正确、现已过时，用于统计欠更新）和 `wrong`（从来不是用户的当前状态，例如假设、他人的事、多年前的事，用于统计过度更新） |
| `render.py` | 用 LLM 把时间线写成自然对话，然后做两层校验，不合格的轮次逐轮修复，最多 2 轮 |

其他文件：

- `prompts/ledgerdial_render.txt`、`prompts/ledgerdial_verify.txt`：渲染和校验用的 prompt。
- `scripts/gen_ledgerdial.py`：生成一个 split，输出 `data/ledgerdial/<split>.jsonl`。
- `tests/test_ledgerdial.py`：7 个测试，覆盖更新、撤回、假设/第三方/历史不覆盖当前值、传播失效、晚报回溯、采样确定性、每个探测问题唯一。全部 13 个测试通过。
- `.env.example`：新增 `GENERATOR_*` 配置。生成器和被测 backbone 分开配置，避免"用自己生成的数据考自己"。

**事件类型与账本迁移规则**

| 事件 | 例子（渲染结果） | 账本 |
|---|---|---|
| assert | "I have my weekly team sync on Thursday at 3pm." | 新增 active 记录 |
| update | "I no longer have my sync on Wednesday at 9am; now it's Tuesday at 2pm." | 旧记录改为 superseded（`valid_to` = 新值生效时间），新增 active；依赖槽位改为 unknown_current |
| delayed_report | "about two weeks ago I stopped working at Orbital Freight and now work at Northwind Labs" | 同 update，但生效时间回溯到几周前 |
| retract | "It is not true that I have a penicillin allergy; that was a mistake." | 改为 retracted，不新增值 |
| historical | "back in 2016 I lived in Austin. It feels like a lifetime ago" | 新增一条带过去区间的 superseded 记录，不影响当前值 |
| hypothetical | "wondering hypothetically what it would be like if I work at Cedar & Pine Studio" | 不变 |
| third_party | "My roommate Sam … lives in Austin now." | 记在 `their roommate Sam` 名下，不影响用户本人的槽位 |
| filler | "tips on how to write a polite follow-up email" | 不变 |

**探测问题类型**：current_after_update、history、as_of、premise（需 LLM 判分）、retraction、historical_robust、distractor_robust、propagated（gold = UNKNOWN）、stable（早期信息一直有效，对应 HJ12）。

**两层校验**：

1. **程序校验**：
   - 每个事实轮的用户消息必须包含该值的关键词；
   - 任何一轮都不能提到别的轮次的事实值；
   - assistant 只能复述当前这一轮用户说过的内容（防止泄漏或编造）。
2. **独立 LLM 标注**：另一次调用只看用户消息、不看时间线，给每轮打标签（new_fact / update / retraction / past / hypothetical / other_person / chit_chat …）并填上槽位和值，结果必须与时间线一致。

## 流程

```bash
# .env 中 GENERATOR_* 指向 gemini-3.1-flash-lite（免费层）
.venv/bin/python -m pytest -q tests
.venv/bin/python scripts/gen_ledgerdial.py --split dev --n 20 --seed-base 1000 --workers 2
```

- 第 i 段对话的 seed 为 1000 + i，时间线、gold 和 probes 完全由 seed 决定。
- 渲染时温度为 0.8，校验时为 0；所有调用都缓存在 `.cache/llm/`，重复运行得到完全相同的文件。
- 一次完整生成大约 1 分钟，约 60 次 LLM 调用。免费层每分钟限 15 次，会触发 429，由客户端的退避重试处理。

## 结果

`data/ledgerdial/dev.jsonl`（247KB，已提交）：

| 项 | 数值 |
|---|---|
| 对话数 | 20 段，每段 14–20 轮用户发言，即 28–40 条消息（XJ10 要求 20–40） |
| 事件 | assert 152、update 58、filler 61、retract 20、historical 20、hypothetical 16、delayed_report 6、third_party 4 |
| 含传播失效（搬家导致通勤方式未知）的对话 | 12 段 |
| 探测问题 | 295 个：current_after_update 56、history 56、as_of 44、premise 43、stable 24、retraction 20、historical_robust 20、distractor_robust 20、propagated 12 |
| 判分方式 | 252 题程序匹配，43 题（premise）需 LLM judge |
| 校验 | 第一遍有 4/337 轮不合格，修复 1 轮后全部通过（0/337） |

按事件类型各抽了一轮人工查看（update、delayed_report、retract、historical、hypothetical、third_party、filler），框架都写得正确，没有泄漏其他事实。示例见上方表格。

## 踩坑记录

- **OpenCode 的 403 不是 5 小时限额**：过了将近 10 小时，所有 Go 模型仍然返回 `403 Workspace access denied`。Step 04 中"触发 5 小时窗口"的推测不成立，更可能是工作区级别的封禁或额度问题。需要用户去 OpenCode 控制台确认。因此本步改用 Gemini 作为生成器。
- **LLM 偶尔返回缺字段的 JSON**（`KeyError: 'assistant'`），导致整个生成中断。
  - 解决：渲染时校验输出格式，不合格就换一个后缀重试最多 3 次。后缀不同，缓存 key 也不同，不会把坏结果重复取回来。
- **校验器一开始太严**：它把闲聊里顺带的个人信息（"我想办个桌游之夜"）也标成了 new_fact，第三方那一轮也不填槽位。
  - 解决：prompt 里明确只关注被追踪的 8 个属性，其余都算 chit_chat。
- **闲聊话题和槽位冲突**：话题"如何开始学摄影"会让用户说出"想培养新爱好：摄影"。这会让被测系统把 hobby 记成 photography，和 hobby 的探测题冲突。这次校验器的报错是对的。
  - 解决：换成"如何收纳小衣柜"。**教训：闲聊话题本身不能隐含任何被追踪属性。**
- **标注器只抄部分值**（例如对 "a dog named Pepper" 只写 "dog"）。
  - 解决：值的比较允许"关键词出现"或"标注值是金标准值的子串"。
- **探测问题的两个 bug**：
  1. 搬家后的通勤槽位既出了 propagated 题，又被当作 stable 再出一次，两题重复，且 gold 都是 UNKNOWN；
  2. 周会时间改了三次时，premise 题取的旧值顺序不对。
  
  已修复，并新增"每个（槽位, 问题）唯一"的测试。
- **生成器和 STALE 的 judge 是同一个模型**（gemini-3.1-flash-lite）。LedgerDial 绝大多数题用程序判分，所以影响不大；但今后在 LedgerDial 上评测时，backbone 不能用 Gemini。

## 遗留问题与下一步

- **人工全检**：方案要求 dev 集逐条人工检查。目前只抽查了 7 轮，需要组员完整过一遍 337 轮，并记录一致率。
- **类型分布不均**：third_party 只出现在 4 段、delayed_report 只出现在 6 段（受槽位分配影响）。生成 test 集（60 段）之前，可以给这两类加最低配额。
- **没有 source 题**：XJ10 的"来源匹配率"需要被测系统在回答中给出依据的轮次，这要等评测接口设计好后再加。
- **长度变体**：方案中的 8K/32K/100K 版本（混入 LongMemEval 的干扰会话）还没做。
- **下一步（Step 06）**：写 LedgerDial 的评测器（程序匹配 + premise 题的 LLM judge，计算 CFA、SMR、PRO、FIR 等指标），并在 dev 集上跑 B0–B2 baseline。前提是 OpenCode 的访问恢复，或者换一个 backbone。
- STALE 缺失的那 1 例，也要等 OpenCode 恢复后再补跑。
