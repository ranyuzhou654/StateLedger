# Step 67：让会话裁剪的单元测试摆脱联网依赖

- 日期：2026-12-19
- 对应计划：PROJECT_PROPOSAL.md §6.4，可复现性与 STALE 评测

## 目标

保证依赖齐备后，核查单元测试不必先下载 o200k_base 的分词文件。明确噪声会话的删除次序与不可再裁剪的边界。

## 做了什么

在 `tests/test_stale.py` 的三个裁剪测试中用按空白切分的计数器代替词表，检查仍然请求 o200k_base。逐档缩短预算，验证先去头两段、再去尾两段、随后只对两处证据之间的噪声按种子抽样。补测预算为零时仍需保留证据的行为。正式切词、运行配置、预测与评分均保持原样。

## 流程

在 99184ad 的干净归档中仅替换本次测试文件。用已安装依赖的 Python 3.11 执行以下命令，阻止 Python 套接字建立网络连接。

```bash
TIKTOKEN_CACHE_DIR="" HF_HUB_OFFLINE=1 python - <<'PY'
import socket, pytest
def deny(*args, **kwargs):
    raise AssertionError("Network unavailable in offline unit tests")
socket.socket.connect = socket.socket.connect_ex = socket.getaddrinfo = deny
raise SystemExit(pytest.main(["-q"]))
PY
```

## 结果

归档中全部 145 项测试通过。单独运行 `.venv/bin/python -m pytest -q tests/test_stale.py` 得 10 项通过。

## 踩坑记录

本机已缓存分词表，容易忽略空环境的首次联网。只在需要检查裁剪顺序的测试使用固定计数器。

## 遗留问题与下一步

实际重跑历史全文裁剪仍须真实的分词表。新一轮 STALE 只读取用户发言，不依赖旧裁剪器。
