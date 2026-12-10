# 生产取证能把混用追到哪一步

**【已证实事实】#439242 和 #440062 的正式记录确实混用了不同尝试。** 2026-12-06 的只读快照中，两点的性能统计仅匹配无效原件，请求时间线逐条匹配有效重试，主日志字节也匹配同一重试。11 月 23 日一份生产维护回执已记录这两个重试的压缩请求日志指纹。更早的 8 月生产分发有记录，对应的 App 作业日志已过期，无法从中证明第一次跨来源写入的时刻或文件顺序。**#445010 的完整生产作业日志还在，可以直接观察先短暂混用、再被整批覆盖的过程。** 本章的时间均为 UTC。各次本地 SQL 写入见[历史版本实验](history.md)。

## 1. 将原件、实际附件与生产点分别认领

| 公开点 | 性能聚合 ID，来源尝试 | 完成请求 / 总吞吐 tok/s/GPU | 实际请求日志的原始工件 ID，来源尝试 | 轨迹行数 | 主日志工件 ID |
|---|---|---|---|---:|---|
| #439242 | 8983562945，尝试 1，false | 456 / 2602.39471 | 9012457399，尝试 3，true | 832 | 9012458235，尝试 3 |
| #440062 | 9210205002，尝试 1，false | 842 / 10015.67539 | 9211896755，尝试 2，true | 1,133 | 9211897170，尝试 2 |
| #445010 | 11868197219，尝试 1，false | 1 / 0 | 11868038479，尝试 1，false | 289 | 11867973552，尝试 1 |

[逐候选核对结果](production/evidence/summary.json)以[原始汇总与逐任务聚合](../agentx-current-replay/pipeline/provenance.json)认领性能来源。两个 GLM 点各比较 18 项统计，Kimi 对照比较可用的 8 项，另核对完成数与吞吐。只认领这些性能字段，其他列可能由附件派生或经后续回填。分别用每个候选的 JSONL [独立重建](../agentx-history-correction/seed/timeline.py)完整时间线，与[线上响应归档](../agentx-history-correction/inspection/public/http.json)逐字段比较。再取每个候选的主日志，与[线上下载的 SHA-256](../agentx-history-correction/seed/server-logs.json)比较。三个维度都有唯一匹配。GLM 的主日志是 `results/server.log`，Kimi 接口返回的主日志是 `results/benchmark.log`。此结论仅针对主日志，未把同目录下所有附加文件视为同一来源。轨迹行数包含预热与错误请求，和正式完成数的统计范围不同。

**两个 8 月运行没有 `results_bmk` 整批文件。** [完整备份目录](../agentx-current-replay/pipeline/inventory.json)分别有 7 个、8 个逐任务聚合。#439242 的同槽位共有三次尝试，第二份聚合完成数为零，不能解释公开值。#440062 有两份。#445010 则[确有整批工件](../agentx-validity-history/publication/445010/11881350124.zip)，并发 24 在同一文件中出现两次。三个点需要分别分析。

## 2. 8 月入库和 9 月回填能证明什么

| 测点 | 上游原运行 → 合并运行 | 合并分发及对应 App 执行 | 历史 App 提交 |
|---|---|---|---|
| #439242 | [31141585420](https://github.com/SemiAnalysisAI/InferenceX/actions/runs/31141585420) → [31232842323](https://github.com/SemiAnalysisAI/InferenceX/actions/runs/31232842323) | 8 月 8 日 01:32，唯一时间匹配的 [App 作业](https://github.com/SemiAnalysisAI/InferenceX-app/actions/runs/31232878647/job/93040000897)成功 | [4097c8c8](https://github.com/SemiAnalysisAI/InferenceX-app/tree/4097c8c8cc39eee541da2aaeed59434d9638f05a) |
| #440062 | [31765309673](https://github.com/SemiAnalysisAI/InferenceX/actions/runs/31765309673) → [32208849279](https://github.com/SemiAnalysisAI/InferenceX/actions/runs/32208849279) | 8 月 19 日 02:32，唯一时间匹配的 [App 作业](https://github.com/SemiAnalysisAI/InferenceX-app/actions/runs/32208902847/job/95937462264)成功 | [28e81733](https://github.com/SemiAnalysisAI/InferenceX-app/tree/28e8173332944b4b77869390ee883c4764eb6bf8) |

[上游合并日志](../agentx-validity-history/audit/trace.json)直接列出 `source-run-id`、`merge-run-id` 和 `database-target=production`。再次检查 [App 作业元数据](production/evidence/initial.json)，两次均为 `repository_dispatch`，运行和单作业的日志下载均为 HTTP 410，工件列表为空，原上游备份桶未找到对应 App 作业日志。**上游载荷与 App 时窗匹配，缺少接收端逐点回执。** GitHub 工件的创建时间证明生产者先后上传的顺序。旧 App 按[实际目录枚举](https://github.com/SemiAnalysisAI/InferenceX-app/blob/4097c8c8cc39eee541da2aaeed59434d9638f05a/packages/db/src/ingest-ci-run.ts#L393-L401)处理文件，[异步准备轨迹](https://github.com/SemiAnalysisAI/InferenceX-app/blob/4097c8c8cc39eee541da2aaeed59434d9638f05a/packages/db/src/ingest-ci-run.ts#L586-L638)。上传、扫描、指标写入和轨迹完成时间各有含义。旧版 SQL 的[冲突更新](https://github.com/SemiAnalysisAI/InferenceX-app/blob/4097c8c8cc39eee541da2aaeed59434d9638f05a/packages/db/src/etl/benchmark-ingest.ts#L75-L89)保留已有外键，[主日志](https://github.com/SemiAnalysisAI/InferenceX-app/blob/4097c8c8cc39eee541da2aaeed59434d9638f05a/packages/db/src/etl/benchmark-ingest.ts#L95-L133)和[轨迹](https://github.com/SemiAnalysisAI/InferenceX-app/blob/4097c8c8cc39eee541da2aaeed59434d9638f05a/packages/db/src/etl/trace-replay-ingest.ts#L255-L268)只给尚未关联的行填入附件。这足以在一次调用内形成混用。**【推测性观点】两点在首次入库即混用，是与历史代码、实测和公开结果相容的解释。现存生产证据无法排除后来再次入库。**

**确有后续维护，能核对其写入范围。** [PR #971](https://github.com/SemiAnalysisAI/InferenceX-app/pull/971)列出的 9 月 2 日与 3 日两次 GLM 检查都在预览分支。合并后，9 月 3 日 04:56 的[生产回填 33716864129](https://github.com/SemiAnalysisAI/InferenceX-app/actions/runs/33716864129)针对 #440062 的源运行，15:39 的[生产回填 33773888279](https://github.com/SemiAnalysisAI/InferenceX-app/actions/runs/33773888279)针对 #439242 的源运行。[作业步骤](production/evidence/backfills.json.gz)均成功，日志现为 410。[当时工作流](https://github.com/SemiAnalysisAI/InferenceX-app/blob/e2e4014714a3305f73cd38be2f69a804a5f07159/.github/workflows/recompute-agentic-metrics.yml#L88-L103)从已有关联的附件重算[图表序列](https://github.com/SemiAnalysisAI/InferenceX-app/blob/e2e4014714a3305f73cd38be2f69a804a5f07159/packages/db/src/backfill-chart-series.ts#L106-L140)、[聚合统计](https://github.com/SemiAnalysisAI/InferenceX-app/blob/e2e4014714a3305f73cd38be2f69a804a5f07159/packages/db/src/backfill-aggregate-stats.ts#L165-L176)与 [ATOM 容量](https://github.com/SemiAnalysisAI/InferenceX-app/blob/e2e4014714a3305f73cd38be2f69a804a5f07159/packages/db/src/etl/atom-kv-capacity.ts#L55-L83)。这些写入不改主日志和轨迹外键，也不覆盖完成请求或总吞吐。可以解释派生列的变化，无法解释原始附件从一次尝试切换到另一次。针对 #440062 的[同期测试](https://github.com/SemiAnalysisAI/InferenceX-app/blob/e2e4014714a3305f73cd38be2f69a804a5f07159/packages/db/src/etl/atom-kv-capacity.test.ts#L22-L25)中三个容量数的顺序与有效重试日志前三项相同，但两个候选都出现这些数，测试也没有保留输入日志的哈希，只能作旁证。

## 3. 11 月 23 日的独立生产回执锁定轨迹来源

[2026-11-23 的全量维护](https://github.com/SemiAnalysisAI/InferenceX-app/actions/runs/45241134760)由默认分支推送触发，是所检索的全量重算中最早仍能下载完整性清单的一次。作业先记录每个测点和已存附件指纹，再重算派生统计，最后验证关键字段未变。[当时的完整性查询](https://github.com/SemiAnalysisAI/InferenceX-app/blob/ddcff60bb570f7a190876daa471fa512f39d42a0/packages/db/src/verify-agentic-backfill.ts#L26-L53)记录了点 ID、轨迹 ID、压缩请求日志和压缩服务器指标的 MD5，以及时间线条数。我们逐件核对 GitHub 的 ZIP SHA-256，保存 16 个分片中命中目标的三份原始 ZIP。

| 公开点 | 清单 ZIP | 当时的轨迹 ID | 请求日志 gzip MD5 | 唯一匹配的工件 |
|---|---|---:|---|---|
| #439242 | [14855045307](production/evidence/14855045307.zip) | 796 | `33da76b3161a40d6c030c9a4f6b20656` | 9012457399，有效重试 |
| #440062 | [14853774491](production/evidence/14853774491.zip) | 1312 | `65c05c6e24a72fe5a448132a28dd7f9e` | 9211896755，有效重试 |
| #445010 | [14854871367](production/evidence/14854871367.zip) | 3859 | `90006aea32127638654dc149038a7c2a` | 11868038479，无效原件 |

对三个槽位的全部七个候选，按[当时的流式压缩](https://github.com/SemiAnalysisAI/InferenceX-app/blob/4097c8c8cc39eee541da2aaeed59434d9638f05a/packages/db/src/etl/trace-replay-ingest.ts#L115-L132)重算 JSONL 指纹。[复算工具](production/gzip-hash.ts)令 gzip 头中的操作系统字节与 Ubuntu 生产机一致，未改动原始内容。每点恰有一份[压缩指纹相同的请求日志](production/evidence/profile-matches.json)，该工件内的[服务器指标](production/evidence/server-metrics.json)也与回执一致。使用 MD5 是为了对齐当时的数据库清单，原始成员另存 SHA-256。**这一回执把轨迹归属提前证实到 11 月 23 日。** `server_hash` 是 `server_metrics_export.json` 压缩后的摘要，主日志是单独的内容。清单只有基准整行的 MD5，缺少性能明文和主日志内容，因此对两个 8 月点，三者同时混用的直接证据仍是 12 月 6 日公开快照。

## 4. #445010 可以定位到秒的生产对照

[2026-10-15 的生产运行](https://github.com/SemiAnalysisAI/InferenceX-app/actions/runs/38788334369)中，[入库作业](https://github.com/SemiAnalysisAI/InferenceX-app/actions/runs/38788334369/job/116606047684)在提交 [b13806f8](https://github.com/SemiAnalysisAI/InferenceX-app/tree/b13806f86e03eeb7d5aa436463505c1b60e14c83)导入源运行 38451594384。下表时间来自[带原日志行号的节选](production/evidence/october-steps.json)，精确到毫秒。A 为尝试 1 的失败原件，B 为尝试 2 的有效重试。

| 生产日志 UTC | 原行号 | 作业观察与代码支持的解释 |
|---|---:|---|
| 18:47:48.464 | 674、680 | 第 5/11 个文件 A 插入 1 个新点。 |
| 18:47:49.688 | 702–708 | A 的日志处理完成，轨迹检查发现 1 个尚未关联的点，任务入队。 |
| **18:47:49.874** | **710、716** | **第 6/11 个文件 B 命中同一行，报告 1 次冲突更新。按当时 SQL，此时性能取 B，已存主日志仍取 A。此处是可定位的首次混用。** |
| 18:47:51.640 | 719、733–738 | A 的 289 条请求生成轨迹 ID 3859 并关联。关联操作在事务内，随后日志确认写入完成。此时 B 的性能与 A 的两份附件共存。 |
| 18:47:53.853 | 739–744 | B 的主日志步骤结束，已有主日志 ID 会被保留。B 的轨迹检查发现 0 个未关联点，跳过。 |
| 18:48:04.985 | 828 起 | 第 11/11 个整批文件按 B、A 顺序包含两条并发 24 记录，批内取最后的 A，恢复 A 的关键性能数值。 |
| 18:48:48.250 | 1122 | 数据库读回 `[445010] … conc=24 tput=0`。后续 [PowerX 发布回执](../agentx-validity-history/publication/445010/power.zip)也含同一 ID。 |

这些时间是客户端日志打印时刻，未取得数据库事务提交时间。判断“主日志仍为 A”依据[主日志仅在外键为空时写入](https://github.com/SemiAnalysisAI/InferenceX-app/blob/b13806f86e03eeb7d5aa436463505c1b60e14c83/packages/db/src/etl/benchmark-ingest.ts#L207-L230)与[指标冲突更新](https://github.com/SemiAnalysisAI/InferenceX-app/blob/b13806f86e03eeb7d5aa436463505c1b60e14c83/packages/db/src/etl/benchmark-ingest.ts#L117-L140)，生产日志未逐步输出整行明文。11 月的回执仍出现轨迹 3859，与 10 月明确创建的 ID 相同。[PR #1368](https://github.com/SemiAnalysisAI/InferenceX-app/pull/1368)曾拟只回填性能，作者说明线上轨迹对应失败尝试，PR 最终关闭且未合并。不能把此提案记为生产写入。随后合并的 [PR #1374](https://github.com/SemiAnalysisAI/InferenceX-app/pull/1374)调整重试选择，历史数据是否重写须另查作业。

## 5. 后续检索范围与离线复核

检索范围为 2026-08-08 至 2026-12-06 公开 App 工作流。两条入库工作流共接受 [731 次仓库分发](production/evidence/dispatches.json.gz)。排除 77 次常规分发后，逐一检查 654 次明确标为 `ingest-agentic-results` 的执行。[分发输入清单](production/evidence/dispatch-inputs.json.gz)中，557 次成功取回日志并解析出 `SOURCE_RUN_ID`，97 次日志已过期（HTTP 410）。其中只有 10 月 15 日的原始执行将三个目标源运行之一作为输入。另有 5 份后续日志文本提及同一源 ID，实际输入均为其他运行。在可读分发中未找到第二次接收这三个目标的执行，8 月初次分发也在已过期的 97 次中。

[维护与手工摄取记录](production/evidence/census.json.gz)覆盖 147 次指标重算、8 次日志文件回填，以及两个入库工作流的 29 次手动执行。手动执行中 9 份日志可读，未命中三个源运行，另外 20 份为 HTTP 410。针对各源运行检索命名的 [PowerX 回执](production/evidence/publication-artifacts.json)，仅 #445010 有保留。这些结果不涵盖未公开的 SQL 操作、日志已过期的任务、直接复制数据库或其他未记录的维护。若要确认两个 8 月点第一次混用的写入顺序，仍需当时的逐文件日志、数据库变更记录或同期带完整性能和附件身份的快照。

```bash
python3 -B production/check.py
python3 -B production/fingerprint.py --full
```

第一条核对公开状态、候选和生产日志，第二条用 Bun 重新计算压缩后摘要。默认只读已有归档，`--full` 额外处理服务器指标，最大单个临时文件约 668 MB。可选的在线取证工具 [collect.py](production/collect.py)、[backfills.py](production/backfills.py)和 [dispatches.py](production/dispatches.py)均只用公开 GET，输出到指定目录。在线工件可能继续过期，以存档为准。若以后需长期审计，可在发布时记录逐点的聚合、profile、主日志工件 ID、成员哈希和实际提交顺序，并将回执保留在超过 GitHub 日志有效期的归档中。
