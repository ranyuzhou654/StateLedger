# Step 21：检验模板以外的问法，冻结一个补充路由对照

- 日期：2026-12-18
- 对应计划：PROJECT_PROPOSAL.md §4.5、§6.4，读取器与表述变化

## 目标

区分用户陈述风格变化和提问方式变化。LedgerDial 改变了用户陈述，问题仍来自固定模板。单独考察属性、意图和日期是否能被正确识别。

## 做了什么

- 对 22 个问句模板各生成 4 种表述。生成器只收到序号和问题，未看到路由器、参考答案、模型输出或对话。保留全部原始生成结果，含 4 个与原文相同的输出。核对模板 ID、重复和占位符。日期统一使用 2026 年 3 月 12 日，前提值取属性词表首项。
- 在冻结路由器之外增加纯检索诊断。用 BGE-M3 与原始 22 个模板进行最近邻匹配，模板使用不同日期和不同前提值，输入不含变体。再依据观察到的错误增加组合规则，优先保留显式日期与其他非默认意图，仅补全缺失属性，或在属性一致时替换默认的当前意图。不得凭空构造日期。
- 组合规则已看过本批问题的结果。提交后再按同一提示、温度 0.85 另抽一批，单列剔除一切已出现原文后的结果。只评价路由，未评估前提值抽取、回答生成或最终正确率。

## 流程

```bash
.venv/bin/python scripts/check_query_templates.py --generate
.venv/bin/python scripts/check_query_templates.py
HF_HUB_OFFLINE=1 .venv/bin/python scripts/check_query_templates.py --nearest
.venv/bin/python -m pytest -q tests
```

生成步骤只在文件不存在时运行。复现时直接读取 `data/ledgerdial/query_variants.json`，跳过生成。第一批生成由 gemini-3.1-flash-lite 完成，温度 0。首次计算向量时为避免与主实验争用 GPU，通过 llm 本地模型缓存预载 CPU 版 AutoTokenizer / AutoModel，线程数 2，随后使用同一缓存重跑。原始问句、参数和 token 见 `results/final_analysis/query_generation.json`。

## 结果

见 `results/final_analysis/{routing,routing_nearest}.json`。冻结规则命中 22/22 个原问法，与原文不同的 84 个问法命中 69 个。全部 88 项里规则与最近邻各命中 73 项，错误类型却很不同。对含过时前提的请求分别命中 2/12 和 12/12，对指定日期的问题分别命中 11/12 和 2/12。组合规则在本批为 88/88，这只是设计集结果。49 项测试通过。

## 踩坑记录

只换句式就可能让含过时前提的请求被当成查询当前状态。部分变体也改变了语义的明确程度，例如将居住城市写成所在地点。保留这些变体并将结果限定为小规模诊断。模拟替换 MPS 可用性函数会影响 Transformers 的导入，故改为先载入 CPU 模型。

## 遗留问题与下一步

对补充路由再抽样。全部方法只覆盖同一 22 种问意，不能代表开放域意图识别。实验不替换主方法。
