# Step 59：逐题核对受控续写与改写实验的原始输出

- 日期：2026-12-19
- 对应计划：PROJECT_PROPOSAL.md §6.4–6.6，可复现性

## 目标

让持有原始运行的读者可从补充统计表逐题回到对话、问题、模型回答和自动判决，识别分组错误或同总分下的题号错位。

## 做了什么

- `scripts/verify_report.py` 按唯一题号关联回答与判决，核对方法、归属、参考答案、旧值、干扰值、布尔标签与计分。续写另核查末轮类型和配对关系。改写另核查原始问法下三组方法的判决。
- `scripts/export_evidence.py` 导出补充统计表时先核对逐题来源，输出源文件 SHA-256。`--check-runs` 模式对源文件和派生行均核验。无原始结果时仍可用轻量证据重算。
- 单元测试注入内容篡改、标签错误、重复编号、错配对话、错配结局以及“现在”和“曾经”颠倒等情形。

## 流程

在两项补充试验结束前先以 R 的九种方法实测不同顺序下的关联。执行 `.venv/bin/python -m pytest -q` 及以下命令。

```bash
python3.11 -S - <<'PY'
import json
from pathlib import Path
from scripts.verify_report import check_predictions
r=Path("results/ledgerdial_replication")
defs=[json.loads(l) for l in Path('data/ledgerdial/replication.jsonl').read_text().splitlines()]
q={p['id']:(d,p) for d in defs for p in d['probes']}
for m in json.loads((r/'config.json').read_text())['methods']:
 rows=[]
 for l in (r/f'judged_{m}.jsonl').read_text().splitlines():
  o=json.loads(l)
  rows.append(dict(group=o['dialogue'],probe=o['probe'],stale=int(bool(o['stale'])),type=o['type'],score=int(o['correct']),score_smr=int(o['used_stale'])))
 check_predictions(r,m, list(reversed(rows)), q, 'score')
 print(m,len(rows),sum(i['score'] for i in rows))
PY
```

## 结果

`results/ledgerdial_replication/{answers,judged}_*.jsonl` 中 9 × 784 条记录均可核对。依次得到 Never 703、Selective 705、Always 705、Rewrite 536、B3 521、RAG 600、摘要 410、窗口 323、全文 608。两份主评测清单各 40 个源文件指纹通过。共 131 项本地测试通过。

## 踩坑记录

改写试验中改写前后的问题共用编号，需要按方法和运行目录分别定位，不能把两次判决合并去重。这里把已知标签倒序用作关联自检，没有重新运行模型或判分。

## 遗留问题与下一步

续写和改写判分结束后，在实际证据上执行两条核对路径。文件指纹能检出内容改变，但不能证明参考答案或自动判分本身无误。
