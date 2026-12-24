# 步骤记录索引

每一步的详细记录，格式见 [AGENTS.md](../../AGENTS.md)。

| 编号 | 标题 | 日期 |
|---|---|---|
| 00 | [选题、调研与仓库初始化](00-topic-research-and-repo-setup.md) | 2026-10-18 |
| 01 | [英文一页正式 Proposal（LaTeX）](01-latex-one-page-proposal.md) | 2026-10-18 |
| 02 | [严格一页版 Proposal](02-strict-one-page-proposal.md) | 2026-10-18 |
| 03 | [最小 LLM 客户端 + STALE 评测管线（smoke test）](03-llm-client-and-stale-eval.md) | 2026-10-18 |
| 04 | [STALE 50 例 baseline：全上下文 vs CUPMem](04-stale50-baselines.md) | 2026-10-19 |
| 05 | [LedgerDial 数据生成器 + dev 集（20 段）](05-ledgerdial-generator.md) | 2026-10-19 |
| 06 | [按外部评审修订方案](06-proposal-revision.md) | 2026-10-20 |
| 07 | [LedgerDial v2：生命周期语义、逐轮迁移金标、表述风格](07-ledgerdial-v2.md) | 2026-10-20 |
| 08 | [从对话原文检验写入策略](08-ledgerdial-rule-diagnostic.md) | 2026-12-02 |
| 09 | [核对项目证据并制作学术海报](09-academic-poster.md) | 2026-12-02 |
| 10 | [消除测试风格与事实结局的绑定](10-cross-test-design.md) | 2026-12-02 |
| 11 | [实现完整 StateLedger 系统（M1/M3/M4）与 9 方法受控开发集实验](11-stateledger-system-and-dev-benchmark.md) | 2026-12-02 |
| 12 | [生成 60 段独立测试集、抽样泛化验证与高审美 A1 学术海报](12-test-split-and-poster-v2.md) | 2026-12-02 |
| 13 | [拆分并交付 4 页 A4 竖版学术海报](13-multipage-a4-poster.md) | 2026-12-02 |
| 14 | [基于 MemTrapBench 原则修复 M3 读取器证据裁剪并冻结开发集](14-m3-minimal-evidence-and-freeze.md) | 2026-12-02 |
| 15 | [60 段冻结独立测试集全 9 方法评测、LongMemEval 迁移检查与终版海报刷新](15-frozen-test60-longmemeval-and-final-posters.md) | 2026-12-02 |
| 16 | [核对冻结历史并预先锁定复验方案](16-replication-protocol.md) | 2026-12-18 |
| 17 | [生成并审计第二批 60 段对话](17-replication-data.md) | 2026-12-18 |
| 18 | [重放账本，分开检查事实丢失、来源与裁决收益](18-trace-audit.md) | 2026-12-18 |
| 19 | [为从未写入的属性增加有条件的原文回读](19-guarded-reading.md) | 2026-12-18 |
| 20 | [在隐藏方法与原判决后复核自动评分](20-judge-audit.md) | 2026-12-18 |
| 21 | [检验模板以外的问法，冻结一个补充路由对照](21-query-robustness.md) | 2026-12-18 |
| 22 | [在第二批问法上复验补充路由](22-query-repeat.md) | 2026-12-18 |
| 23 | [复核外部数据、补齐成本并统一迁移对照](23-transfer-audit.md) | 2026-12-18 |
| 24 | [固定同抽取器下的话语类别控制实验](24-operator-control.md) | 2026-12-18 |
| 25 | [追查开放账本错题的证据位置](25-version-evidence.md) | 2026-12-18 |
| 26 | [固定成对续写与三种存在结局的对照](26-paired-continuations.md) | 2026-12-18 |
| 27 | [复核生成文本、角色归属与逐轮操作](27-text-and-operation-audit.md) | 2026-12-18 |
| 28 | [从问题回溯原话、候选、版本和回答](28-trace-explorer.md) | 2026-12-18 |
| 29 | [为 STALE 增加同模型的完整用户历史对照](29-stale-control.md) | 2026-12-18 |
| 30 | [在空项目副本中验证安装、测试与数据复算](30-clean-install.md) | 2026-12-18 |
| 31 | [按写入时间还原账本并逐前缀核对](31-recording-time.md) | 2026-12-18 |
| 32 | [诊断相同文本的判分差异](32-consistency.md) | 2026-12-18 |
| 33 | [让读者仅用 Python 标准库复算配对结果](33-offline-reproduction.md) | 2026-12-18 |
| 34 | [定位干扰前后的反转并核查问题对应的来源轮次](34-retention.md) | 2026-12-18 |
| 35 | [固定问法变化与真假前提的补充实验](35-wording-protocol.md) | 2026-12-18 |
| 36 | [生成并复核第三批问法](36-wording-materials.md) | 2026-12-18 |
| 37 | [核查城市与雇主回答的判分偏差](37-named-answers.md) | 2026-12-18 |
| 38 | [复核原评测全部专名回答并在查看器展示分歧](38-named-review.md) | 2026-12-18 |
| 39 | [固定真实历史，逐轮枚举同预算的裁决选择](39-gate-trial.md) | 2026-12-18 |
| 40 | [从离线查看器逐轮重建账本和主要成绩](40-trace-replay.md) | 2026-12-18 |
| 41 | [复验九种方法并交叉核对自动评分](41-replication-results.md) | 2026-12-18 |
| 42 | [完成复验专名复核并逐题重放两组问答](42-replication-names.md) | 2026-12-18 |
| 43 | [用四组交叉对照估计写入、读取和交互差异](43-crossed-readers.md) | 2026-12-18 |
| 44 | [固定两组主比较全部旧值风险题的复核标准](44-misuse-protocol.md) | 2026-12-18 |
| 45 | [复核 1,586 条有旧值风险的回答并区分弃答](45-misuse-review.md) | 2026-12-18 |
| 46 | [把交叉统计和两类复核接入离线证据核验](46-evidence-checks.md) | 2026-12-19 |
| 47 | [量化重复查询何时抵消写入 token](47-query-costs.md) | 2026-12-19 |
| 48 | [把主评测逐题证据做成可独立重放的附件](48-portable-primary.md) | 2026-12-19 |
| 49 | [校验判分字段与旧缓存归属](49-verdict-validation.md) | 2026-12-19 |
| 50 | [检验读取结果对问题模板和对应账本的依赖](50-history-swaps.md) | 2026-12-19 |
| 51 | [外部评测只接纳三维判决完整的样例](51-stale-completeness.md) | 2026-12-19 |
| 52 | [从主实验归档重放消融、错误归因与遮蔽核查](52-replay-supplement.md) | 2026-12-19 |
| 53 | [逐轮接口与批量实验的一致性验证](53-public-memory-parity.md) | 2026-12-19 |
| 54 | [直接从随附观测量重建学术报告图表](54-portable-typesetting.md) | 2026-12-19 |
| 55 | [把全部检查点错误分为起点失误与后续损失](55-version-errors.md) | 2026-12-19 |
| 56 | [四操作写入器的候选与类别对照结果](56-candidate-results.md) | 2026-12-19 |
| 57 | [核验外部判分复用并固定两种证据的交叉诊断](57-transfer-overlap.md) | 2026-12-19 |
| 58 | [验证可独立安装的账本与完整提示词](58-installable-core.md) | 2026-12-19 |
| 59 | [逐题核对受控续写与改写实验的原始输出](59-check-intervention-rows.md) | 2026-12-19 |
| 60 | [按问题类型分解相对两种基线的答对数差异](60-question-mix.md) | 2026-12-19 |
| 61 | [在每日判分限额下保存进度并核算剩余请求](61-quota-recovery.md) | 2026-12-19 |
| 62 | [固定第二种模型的写入复核并用原模型验证](62-writer-backbone-protocol.md) | 2026-12-19 |
| 63 | [检验生效前一天与生效日的两个取值](63-calendar-boundaries.md) | 2026-12-19 |
| 64 | [固定精确和含糊时间的配对输入与日历计算规则](64-calendar-protocol.md) | 2026-12-19 |
| 65 | [让历史证据指向实际使用的事实版本](65-cite-historical-version.md) | 2026-12-19 |
| 66 | [核对模型快照与外部输入，处理试跑中的回答截断](66-transfer-inputs.md) | 2026-12-19 |
| 67 | [让会话裁剪的单元测试摆脱联网依赖](67-offline-trimming-tests.md) | 2026-12-19 |
| 68 | [在同三段开发对话上实测九种方法的冷热缓存耗时](68-cold-warm-benchmark.md) | 2026-12-19 |
| 69 | [为独立评审提供不含方法和原判决的离线表单](69-masked-review-forms.md) | 2026-12-19 |
| 70 | [固定只改写入说明的四操作对照并验证原样重放](70-policy-only-protocol.md) | 2026-12-19 |
| 71 | [换用 Phi 后，写入错误仍减少，但原因不同](71-second-backbone-results.md) | 2026-12-19 |
| 72 | [固定外部评测中回答达到生成上限时的敏感性检查](72-output-limit-protocol.md) | 2026-12-19 |
| 73 | [核对两款模型的日期恢复与原始对话适用范围](73-calendar-results.md) | 2026-12-19 |
| 74 | [固定同一批对话上的两种写入与两种记录视图](74-store-view-protocol.md) | 2026-12-19 |
| 75 | [两款模型对同一段写入说明的反应相反](75-instruction-writing.md) | 2026-12-19 |
| 76 | [逐轮保存并恢复双时态账本](76-sqlite-storage.md) | 2026-12-19 |
| 77 | [固定空候选补读的收益与风险检验](77-empty-recovery-protocol.md) | 2026-12-19 |
| 78 | [用开发集定位补读误填并固定专名写入限制](78-recovery-dev.md) | 2026-12-19 |
| 79 | [让补读在抽取格式错误时按原批量口径执行](79-empty-invalid.md) | 2026-12-19 |
| 80 | [核对补读的漏记收益、误填代价与专名限制](80-recovery-writing.md) | 2026-12-19 |
| 81 | [比较不同误填代价下的写入取舍](81-recovery-costs.md) | 2026-12-19 |
| 82 | [让同题同文原判优先于跨题缓存](82-same-probe-grades.md) | 2026-12-19 |
| 83 | [分离真正更新与应当保持的分支](83-continuation-results.md) | 2026-12-19 |
| 84 | [核算换一种问法造成的损失和恢复](84-wording-results.md) | 2026-12-19 |
| 85 | [比较原话、活动事实和全部版本的外部表现](85-lme-controls.md) | 2026-12-19 |
| 86 | [量化写入提示对最终问答与旧值误用的影响](86-policy-answers.md) | 2026-12-19 |
| 87 | [控制官方 STALE 判分的批次间隔](87-stale-batch-pacing.md) | 2026-12-19 |
| 88 | [追踪补充说明缩小了哪类问题的差距](88-policy-breakdown.md) | 2026-12-19 |
| 89 | [核算 STALE 四种条件与输出上限影响](89-stale-transfer-results.md) | 2026-12-19 |
| 90 | [分离记录组织和展示历史的影响](90-store-view-results.md) | 2026-12-19 |
| 91 | [评估空候选补读带来的答题收益与误用风险](91-recovery-answers.md) | 2026-12-19 |
| 92 | [单列双属性补读的问答验证方案](92-named-answer-protocol.md) | 2026-12-19 |
| 93 | [逐题检验只补写城市和雇主时的回答](93-named-answers.md) | 2026-12-19 |
| 94 | [从逐题证据生成双语图表与离线查看器](94-report-evidence.md) | 2026-12-19 |
| 95 | [完成中英文研究报告与一页摘要](95-academic-report.md) | 2026-12-19 |
| 96 | [制作双语 A1 学术海报与四页 A4 讲义](96-print-editions.md) | 2026-12-19 |
| 97 | [打包展示材料、复现记录与独立复核表](97-research-release.md) | 2026-12-19 |
| 98 | [重排研究首页并从复验证据生成对照图](98-research-readme.md) | 2026-12-20 |
| 99 | [用雇主变更解释研究方法与配对评测](99-readme-method.md) | 2026-12-20 |
| 100 | [用一张架构图串起记忆写入与查询](100-readme-architecture.md) | 2026-12-21 |
| 101 | [将中文报告精编成 15 页黑白论文](101-concise-paper.md) | 2026-12-24 |
| 102 | [编排 15 页英文论文并独立撰写相关工作](102-english-paper.md) | 2026-12-24 |
| 103 | [为英文精简论文补充学号与 AI 使用声明](103-ai-disclosure.md) | 2026-12-24 |
| 104 | [移除英文论文中的数据与代码提供说明](104-paper-availability.md) | 2026-12-24 |
| 105 | [重新编译并核对英文论文提交版](105-final-paper-pdf.md) | 2026-12-24 |
