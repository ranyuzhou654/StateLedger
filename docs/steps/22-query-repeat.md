# Step 22：在第二批问法上复验补充路由

- 日期：2026-12-18
- 对应计划：PROJECT_PROPOSAL.md §4.5、§6.4，查询解析的敏感性分析

## 目标

在组合规则确定后再生成一次问法，单独报告此前没有出现过的文本。避免将调整规则时看到的 88 个问法当作验证材料。

## 做了什么

读取 Step 21 提交 `94aa24e` 中的代码，将相同提示交给同一生成模型，温度改为 0.85。生成内容保存在 [query_variants_repeat.json](../../data/ledgerdial/query_variants_repeat.json)。新测试独立检查原问法与首批变体的去重范围。

## 流程

```bash
.venv/bin/python scripts/check_query_templates.py --generate --repeat
.venv/bin/python scripts/check_query_templates.py --repeat
HF_HUB_OFFLINE=1 .venv/bin/python scripts/check_query_templates.py --nearest --repeat
.venv/bin/python -m pytest -q tests
```

已有原始数据时省略首行。向量初始化沿用 Step 21 的 CPU 设置。生成参数保存在 `results/final_analysis/query_generation_repeat.json`。对照 `results/final_analysis/routing_repeat.json` 和 `results/final_analysis/routing_nearest_repeat.json` 中的 `groups.new_wording` 及 `combined.groups.new_wording`。

## 结果

第二批共 88 个不同字符串，75 个此前没有出现，覆盖 22 类原模板。联合判定要求属性、意图和日期均正确。

| 诊断 | 全部 88 | 此前未出现的 75 |
|---|---:|---:|
| 原 M3 规则 | 66 | 55 |
| 最近邻模板 | 75 | 63 |
| 规则优先、检索补缺 | 86 | 73 |

两个组合错误分别来自 “old commute” 和 “old hobby”，都把过去值当成当前值。50 项测试通过。

## 踩坑记录

同一模型即使用较高温度仍会重复 13 个问法。部分提问省略了对具体宠物或过敏原的追问，故只比较属性、意图和日期。组合规则在前提题上不一定能提取到完整的旧值。

## 遗留问题与下一步

未使用组合结果改写主实验。该对照使用了已知的意图字典，每类模板又有多种相关改写，不能按 75 个独立对话估计最终问答收益。开放属性测试另行进行。
