# Step 97：打包展示材料、复现记录与独立复核表

- 日期：2026-12-19
- 对应计划：PROJECT_PROPOSAL.md §6.4–7，证据交付和现场答辩

## 目标

读者解压后能在本地查看论文、海报和逐题依据。研究者能从同一版源代码与运行记录核对数字。独立复核者单独接收不含已知判决的表单。

## 做了什么

更新仓库首页、[项目总览](../PROJECT_STATUS.md)与[复现指南](../report/README.md)。把早期选题故事与当前结果分开。准备[双语答辩提纲](../report/DEFENSE.md)、十二个本地链接的展示入口以及发布脚本。发布只读取明确指定的 Git 路径、实验文件和经过核对的安装包。在临时目录中重建查看器和三份空白复核表。每个压缩包都有内部校验清单。

## 流程

先在与提交文件相同的待发布内容上试打包，解压后检查三个包。正式运行以本步提交为源。以下从项目根目录执行，wheel 是在本机匹配该源码的可选构建。重新打包会替换同名的发布文件，不会从复核表中取用任何已填写进度。

```bash
make -C docs/report verify-runs
python3.11 -S scripts/package_release.py --wheel "$(cat results/report-build/release-wheel-path)"/artifact/*.whl
(cd results/delivery && shasum -a 256 -c SHA256SUMS)
python3.11 scripts/check_print.py --delivery results/delivery
target=$(mktemp -d)
for pack in results/delivery/*.zip; do unzip -q "$pack" -d "$target"; done
for folder in "$target"/*; do (cd "$folder" && shasum -a 256 -c SHA256SUMS); done
node scripts/check_delivery.cjs "$target/StateLedger-Team56"
node scripts/check_trace.cjs "$target/StateLedger-Team56/StateLedger-Trace.html"
node scripts/check_review.cjs "$target/StateLedger-Review"
cd "$target/StateLedger-Reproduction"
make -C docs/report verify-runs
make -C docs/report trace
cmp results/delivery/StateLedger-Trace.html ../StateLedger-Team56/StateLedger-Trace.html
make -B -C docs/report
make -C docs/report preflight
```

## 结果

在 `results/delivery/` 发布如下材料。三个归档的内部清单可分别核对。外层 `SHA256SUMS` 记录各个发布文件的实际字节。

| 文件 | 用途 |
|---|---|
| `StateLedger-Team56.zip` | 解压后开 `index.html`，含 8 份 PDF 和双语查看器 |
| `StateLedger-Reproduction.zip` | 源码、模型提示、合成数据、逐题回答和判决、统计证据、复现实验步骤、可选 wheel 与版本号 |
| `StateLedger-Review.zip` | 原评测、复验和对话标注的空白复核表，可导出和载入本地进度 |

试包在独立目录通过 13 项复算，重建的查看器与发布内容逐字节一致。解压后的测试套件在禁止网络连接的条件下通过 204 项。重新编译报告和摘要后，8 份 PDF 通过印前检查。展示入口中英文各检查 6 种宽度、3 个直达案例。三份表单完成本地填写、保存、恢复和错误导入检查。交付文档的本地链接已核查。

## 踩坑记录

仅复制原工作目录的查看器或表单容易带入旧结果。发布时改用待分发的源码与归档证据重新生成。排除密钥、个人提案、下载语料、模型权重、运行缓存和本地绝对路径。旧环境下的实验可以复算，重新调用模型仍可能得到不同结果。

## 遗留问题与下一步

自动判决仍需独立人员复核。给评审者只分发空白表单，收齐判断前分开保管答案。未发送到外部或推送仓库。
