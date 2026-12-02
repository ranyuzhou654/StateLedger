# Step 10：消除测试风格与事实结局的绑定

- 日期：2026-12-02
- 对应计划：第 6 周独立 test 的数据设计

## 目标

保证同一种表达风格既能出现真实变化，也能出现纠错、证据撤回，以便将来独立分析两种因素。

## 做了什么

三风格生成时，原实现用 seed 对 3 的余数同时选择结局和风格，九个交叉格中只能填到三个。现在每个风格块结束后轮换对应关系。开发集的两风格设计和已存数据保持可重现。新增回归测试根据实际生成的事件核对分布。

## 流程

在仓库根目录运行：

```bash
.venv/bin/python -m pytest -q tests/test_ledgerdial.py::test_test_styles_cross_all_three_existence_endings
.venv/bin/python -m pytest -q tests
```

测试固定 seed 3000–3059，依次使用 direct、conversational、indirect。按每段实际生成的宠物或过敏事件的结局计数。另以 dev 文件中原 ID、seed 和两种原风格重建，对 20 段的 spec 全部字段逐项核对通过。

## 结果

本地配置和计数在 `results/ledgerdial_test_design/summary.json`。这是渲染前的分配核查，未产生独立测试成绩。

| 风格 | 纠错 | 变为否定 | 撤回证据 |
|---|---:|---:|---:|
| direct | 6 | 7 | 7 |
| conversational | 7 | 6 | 7 |
| indirect | 7 | 7 | 6 |

项目 tests 目录 22 项通过。dev 20 段的生成规格与仓库现有数据一致。

## 踩坑记录

只检查各维度的总数无法发现这种完全混杂。回归测试同时检查 9 个格子、每格 6–7 段以及每种风格共 20 段。

## 遗留问题与下一步

三风格分配已通过；实际文本渲染、风格核验、独立 QA 和 test 评测仍待进行。有效时间推断、真实生成式对照与开放问答仍按[项目总览](../PROJECT_STATUS.md)推进。
