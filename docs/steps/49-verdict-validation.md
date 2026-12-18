# Step 49：校验判分字段与旧缓存归属

- 日期：2026-12-19
- 对应计划：PROJECT_PROPOSAL.md §6.4–6.5，对照方法的统一评分

## 目标

在补充实验评分前封住无效返回值被计分的可能性。缺少判决时避免将服务故障记为方法错误。保持既有判分文本、模型、温度、样本和正式判决不变。

## 做了什么

- `scripts/eval_ledgerdial.py` 对正确、过期误用、干扰误用三个字段要求布尔值。`scripts/run_longmemeval_ku.py` 要求正确性为布尔值。拒绝重复编号、缺失判决、类型错误和旧版缺失占位符。
- 批次中有异常时，仅对异常项发起一次独立重试。重试用单独编号以避免重新命中同一个无效返回。继续异常就报错。缓存只接收合法字段。
- 单题判决缓存兼容此次冻结的两份评分提示。若修改评分提示，将新提示的哈希加入缓存键。底层请求继续按实际提示、温度、参数和模型缓存。
- 增加模拟错误返回与提示变更测试，确认缺失不会入账，严格离线重放不会触发模型调用。

## 流程

```bash
.venv/bin/python -m pytest -q
set -e
HF_HUB_OFFLINE=1 .venv/bin/python scripts/run_longmemeval_ku.py --replay --out results/report-build/lme-check > results/report-build/lmecheck.log 2>&1 || { tail -6 results/report-build/lmecheck.log; exit 1; }
for file in results/longmemeval_ku/judged_*.jsonl; do
cmp "$file" "results/report-build/lme-check/${file##*/}" || exit 1
done
wc -l results/report-build/lme-check/judged_*.jsonl
.venv/bin/python - <<'PY'
from scripts import eval_ledgerdial as e
from pathlib import Path
import json
counts={}
for split in ("test", "replication"):
    dataset = Path("data/ledgerdial") / (split + ".jsonl")
    probes = {p["id"]: p for d in map(json.loads, dataset.read_text().splitlines()) for p in d["probes"]}
    for suffix in ("", "_cross"):
        folder = Path("results/ledgerdial_" + split + suffix)
        total = 0
        for path in folder.glob("judged_*.jsonl"):
            for row in map(json.loads, path.read_text().splitlines()):
                key = e.item_cache_key("gemini-3.1-flash-lite", probes[row["probe"]], row["answer"])
                cached = json.loads((Path(".cache/judge") / (key + ".json")).read_text())
                assert e.valid_grade(row) and e.valid_grade(cached)
                total += 1
        counts[folder.name] = total
print(counts)
Path("results/final_analysis/judge_schema.json").write_text(json.dumps(counts,indent=2) + "\n")
PY
```

## 结果

- 新增 7 个测试用例，全套 109 项通过。LongMemEval 三种原方法的 234 条判决文件逐字节相同。
- `results/final_analysis/judge_schema.json` 记录核查范围。两组九方法各 7,083 和 7,056 条，三项交叉对照各 2,361 和 2,352 条，共 18,852 条持久化回答与对应单题缓存均包含合法布尔判决。该核查只确认结构及旧键可用，同一输入在不同批次中的内容差异仍按 Step 32 处理。未重写主实验结果。

## 踩坑记录

Python 对非空字符串求布尔值会把字符串 `"false"` 判作真。旧判分器还会把某些格式故障转为全错。测试通过构造异常复现这两类风险。没有据此推断已观测的模型判决出现了这类错误。

## 遗留问题与下一步

结构正确仍可能有语义判错。按计划保留自动判分、额外复核和判分分歧，三者分开报告。
