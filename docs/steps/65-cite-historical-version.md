# Step 65：让历史证据指向实际使用的事实版本

- 日期：2026-12-19
- 对应计划：PROJECT_PROPOSAL.md §4.4–4.5、§6.3，来源准确性

## 目标

同一取值在不同时间出现时，返回与问题对应的生效区间和来源轮次。检查此修复对所有已有问答的影响。

## 做了什么

- `stateledger/ledger.py` 先按日期或替换顺序选择记录，再从同一记录取得回答值和引用，保持公开接口不变。
- `tests/test_history.py` 增加先离开又搬回原城，以及事后提及更早同名住址两种回归。检查半开区间、日期越界和返回对象独立性。
- `scripts/replay_trace.py` 在每轮验证来源与取值一致，不能引用未来轮次，按日查询时所引区间必须覆盖目标日。

## 流程

先在修改前执行新增用例，两项都暴露了错误。用隔离副本比较修复前后的证据包，写入 `results/final_analysis/citation_diff.json`。修复后在原始运行目录以下列方式反向复核。开发集、A、R、固定前文的分支及改写题均纳入，按需策略检查每一轮的所有问题，其余结构化方法检查整段结束后各题。改写题使用复验的账本。

```bash
mkdir -p results/report-build
git show 1c4bd7b:stateledger/ledger.py > results/report-build/ledger-before.py
python3.11 -S - <<'PY'
import json, importlib.util, hashlib
from pathlib import Path
from stateledger.ledger import FactLedger
from stateledger.history import records_at
file=Path("results/report-build/ledger-before.py")
spec=importlib.util.spec_from_file_location("candidate",file)
module=importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)
def compare(d, rows, m):
 total, changed, common=0,[],hashlib.sha256()
 for dlg in d:
  states=rows[dlg['id']]['records']
  old,new=FactLedger(),module.FactLedger()
  for t in (list(range(len(dlg['turns']))) if m=='stateledger' else [len(dlg['turns'])-1]):
   recs=records_at(states,t) if m=='stateledger' else states
   for ledger in [old,new]: ledger.records={f'user|{k}':vs for k,vs in recs.items()}
   for p in dlg['probes']:
    a,b=[json.dumps(ledger.read_evidence(p['question']),ensure_ascii=False).encode() for ledger in (old,new)]
    if a!=b: changed.append((p['id'],t))
    else: common.update(a+b'\n')
    total+=1
 return {'packets':total,'different':len(changed),'examples':changed[:5],'shared_sha256':common.hexdigest()}
report={}
for s in ('dev','test','replication','contrast','wording'):
 run=Path('results/ledgerdial_'+s)
 data=(Path('data/ledgerdial') if s in ('dev','test','replication') else run)/(s+'.jsonl')
 if s=='wording': run=Path('results/ledgerdial_replication')
 if not data.exists(): continue
 d=list(map(json.loads,data.read_text().splitlines()))
 for m in ('stateledger','stateledger_always','stateledger_never','llm_free','ablation_no_det'):
  path=run/f'traces_{m}.jsonl'
  if not path.exists() or s=='wording' and m!='stateledger':continue
  rows={x['dialogue']:x for x in map(json.loads,path.read_text().splitlines())}
  r=compare(d,rows,m)
  report[s+'/'+m]=r
  print(s,m,r['packets'],r['different'],r['examples'])
print(sum(r['packets'] for r in report.values()), sum(r['different'] for r in report.values()))
assert report == json.loads(Path('results/final_analysis/citation_diff.json').read_text())

PY
.venv/bin/python -m pytest -q
.venv/bin/python scripts/verify_memory.py
python3.11 -S -m scripts.replay_trace
```

本机报告目录尚在汇总时，最后一条命令用 `--evidence results/report-build/trial-evidence` 指向按第 52 步方法导出的主实验计数。

## 结果

19 个集合与存储方法组合中共 62,240 次完整证据包比较，差异为 0。主实验的 27,844 个按轮读取及 14,139 条模型回答全部重放一致。两个新增用例及另外两项历史回归均通过。工作目录中含在编的报告工具，共 148 项测试通过。

## 踩坑记录

原实现先算出地点名称，再从最新一条同名记录取出处。用户回到原城市时，早年的值可能配上今天的证据。仅检查回答对错无法发现这一问题。

## 遗留问题与下一步

没有改变主实验分数、输入与判决。此修复解决的是同名引用，无法判断模糊原文的确切生效日。
