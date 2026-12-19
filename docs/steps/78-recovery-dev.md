# Step 78：用开发集定位补读误填并固定专名写入限制

- 日期：2026-12-19
- 对应计划：PROJECT_PROPOSAL.md §5.1、§6.6，开发集诊断与补充写入分析

## 目标

检查第 77 步在开发集补出的内容是否值得保存。固定一个只用已有候选、无需再次请求模型的限制条件，保留原始补读系统的全部结果。这是探索性分析。

## 做了什么

`scripts/check_recovery_dev.py` 只读 20 段开发对话与开发集决策。将被接受值与同轮应为用户打开的新版本核对。若没有匹配，按是否闲聊分开。沿用第 37 步的两个专名属性。

## 流程

```bash
HF_HUB_OFFLINE=1 .venv/bin/python -u -m scripts.run_recovery dev
HF_HUB_OFFLINE=1 .venv/bin/python -u -m scripts.run_recovery dev --replay
python3.11 -S -m scripts.check_recovery_dev
.venv/bin/python -m pytest -q tests/test_recovery_dev.py
```

## 结果

`results/ledgerdial_dev_recovery/dev_summary.json` 中 89 轮补读接受 12 条。居住城市两条、雇主三条都与同轮新版本吻合。其余七条均为把闲聊写成爱好。例如 `dev-17` 第 2 轮提问如何解决门的问题，模型把 door 当作爱好。开发集顺序 API 与批量运行、缓存重放一致，核对分类的单元测试通过。

## 踩坑记录

要求取值逐字存在能排除凭空编出的文本，不能证明该词属于用户长期属性。对日常行为而言，即使对象完全正确，也可能把偶然问询误读为稳定爱好。

## 遗留问题与下一步

第 77 步脚本已在运行。此处只检查开发集的补读输出，A、R 和 Phi 的既有主实验结果已知。在读取上述三组补读结果之前，固定以下分析。

- 仍用 Never 的第一次抽取和全部空轮补读。仅对补读返回的居住城市或雇主应用写入，仍须满足第 77 步其余条件。第一遍候选和调用次数保持原样。按同样的对话顺序执行，不查金标作决定。
- 只比较写入。对照 Never、Selective 及未加属性限制的补读，按第 77 步报告 FIR、误填、严格匹配、更新和版本错误。该限制的问答未重新生成，不从其他条件拼接分数或推断正确率。此处的属性选择来自开发集 12 次接受，仅供探索。
