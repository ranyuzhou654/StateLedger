# Step 03：最小 LLM 客户端 + STALE 评测管线（smoke test）

- 日期：2026-10-18
- 对应计划：PROJECT_PROPOSAL.md 第 1 周（环境与复现）

## 目标

1. 写一个最小的 LLM 客户端：兼容 OpenAI 接口，带磁盘缓存和 token 计数。
2. 在 STALE 上跑通两个 baseline：
   - 裸 backbone，即全上下文（full context）；
   - 官方 CUPMem 实现。

   两者都用 STALE 官方 judge 打分，输出论文格式的 SR/PR/IPA × Type I/II 表格。
3. 先用 `--limit 2` 做 smoke test，估算 50 例全量运行的费用和耗时。

完成标准：两个方法都能端到端跑完 2 例并得到分数，同时拿到可外推的 token 用量和耗时。**本步不跑 50 例全量。**

## 做了什么

**新增代码**

- `stateledger/llm.py`：约 90 行的 OpenAI 兼容客户端。
  - `endpoint(role)` 从 `.env` 读取 `<ROLE>_MODEL / _BASE_URL / _API_KEY / _EXTRA_PARAMS`。
  - `chat()` 对（模型、消息、温度、额外参数）取哈希，缓存到 `.cache/llm/`；温度默认 0。
  - 5xx 和 429 错误会重试；400、401、402 这类客户端错误直接抛出。
  - `sum_usage()` 汇总调用次数、缓存命中数和输入/输出 token。
  - `LLM_EXTRA_HEADERS` 用来给所有请求加自定义 header。
- `stateledger/stale.py`：STALE 数据加载、按类型分层抽样、haystack 格式化、证据保留式截断。
  - haystack 格式化与官方 `run_target_model.py` 逐字节一致。
  - 截断顺序与官方一致：先删开头最多 2 个会话，再删结尾最多 2 个，最后随机删两个证据会话之间的会话。
- `stateledger/full_context.py`：全上下文 baseline。prompt 与官方 target-model 脚本一致，保存在 `prompts/stale_target_*.txt`。
- `stateledger/stale_eval.py`：把官方 judge 的输出转成 6 格准确率表；Overall 取 6 格的平均值，与论文一致。

**新增脚本**

- `scripts/download_stale.py`：下载 STALE 数据（HF `STALEproj/STALE`，306MB）和 CUPMem 需要的 `all-MiniLM-L6-v2`。
- `scripts/make_stale_subset.py`：生成固定子集 `data/stale_subset50_seed0.json`，T1 和 T2 各 25 个，seed=0。
- `scripts/run_stale_full_context.py`：运行全上下文 baseline，输出 `results/<run>/answers.json`（官方 judge 的输入格式）。
- `scripts/run_stale_cupmem.py`：运行官方 CUPMem。
  - 不改它的代码，只通过 `openai_cls` 注入我们的 header 和额外参数。
  - 每个样本单独保存 trace，支持断点续跑。
  - token 按写入侧和读取侧分开统计：CUPMem 给查询阶段的调用打了 `query_label`，有这个标签的算读取，其余算写入。
- `scripts/judge_stale.py`：原样调用官方 `full_eval_performance.py`，然后生成 `summary.json` 和准确率表；judge 出错的样本会单独列出。

**其他文件**

- `tests/test_stale.py`：4 个 pytest 测试，覆盖截断、格式化和准确率表。
- `pyproject.toml`：用于 `pip install -e .`；`requirements.txt` 列出依赖。
- `.env.example`：补充新的配置项。
- `.gitignore`：加入 `external/` 和 `*.egg-info/`。

**新增依赖及原因**

- `openai`、`python-dotenv`：LLM 客户端。
- `tiktoken`：截断时数 token。
- `huggingface_hub`：下载数据和模型。
- `httpx`、`torch`、`transformers`：官方 CUPMem 需要。

## 流程

```bash
# 1. 环境（项目内 venv，避免 anaconda base 里 transformers/huggingface_hub 版本冲突）
uv venv .venv --python 3.11
uv pip install --python .venv/bin/python -r requirements.txt -e .

# 2. 外部代码和数据
git clone --depth 1 https://github.com/icedreamc/STALE external/STALE   # commit ea7d391
.venv/bin/python scripts/download_stale.py
.venv/bin/python scripts/make_stale_subset.py --n 50 --seed 0

# 3. 配置：cp .env.example .env，并填写 key
#    BACKBONE = OpenCode Go 的 deepseek-v4.1-flash，BACKBONE_EXTRA_PARAMS={"reasoning_effort": "none"}
#    JUDGE    = gemini-3.1-flash-lite（与论文的 judge 同款，preview 已转为正式版）
#    LLM_EXTRA_HEADERS 中带 x-opencode-session

# 4. smoke test
.venv/bin/python scripts/run_stale_full_context.py --run smoke_full_context --limit 2 --workers 2
.venv/bin/python scripts/run_stale_cupmem.py      --run smoke_cupmem       --limit 2 --workers 2
.venv/bin/python scripts/judge_stale.py --run smoke_full_context
.venv/bin/python scripts/judge_stale.py --run smoke_cupmem
```

**关键设置**

- **全上下文截断**：history 预算为 125,000 个 o200k token，与 STALE 对 128K 模型的截断规则一致。STALE 的 haystack 每例约 14–16 万 token，所以 50 例全部需要截断，每例保留 38–44 个会话。
- **CUPMem 设置**：`session_mode=full`，逐个处理全部 50 个会话；阈值使用官方默认值。
- **backbone 关闭思考**：`reasoning_effort=none`。理由见踩坑记录。论文使用的 gpt-4o-mini 本身也不是推理模型。

## 结果

只有 2 个样本，而且都是 T1（子集的前两个），**分数没有统计意义**，只用来验证管线是否正常。

| Method | T1 SR | T1 PR | T1 IPA | Overall | n |
|---|---|---|---|---|---|
| full_context (deepseek-v4.1-flash) | 100.0 | 50.0 | 0.0 | 50.0 | 2 |
| CUPMem (deepseek-v4.1-flash) | 100.0 | 100.0 | 100.0 | 100.0 | 2 |

数据来源：`results/smoke_full_context/summary.json`、`results/smoke_cupmem/summary.json`。judge 没有出错。

这个现象与论文的结论一致：裸模型能回答"用户是否还住在 Seattle"（SR），但遇到带旧前提的请求（PR）或隐式任务（IPA）时会沿用旧状态；CUPMem 三个维度都答对了。

**用量与耗时（2 例）**

| | 调用次数（写入 / 读取） | 输入 token（写入 / 读取） | 输出 token | 墙钟时间 | 费用（off-peak 价） |
|---|---|---|---|---|---|
| full_context | 0 / 6 | 0 / 756,616 | 2,039 | 94 s（2 并发） | ≈ $0.11 |
| CUPMem | 1,800 / 31 | 5,708,502 / 279,868 | 286,612 | 65 min（2 并发；单例 55–65 min） | ≈ $1.07 |
| judge（两次运行合计 4 次调用） | — | 5,796 | 707 | 约 5 s / 次 | < $0.01 |

价格按 OpenCode Go 文档中 DeepSeek V4.1 Flash 的 off-peak 价计算：输入 $0.15/M，输出 $0.60/M；peak 时段（UTC 周一到周五 01–04 点、06–10 点）价格翻倍。没有计入 prompt cache 折扣，因为返回的 `cached_tokens` 为 0。Gemini judge 按 $0.25/M 输入、$1.50/M 输出估算。

**50 例全量的外推**

| | 输入 token | 费用（off-peak） | 预计耗时 |
|---|---|---|---|
| full_context | ≈ 1,890 万 | ≈ $3 | 8 并发约 5 分钟 |
| CUPMem | ≈ 1.5 亿 | ≈ $27（peak 约 $54） | 单例约 1 小时；6 并发约 9 小时 |
| judge | ≈ 15 万 | ≈ $0.1 | 1 分钟以内 |

CUPMem 每个样本约 900 次调用、约 300 万 token，**是全上下文的 8 倍**。主要消耗在写入侧：逐会话抽取状态、裁决、传播。这一点可以作为后续对比 StateLedger 写入成本时的参照。

## 踩坑记录

- **anaconda base 环境的依赖冲突**：`transformers` 要求 `huggingface-hub<1.0`，而 base 里装的是 1.0.1，导入就报错。
  - 解决：用 `uv` 建项目内的 `.venv`，所有命令都通过 `.venv/bin/python` 运行。
- **CUPMem 的依赖没写全**：`cup_mem/requirements.txt` 漏了 `httpx`，但 `responses_adapter.py` 会导入它。已加入我们的 `requirements.txt`。
- **transformers 的懒加载不是线程安全的**：两个 worker 同时 `from transformers import AutoModel` 时，其中一个会报 `ImportError: cannot import name 'AutoModel'`。
  - 解决：在 `run_stale_cupmem.py` 顶部、线程池启动之前先导入一次。
- **OpenCode Go 要求请求头里带 `x-opencode-session`**，否则返回 400 `MissingSessionID`。
  - 解决：在 `.env` 里设置 `LLM_EXTRA_HEADERS`。客户端和 CUPMem 的 OpenAI 实例都会带上这个 header。
- **OpenCode Go 的 DeepSeek 模型要求工作区开启 Global 区域**，否则返回 400 "This Go model requires Global regions"。需要账户所有者在网页的 Privacy 设置里切换。
- **Gemini 预付额度用完时返回 402**。
  - 我们的客户端原来会对它重试 3 次，白白浪费时间。现在对 4xx（429 除外）直接报错。
- **judge 型号改名**：论文用的 `gemini-3.1-flash-lite-preview` 已经正式发布为 `gemini-3.1-flash-lite`，现在用后者。
- **deepseek-v4.1-flash 默认会思考，导致 CUPMem 极慢**。第一次 smoke test 中，每次调用平均生成约 3,000 个推理 token，单次 10–100 秒；23 分钟只处理了 9/50 个会话，推算一个样本要将近 2 小时。
  - 测试结果：`reasoning_effort="none"` 和 `extra_body={"thinking": {"type": "disabled"}}` 都能把推理 token 降到 0。
  - 最终两种方法都用 `reasoning_effort=none`。这更接近论文中非推理的 gpt-4o-mini，也保证两种方法的设置相同。
- **CUPMem 的缓存 key 不包含请求参数**，只用了 model 和 messages。开、关思考的结果会互相覆盖。
  - 解决：按配置哈希把 CUPMem 缓存放到不同子目录，例如 `.cache/cupmem/deepseek-v4.1-flash-ff2d4560f673/`。开启思考时留下的 55 条旧缓存移到 `.cache/cupmem/deepseek-v4.1-flash-reasoning-default/`，不再使用。
  - 我们自己的客户端本来就把参数放进缓存 key，所以没有这个问题。
- **关闭思考后，单次调用仍有 2–5 秒延迟**，即使请求只有几个 token。CUPMem 每个会话要依次调用约 12 次，所以单例仍需约 1 小时。全量运行必须靠多并发，并且要注意 OpenCode Go 的 5 小时窗口限额（月限额 $80 的 20%，即 $16）。
- **官方 judge 绕过了我们的客户端**，没有缓存，也不带自定义 header。为了与论文结果可比，故意不改官方脚本；judge 调用很少，影响可以忽略。

## 遗留问题与下一步

- **还没跑 50 例全量**。
  - 全上下文约 $3、几分钟，可以直接跑。
  - CUPMem 约 $27、9 小时左右，会占用 OpenCode Go 月额度的约 1/3，而且可能触发 5 小时窗口限额。建议在 off-peak 时段运行，用 4–6 个 worker；断了可以续跑。
- smoke 的 2 例都是 T1，T2 的路径（传播冲突）还没实际验证过。全量跑之前，可以先单独跑 1 个 T2 样本。
- judge 与人工判断的一致率还没有核对。全量跑完后，抽 10 例共 30 个判决做人工标注。
- 我们的数字（DeepSeek backbone）不能和论文表格（gpt-4o-mini）直接比较，只用于内部的方法对比。
