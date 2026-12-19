# Step 76：逐轮保存并恢复双时态账本

- 日期：2026-12-19
- 对应计划：PROJECT_PROPOSAL.md §4.4、§8，账本持久化和可复现性

## 目标

让本地用户能够关闭程序，再从上一轮继续追加事实。验证保存时既不会提前使用未来信息，也不会丢掉已关闭版本、第三方事实、确认记录或审计事件。

## 做了什么

- `stateledger/storage.py` 仅用标准库 SQLite。对话、版本、审计分别落在 `sl_dialogues`、`sl_versions`、`sl_audit`。提交时在单个写事务中比较上次已完成轮次、核对原有前缀、刷新短会话的版本表并追加审计。并发旧写者被拒绝。读取以只读方式打开。
- `stateledger/history.py` 共用截止轮版本投影。`scripts/check_storage.py` 逐轮关闭连接、重开并继续，逐题比对当前和恢复后的读取包、存档里的回答前状态以及全量账本。最后核对主键计数、外键与数据库完整性。
- `tests/test_storage.py` 覆盖补报、不同实体、空值、历史改写、两个并发写者、审计插入失败时的整轮回滚等。`scripts/check_install.py` 在两种安装方式中检查读写。
- 数据库按需创建，默认忽略本地文件。事实、审计和证据片段均为明文。不给数据库写入密钥、用量记录或完整对话日志。实验仍以原始输出和判决为准。

## 流程

从仓库根目录运行。带 `--database` 的第一次命令需要新文件名，重复验证可执行第一行。

```bash
python3.11 -S -m scripts.check_storage
python3.11 -S -m scripts.check_storage --database results/demo/StateLedger.sqlite3 --summary results/final_analysis/storage.json
sqlite3 results/demo/StateLedger.sqlite3 "SELECT status, valid_from, valid_to, recorded_date, value, source_turn FROM sl_versions WHERE dialogue='replication-19' AND slot='job.employer' ORDER BY id;"
.venv/bin/python -m pytest -q tests/test_storage.py tests/test_history.py
.venv/bin/python -m pytest -q
```

另按[第 58 步](58-installable-core.md)的隔离副本流程重建、安装并校验 wheel 和可编辑环境。两个环境均使用 Python 3.11.7。测试时禁用网络连接和 DNS 查询。

## 结果

`results/final_analysis/storage.json` 的数字与临时库重新执行相同。

| 样本 | 对话 | 保存再恢复 | 逐轮读包一致 | 版本含第三方 | 审计事件 |
|---|---:|---:|---:|---:|---:|
| A | 60 | 1,062 | 13,986 / 13,986 | 676 | 771 |
| R | 60 | 1,056 | 13,858 / 13,858 | 663 | 762 |

例如第 14 轮收到换工作补报后，Lumen Analytics 自 2026-02-23 起生效，记录日期为 2026-03-16。Orbital Freight 的截止日也为 2026-02-23。两条版本均保留。打包及可编辑检查均导入 28 个模块，核对 17 份提示词和 9 种方法。完整离线测试 178 项通过。

## 踩坑记录

复现先前状态时，已关闭事实必须恢复当时的状态，并去掉后来才出现的确认。只保存当前值或单独保存用户导出都不足以继续写入。现在还保留空槽位顺序、下一个版本号与全部实体。

## 遗留问题与下一步

这一步验证的是确定性重放的持久化一致性。原推理不依赖 SQLite。对话较短，每次事务会刷新该段的版本表，未评估长周期部署、访问控制或加密存储。
