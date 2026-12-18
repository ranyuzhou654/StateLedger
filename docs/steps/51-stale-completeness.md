# Step 51：外部评测只接纳三维判决完整的样例

- 日期：2026-12-19
- 对应计划：PROJECT_PROPOSAL.md §5.2、§6.4–6.5，STALE 同条件复验与历史核对

## 目标

防止外部判分请求限流、字段缺失或中途退出影响成绩。当请求失败时仅重试未完成样例，确保与已有预测逐项对应。

## 做了什么

- 保留外部评测程序与评分提示。修改 `scripts/judge_stale.py` 的调用和检查逻辑。一次将至多十个样例交给官方程序，每个样例仍由一次官方请求判断完整三个维度。核对编号、缺失值和布尔类型。保留语义上的全错，拒绝带服务错误的记录。
- 按样例保存已完成判决。恢复时同时核对预测输入、生成模型、方法、评分模型、原始数据、官方评测程序和提示文件。重新计算耗时不影响复用。若仍有失败，不写入包含这些失败的分数。
- `scripts/analyze_transfer.py` 复算每种方法的六项汇总并与原摘要核对。新运行增加答案与最终判决的字节哈希。历史运行没有这一字段，仍按原始记录检查。
- 测试覆盖错误回传、遗漏、重复编号、续跑顺序、评分提示和答案变化。

## 流程

```bash
.venv/bin/python external/STALE/STALE/Evaluation/full_eval_performance.py --help
.venv/bin/python -m pytest -q
.venv/bin/python scripts/analyze_transfer.py stale_historical
.venv/bin/python - <<'PY'
import hashlib, json
from pathlib import Path
from scripts import judge_stale as j
out = {}
for name in ('stale50_full_context', 'stale50_cupmem'):
    rows = json.loads((Path('results')/name/'judge_details.json').read_text())
    assert all(j.valid_result(row) for row in rows)
    out[name] = dict(records=len(rows), dimensions=3*len(rows))
for path in (j.OFFICIAL, j.OFFICIAL.with_name('judge_prompts.py'), j.stale.RAW_PATH):
    out[path.name] = hashlib.sha256(path.read_bytes()).hexdigest()
Path('results/final_analysis/stale_protocol.json').write_text(json.dumps(out, indent=2)+'\n')
PY
```

新预测依照 Step 29 生成后，在项目根目录用相同 `--run` 命令启动或恢复。评分程序与数据路径必须与记录一致。

## 结果

113 项测试通过。官方命令行入口可加载。见 `results/final_analysis/stale_protocol.json`。历史两组各有 50、49 个有效三维判决，交集仍是 49 个样例，`results/final_analysis/stale_historical.json` 中此前的六格统计均通过检查。未产生新模型分数。

## 踩坑记录

官方程序将判分 API 异常记入元数据，同时返回三个假值。直接对布尔值归总会误把未评样例当作答错。外层程序现在先核对元数据，保留有效的已完成结果。

## 遗留问题与下一步

对四种方法分别执行外部对照，确认所有编号、判决与哈希后计算同一批 50 个样例的差值。历史实验的模型和上下文裁剪不同，继续单列。
