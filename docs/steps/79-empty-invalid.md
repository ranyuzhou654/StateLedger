# Step 79：让补读在抽取格式错误时按原批量口径执行

- 日期：2026-12-19
- 对应计划：PROJECT_PROPOSAL.md §8，保持顺序接口和批量执行一致

## 目标

第 77 步重放 Phi 时，公共接口在第一遍抽取中遇到无法解析的 JSON。保持原判定、提示词和重试次数，验证逐轮运行与补读实验一致。

## 做了什么

允许 `llm.chat_json` 显式选择三次结构化响应均无效时返回空对象和所有用量。仅在补读策略的提取和重读中启用，默认仍按原约定抛出错误。服务连接失败照常抛出。单元测试逐次核对请求内容、默认异常及恢复后的累计调用次数。没有修改判分或已缓存输出。

## 流程

```bash
HF_HUB_OFFLINE=1 .venv/bin/python -u -m scripts.run_recovery phi
for sample in dev test replication phi; do
  HF_HUB_OFFLINE=1 .venv/bin/python -m scripts.run_recovery "$sample" --replay
done
HF_HUB_OFFLINE=1 .venv/bin/python scripts/verify_memory.py
.venv/bin/python -m pytest -q tests/test_recovery.py tests/test_memory.py
```

在无密钥的临时源码副本按第 58 步复验 wheel 与可编辑安装。

## 结果

第 71 步 `results/ledgerdial_phi/summary.json` 中第一遍抽取 1,056 条，共 5 次重试，1 条格式仍不合格。原始批量逻辑将该条视为空候选。修复后 `results/ledgerdial_phi_recovery/usage_summary.json` 与 `results/final_analysis/recovery-phi-resume.log` 记录了完整 60 段和纯缓存重放，合计 1,150 次逻辑写入，未生成任何回答。所有原基线和补读缓存重放都通过。两种安装均导入 29 个模块，检查 18 份提示词与 10 项方法选项。

## 踩坑记录

`results/final_analysis/recovery-inference.log` 记录第一次运行中断。未闭合字符串在三次请求后仍未恢复，原来单条客户端与 MLX 批量客户端对这一情况采用了不同约定。现在补读采用已锁定的批量约定，已产生的模型输出直接从缓存读取。

## 遗留问题与下一步

格式失败后重读并不保证能恢复真实事实。下一步从全部保存的决策重建补读账本，分别核验漏记和误填。
