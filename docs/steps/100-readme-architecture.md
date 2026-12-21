# Step 100：用一张架构图串起记忆写入与查询

- 日期：2026-12-21
- 对应计划：PROJECT_PROPOSAL.md §4、§6.4，系统架构与实验可复现性

## 目标

让读者沿同一个例子看清候选如何写进历史，模型在什么条件下复核，以及查询现职时答案来自哪一轮。

## 做了什么

在 [README](../../README.md#系统架构) 的研究结果下方插入一张架构图。[横版](../report/readme/architecture.svg) 以双时态账本连接写入和读取，[窄屏版](../report/readme/architecture-mobile.svg) 在视口宽度不超过 600 px 时按纵向排列。两个 SVG 都含标题和文字描述，使用内置样式，无外部依赖。

依据 [记忆接口](../../stateledger/memory.py) 和 [版本规则](../../stateledger/ledger.py) 区分模型和规则的职责。图中实线展示直接写入，橙色虚线展示按需复核，绿色箭头表示从账本读取版本。图下注明回忆年份的日期估算方式。

## 流程

从第 94 步归档提取复验对话，核对两张图的记录，重放第 18 轮后的现职查询。以下命令在仓库根目录运行。

```bash
python3.11 -S - <<'PY'
from pathlib import Path
import xml.etree.ElementTree as ET
from stateledger.ledgerdial.explorer import load_trace

rows = load_trace(Path("docs/report/evidence/primary-trace.jsonl.xz"))
d = next(row for row in rows if row["id"] == "replication-01")
turn = d["steps"][18]
assert turn["candidates"][0]["utterance_type"] == "historical"
assert turn["reviews"] == []
for name in ("architecture.svg", "architecture-mobile.svg"):
    root = ET.parse(Path("docs/report/readme") / name).getroot()
    assert root.get("role") == "img"
    ids = {e.get("id") for e in root.iter() if e.get("id")}
    assert set(root.get("aria-labelledby").split()) <= ids
    labels = " ".join(t.text for t in root.iterfind(".//{*}text"))
    for r in d["records"]["job.employer"]:
        status = {"active": "当前", "superseded": "历史"}[r["status"]]
        for token in (r["value"], status, r["valid_from"], r["recorded_date"], f'T{r["source_turn"]}'):
            assert token in labels, (name, token)
    print(name, "OK")
PY
python3.11 -S -m scripts.replay_trace --probe replication-01-p9 --through 18
python3.11 -S -m scripts.build_readme_figures --check
.venv/bin/python -m pytest -q
```

用 Pandoc 的 GFM 解析器将 README 转为 HTML，在本地 Chrome 预览。分别用 320、390、734 和 928 px 视口检查图片选择、链接路径、表格和展开后的页面宽度。复查时可在浏览器开发者工具中查看第一张 `picture img` 的 `currentSrc`，并比较页面的 `scrollWidth` 和视口宽度。

## 结果

- 第 18 轮的候选类型为 `historical`，复核列表为空。Lumen Analytics 记为历史，获知日期为 2026-04-11。查询返回 Cedar & Pine Studio，证据来自第 12 轮。
- 两版 SVG 中的值、状态、有效起点、获知日期和来源轮次均与归档相符。四种宽度下均选中预期图片，页面无横向溢出。本地截图保存在 `results/readme-preview/`。
- 既有四张定量结果图通过一致性检查，205 项测试通过。未新增模型调用或实验结果。

## 踩坑记录

横版初稿的复核模块编号与出口箭头上的文字过近。缩窄复核框并调整连线后，标签与箭头分开。图中第 18 轮的回忆只有年份，故用星号标明估算的有效起点。

## 遗留问题与下一步

本次检查使用本地渲染。后续如更换示例，需同时核对横版和窄屏版的记录及复核路径。
