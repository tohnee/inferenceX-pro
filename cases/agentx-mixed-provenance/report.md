# 一个 AgentX 测点为何会显示两次测量的结果

2026 年 12 月 6 日 · 三个历史生产作业 · 真实工件与回执 · 隔离 PostgreSQL 17.11

[逐步查看写入过程](history/explore.html) · [历史 SQL 事件 CSV](history/steps.csv) · [修复对照 CSV](current/matrix.csv) · [增量补丁](patches/InferenceX-app.patch) · [复现脚本](verify.sh)

## 核心结论

**同一个数据库键标识一组测试条件，允许多次测量命中。历史代码对这几部分采用了不同的写入规则。** 性能指标取后一次成功的 upsert，主日志沿用已挂接的引用，轨迹则由先取得空引用的异步任务挂接。于是一次 upsert 就可以把两次测量放到同一行，后续任务还会继续改变这行的来源组合。

**【已证实事实】在复现 #439242 和 #440062 公开状态的本地历史实验中，第一次混用发生在目标行的第三次写入。** 有效重试先写入指标并挂上主日志，随后无效原件的聚合覆盖指标，保留重试日志。此时轨迹还未挂接。稍后重试的轨迹任务取得空引用，最终成为“无效原件指标、有效重试轨迹、有效重试日志”。用两个点当时的代码、完整来源运行和归档 ZIP 均可复现，不需要先人为拼出混合行。

**【推测性观点】这是两个 GLM 点在生产上形成混用的有力解释。** 两次 8 月作业的详细日志均返回 HTTP 410，没有逐行的生产 SQL 日志。能证实生产分发、所用版本、11 月存储的轨迹与 12 月的公开组合，无法证明 8 月生产上也是第三次写入或同样的线程顺序。对照点 #445010 留有更完整的生产日志，能把一次短暂混用定位到当次作业中的具体步骤。

## 三个点的写入顺序与证据强度

下表的“原件”表示性能对应的无效测量，“重试”表示已核实为有效的替代测量。完成数仅计正式测量成功的请求，轨迹条数还包括预热和失败。时间均为 UTC。

|公开点与生产作业|历史代码下首次混用|最终公开状态与生产证据|
|---|---|---|
|[#439242](https://github.com/SemiAnalysisAI/InferenceX-app/actions/runs/31232878647)，`4097c8c`|重试先写 655 次完成并关联日志，随后原件 upsert 改为 456 次完成。中间的零成功候选被跳过。|指标来自尝试 1，832 条轨迹与日志来自尝试 3。11 月回执保留轨迹 ID 796。同一文件顺序下，单线程可复现公开组合，四线程另一次重放挂上了原件轨迹。8 月逐步顺序无法确认。|
|[#440062](https://github.com/SemiAnalysisAI/InferenceX-app/actions/runs/32208902847)，`28e8173`|重试先写 1,046 次完成并关联日志，随后原件 upsert 改为 842 次完成。|指标来自尝试 1，1,133 条轨迹与日志来自尝试 2。11 月回执保留轨迹 ID 1312。原生四线程重放得到公开组合。8 月逐步顺序无法确认。|
|[#445010](https://github.com/SemiAnalysisAI/InferenceX-app/actions/runs/38788334369/job/116606047684)，`b13806f`|方向相反。原件先写 1 次完成并关联日志，10 月 15 日 18:47:49.874 左右重试命中同一行，改为 2,543 次完成。|随后挂接原件轨迹 3859，重试轨迹跳过，整批再将完成数写回 1。最终指标、289 条轨迹和主日志都属于无效原件。生产日志可定位中间的冲突更新，本地移除整批文件时混用持续到结束。|

[历史重放](history.md)保留逐步行快照、事务号和 SQL 语句。调整文件次序可以翻转两个 GLM 点的混用方向，异步调度也能改变最后的轨迹。**首次混用和最终状态是两个不同的观察时刻。** #445010 的终态一致会掩盖中间的混用，#439242 的一次原生调度也不足以证明唯一的终态。

[生产证据](production.md)另列生产分发、作业日志、维护回填和完整性回执。11 月 23 日的[生产完整性作业](https://github.com/SemiAnalysisAI/InferenceX-app/actions/runs/45241134760)在三个分片里保留了压缩 profile 的 MD5，按当时压缩格式重建后均匹配唯一候选。该回执能证明当时存储的轨迹身份。其中的服务器指标摘要不代表主日志，主日志另用[公开文本摘要](../agentx-history-correction/seed/server-logs.json)对照。12 月 6 日的[公开接口快照](../agentx-history-correction/inspection/public/http.json)确认完整的对外组合。后续回填的代码与覆盖范围见[回填核对](production/evidence/backfills.json.gz)。

## 上一次补丁的边界与本次修复

上一次补丁先排除明确无效的候选，再处理重试和整批去重，三个完整来源首次入库均得到有效且一致的测量。**它无法阻止分两次摄取时的跨来源覆盖。** 例如先写入有效重试，再补传没有原始汇总的旧聚合。旧聚合的标记为未知，可通过现有检查，它的指标会覆盖重试指标，同时留下重试附件。即使反过来给存量无效行提交全套有效重试，也会留下无效原件的附件。

[本次最小修复](fix.md)只改 App。迁移 030 新增可空的来源指纹，将聚合路径、成员摘要、行号、原始汇总和实际选中的轨迹、服务器指标及日志绑定起来。在 SQL 冲突更新处原子比较，只有新旧指纹均存在且相同才允许覆盖。被拒绝的行不向附件任务返回 ID，回执记录 `source_conflict` 和告警，同批其他点继续处理。旧工件首次入库仍遵循原来的有效性策略，存量行缺少来源指纹时拒绝自动改写。申请替换已发布测量应采用[先核对再纠正的独立流程](../agentx-history-correction/report.html)。

|检验|上一次补丁 `b219002`|本次增量 `22bb3c0`|
|---|---|---|
|三个完整批次首次入库|三个槽位均选中有效重试|相同|
|31 组串行试验，最后一次入库新产生混用的组数|10|0|
|#445010 两个进程实际争用同一槽位|旧指标、有效附件|保留先写入的完整有效测量，拒绝后来的不同来源|
|已有混合行，重新提交重试|这三个示例恰好恢复一致，其他输入仍可能造成新的混用|保留混合行并告警，需要独立纠正|
|完全同源重入，或同源补挂丢失的附件|可执行|可执行，指标来源不变|

[31 组串行实验](current.md)每个版本各执行 62 次入库。新增补丁在 19 组拒绝跨来源或来源未知的存量冲突，目标行未发生写入，完整批次的 18 个邻点摘要一致。上表的 10 和 0 反映选定对照中的行为，不能作为线上发生率。另用两个真实 CLI 进程做[并发对照](current/fixed/race.json)。[原生回归](fix/native-tests.txt)中，旧补丁有 6 项新 SQL 测试失败，增量修复后数据库套件 1,873 项全部通过，工作区库配置下的 DB 类型检查通过。

## 局限与采用建议

- 该修复防止使用新版共享摄取 SQL 的写入者在冲突时替换来源。它不追溯修正旧记录，不覆盖绕过该 SQL 的管理脚本，也不能证明输入包内部本来就配对正确。发布时需要一起升级写入者，不能依赖旧写入者维护新指纹。
- 选择保守拒绝。旧行缺指纹，即使新件实际相同也会被拒绝。补传原先缺少的文件、改变路径或重新打包也可能改变指纹。附件链接丢失而输入仍相同则可以重建。`source_conflict` 是告警，工作流仍可能成功，需要审阅逐行回执。
- 同源重入仍沿用原有指标更新逻辑。三个点部分派生字段发生变化，数值差分在[汇总 JSON](current/summary.json)。本轮保证的是来源一致性。若要进一步保证同源重入后所有派生指标不变，应独立修复和验证。
- 使用公开工件、版本快照与只读回执，数据库写入均在本地临时实例中完成。没有执行生产迁移、线上修正、部署、缓存刷新或原始硬件重测。旧版本的本地文件系统和线程调度不能还原当年的全部执行环境。

## 复核入口

在本目录运行 `bash verify.sh` 校验封存的证据、来源指纹、历史事件和新旧对照。`bash verify.sh --full` 会重新建立临时数据库、重放历史与当前代码、运行原生测试并检查离线报告。需要前几轮案例的归档、Git 对象、各版本 Bun 的本地缓存、Python 3.11+、PostgreSQL 17、jq、unzip、tar 和浏览器检验依赖。工件解压与摘要计算涉及大文件，请预留至少 15 GB 临时空间，默认串行执行。

- [历史版本脚本](history/verify.sh)和[逐步事件](history/steps.csv)用于复查首次混用。异步顺序可能变化，检验依据来源及关键事件。
- [生产证据脚本](production/check.py)和[归档指纹复算](production/fingerprint.py)使用已保存的回执，不需要生产数据库连接。
- [当前版本对照](current/verify.sh)和[原生测试](fix/test.sh)以本地源码基线加两次补丁重建。完整演练不读取生产连接配置。
- [增量补丁](patches/InferenceX-app.patch)基于[上一次 App 补丁](../agentx-validity-fix/patches/InferenceX-app.patch)，只提交到独立本地工作树。请核对[版本清单](versions.json)和迁移 030，先在测试库应用。此处未推送或修改三个原仓库的默认分支。


---

## 生产取证能把混用追到哪一步

**【已证实事实】#439242 和 #440062 的正式记录确实混用了不同尝试。** 2026-12-06 的只读快照中，两点的性能统计仅匹配无效原件，请求时间线逐条匹配有效重试，主日志字节也匹配同一重试。11 月 23 日一份生产维护回执已记录这两个重试的压缩请求日志指纹。更早的 8 月生产分发有记录，对应的 App 作业日志已过期，无法从中证明第一次跨来源写入的时刻或文件顺序。**#445010 的完整生产作业日志还在，可以直接观察先短暂混用、再被整批覆盖的过程。** 本章的时间均为 UTC。各次本地 SQL 写入见[历史版本实验](history.md)。

### 1. 将原件、实际附件与生产点分别认领

| 公开点 | 性能聚合 ID，来源尝试 | 完成请求 / 总吞吐 tok/s/GPU | 实际请求日志的原始工件 ID，来源尝试 | 轨迹行数 | 主日志工件 ID |
|---|---|---|---|---:|---|
| #439242 | 8983562945，尝试 1，false | 456 / 2602.39471 | 9012457399，尝试 3，true | 832 | 9012458235，尝试 3 |
| #440062 | 9210205002，尝试 1，false | 842 / 10015.67539 | 9211896755，尝试 2，true | 1,133 | 9211897170，尝试 2 |
| #445010 | 11868197219，尝试 1，false | 1 / 0 | 11868038479，尝试 1，false | 289 | 11867973552，尝试 1 |

[逐候选核对结果](production/evidence/summary.json)以[原始汇总与逐任务聚合](../agentx-current-replay/pipeline/provenance.json)认领性能来源。两个 GLM 点各比较 18 项统计，Kimi 对照比较可用的 8 项，另核对完成数与吞吐。只认领这些性能字段，其他列可能由附件派生或经后续回填。分别用每个候选的 JSONL [独立重建](../agentx-history-correction/seed/timeline.py)完整时间线，与[线上响应归档](../agentx-history-correction/inspection/public/http.json)逐字段比较。再取每个候选的主日志，与[线上下载的 SHA-256](../agentx-history-correction/seed/server-logs.json)比较。三个维度都有唯一匹配。GLM 的主日志是 `results/server.log`，Kimi 接口返回的主日志是 `results/benchmark.log`。此结论仅针对主日志，未把同目录下所有附加文件视为同一来源。轨迹行数包含预热与错误请求，和正式完成数的统计范围不同。

**两个 8 月运行没有 `results_bmk` 整批文件。** [完整备份目录](../agentx-current-replay/pipeline/inventory.json)分别有 7 个、8 个逐任务聚合。#439242 的同槽位共有三次尝试，第二份聚合完成数为零，不能解释公开值。#440062 有两份。#445010 则[确有整批工件](../agentx-validity-history/publication/445010/11881350124.zip)，并发 24 在同一文件中出现两次。三个点需要分别分析。

### 2. 8 月入库和 9 月回填能证明什么

| 测点 | 上游原运行 → 合并运行 | 合并分发及对应 App 执行 | 历史 App 提交 |
|---|---|---|---|
| #439242 | [31141585420](https://github.com/SemiAnalysisAI/InferenceX/actions/runs/31141585420) → [31232842323](https://github.com/SemiAnalysisAI/InferenceX/actions/runs/31232842323) | 8 月 8 日 01:32，唯一时间匹配的 [App 作业](https://github.com/SemiAnalysisAI/InferenceX-app/actions/runs/31232878647/job/93040000897)成功 | [4097c8c8](https://github.com/SemiAnalysisAI/InferenceX-app/tree/4097c8c8cc39eee541da2aaeed59434d9638f05a) |
| #440062 | [31765309673](https://github.com/SemiAnalysisAI/InferenceX/actions/runs/31765309673) → [32208849279](https://github.com/SemiAnalysisAI/InferenceX/actions/runs/32208849279) | 8 月 19 日 02:32，唯一时间匹配的 [App 作业](https://github.com/SemiAnalysisAI/InferenceX-app/actions/runs/32208902847/job/95937462264)成功 | [28e81733](https://github.com/SemiAnalysisAI/InferenceX-app/tree/28e8173332944b4b77869390ee883c4764eb6bf8) |

[上游合并日志](../agentx-validity-history/audit/trace.json)直接列出 `source-run-id`、`merge-run-id` 和 `database-target=production`。再次检查 [App 作业元数据](production/evidence/initial.json)，两次均为 `repository_dispatch`，运行和单作业的日志下载均为 HTTP 410，工件列表为空，原上游备份桶未找到对应 App 作业日志。**上游载荷与 App 时窗匹配，缺少接收端逐点回执。** GitHub 工件的创建时间证明生产者先后上传的顺序。旧 App 按[实际目录枚举](https://github.com/SemiAnalysisAI/InferenceX-app/blob/4097c8c8cc39eee541da2aaeed59434d9638f05a/packages/db/src/ingest-ci-run.ts#L393-L401)处理文件，[异步准备轨迹](https://github.com/SemiAnalysisAI/InferenceX-app/blob/4097c8c8cc39eee541da2aaeed59434d9638f05a/packages/db/src/ingest-ci-run.ts#L586-L638)。上传、扫描、指标写入和轨迹完成时间各有含义。旧版 SQL 的[冲突更新](https://github.com/SemiAnalysisAI/InferenceX-app/blob/4097c8c8cc39eee541da2aaeed59434d9638f05a/packages/db/src/etl/benchmark-ingest.ts#L75-L89)保留已有外键，[主日志](https://github.com/SemiAnalysisAI/InferenceX-app/blob/4097c8c8cc39eee541da2aaeed59434d9638f05a/packages/db/src/etl/benchmark-ingest.ts#L95-L133)和[轨迹](https://github.com/SemiAnalysisAI/InferenceX-app/blob/4097c8c8cc39eee541da2aaeed59434d9638f05a/packages/db/src/etl/trace-replay-ingest.ts#L255-L268)只给尚未关联的行填入附件。这足以在一次调用内形成混用。**【推测性观点】两点在首次入库即混用，是与历史代码、实测和公开结果相容的解释。现存生产证据无法排除后来再次入库。**

**确有后续维护，能核对其写入范围。** [PR #971](https://github.com/SemiAnalysisAI/InferenceX-app/pull/971)列出的 9 月 2 日与 3 日两次 GLM 检查都在预览分支。合并后，9 月 3 日 04:56 的[生产回填 33716864129](https://github.com/SemiAnalysisAI/InferenceX-app/actions/runs/33716864129)针对 #440062 的源运行，15:39 的[生产回填 33773888279](https://github.com/SemiAnalysisAI/InferenceX-app/actions/runs/33773888279)针对 #439242 的源运行。[作业步骤](production/evidence/backfills.json.gz)均成功，日志现为 410。[当时工作流](https://github.com/SemiAnalysisAI/InferenceX-app/blob/e2e4014714a3305f73cd38be2f69a804a5f07159/.github/workflows/recompute-agentic-metrics.yml#L88-L103)从已有关联的附件重算[图表序列](https://github.com/SemiAnalysisAI/InferenceX-app/blob/e2e4014714a3305f73cd38be2f69a804a5f07159/packages/db/src/backfill-chart-series.ts#L106-L140)、[聚合统计](https://github.com/SemiAnalysisAI/InferenceX-app/blob/e2e4014714a3305f73cd38be2f69a804a5f07159/packages/db/src/backfill-aggregate-stats.ts#L165-L176)与 [ATOM 容量](https://github.com/SemiAnalysisAI/InferenceX-app/blob/e2e4014714a3305f73cd38be2f69a804a5f07159/packages/db/src/etl/atom-kv-capacity.ts#L55-L83)。这些写入不改主日志和轨迹外键，也不覆盖完成请求或总吞吐。可以解释派生列的变化，无法解释原始附件从一次尝试切换到另一次。针对 #440062 的[同期测试](https://github.com/SemiAnalysisAI/InferenceX-app/blob/e2e4014714a3305f73cd38be2f69a804a5f07159/packages/db/src/etl/atom-kv-capacity.test.ts#L22-L25)中三个容量数的顺序与有效重试日志前三项相同，但两个候选都出现这些数，测试也没有保留输入日志的哈希，只能作旁证。

### 3. 11 月 23 日的独立生产回执锁定轨迹来源

[2026-11-23 的全量维护](https://github.com/SemiAnalysisAI/InferenceX-app/actions/runs/45241134760)由默认分支推送触发，是所检索的全量重算中最早仍能下载完整性清单的一次。作业先记录每个测点和已存附件指纹，再重算派生统计，最后验证关键字段未变。[当时的完整性查询](https://github.com/SemiAnalysisAI/InferenceX-app/blob/ddcff60bb570f7a190876daa471fa512f39d42a0/packages/db/src/verify-agentic-backfill.ts#L26-L53)记录了点 ID、轨迹 ID、压缩请求日志和压缩服务器指标的 MD5，以及时间线条数。我们逐件核对 GitHub 的 ZIP SHA-256，保存 16 个分片中命中目标的三份原始 ZIP。

| 公开点 | 清单 ZIP | 当时的轨迹 ID | 请求日志 gzip MD5 | 唯一匹配的工件 |
|---|---|---:|---|---|
| #439242 | [14855045307](production/evidence/14855045307.zip) | 796 | `33da76b3161a40d6c030c9a4f6b20656` | 9012457399，有效重试 |
| #440062 | [14853774491](production/evidence/14853774491.zip) | 1312 | `65c05c6e24a72fe5a448132a28dd7f9e` | 9211896755，有效重试 |
| #445010 | [14854871367](production/evidence/14854871367.zip) | 3859 | `90006aea32127638654dc149038a7c2a` | 11868038479，无效原件 |

对三个槽位的全部七个候选，按[当时的流式压缩](https://github.com/SemiAnalysisAI/InferenceX-app/blob/4097c8c8cc39eee541da2aaeed59434d9638f05a/packages/db/src/etl/trace-replay-ingest.ts#L115-L132)重算 JSONL 指纹。[复算工具](production/gzip-hash.ts)令 gzip 头中的操作系统字节与 Ubuntu 生产机一致，未改动原始内容。每点恰有一份[压缩指纹相同的请求日志](production/evidence/profile-matches.json)，该工件内的[服务器指标](production/evidence/server-metrics.json)也与回执一致。使用 MD5 是为了对齐当时的数据库清单，原始成员另存 SHA-256。**这一回执把轨迹归属提前证实到 11 月 23 日。** `server_hash` 是 `server_metrics_export.json` 压缩后的摘要，主日志是单独的内容。清单只有基准整行的 MD5，缺少性能明文和主日志内容，因此对两个 8 月点，三者同时混用的直接证据仍是 12 月 6 日公开快照。

### 4. #445010 可以定位到秒的生产对照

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

### 5. 后续检索范围与离线复核

检索范围为 2026-08-08 至 2026-12-06 公开 App 工作流。两条入库工作流共接受 [731 次仓库分发](production/evidence/dispatches.json.gz)。排除 77 次常规分发后，逐一检查 654 次明确标为 `ingest-agentic-results` 的执行。[分发输入清单](production/evidence/dispatch-inputs.json.gz)中，557 次成功取回日志并解析出 `SOURCE_RUN_ID`，97 次日志已过期（HTTP 410）。其中只有 10 月 15 日的原始执行将三个目标源运行之一作为输入。另有 5 份后续日志文本提及同一源 ID，实际输入均为其他运行。在可读分发中未找到第二次接收这三个目标的执行，8 月初次分发也在已过期的 97 次中。

[维护与手工摄取记录](production/evidence/census.json.gz)覆盖 147 次指标重算、8 次日志文件回填，以及两个入库工作流的 29 次手动执行。手动执行中 9 份日志可读，未命中三个源运行，另外 20 份为 HTTP 410。针对各源运行检索命名的 [PowerX 回执](production/evidence/publication-artifacts.json)，仅 #445010 有保留。这些结果不涵盖未公开的 SQL 操作、日志已过期的任务、直接复制数据库或其他未记录的维护。若要确认两个 8 月点第一次混用的写入顺序，仍需当时的逐文件日志、数据库变更记录或同期带完整性能和附件身份的快照。

```bash
python3 -B production/check.py
python3 -B production/fingerprint.py --full
```

第一条核对公开状态、候选和生产日志，第二条用 Bun 重新计算压缩后摘要。默认只读已有归档，`--full` 额外处理服务器指标，最大单个临时文件约 668 MB。可选的在线取证工具 [collect.py](production/collect.py)、[backfills.py](production/backfills.py)和 [dispatches.py](production/dispatches.py)均只用公开 GET，输出到指定目录。在线工件可能继续过期，以存档为准。若以后需长期审计，可在发布时记录逐点的聚合、profile、主日志工件 ID、成员哈希和实际提交顺序，并将回执保留在超过 GitHub 日志有效期的归档中。


---

## 历史代码第一次把不同测量写到同一行的位置

**【已证实事实】在复现两个 GLM 公开结果的临时库里，第三次写入目标行时就发生了混用。** 第一次插入有效重试的指标，第二次关联它的主日志，第三次由无效原件对同一槽位执行 `INSERT … ON CONFLICT … DO UPDATE`。完成数随即从 655 变为 456，或从 1,046 变为 842，日志外键不变。此时轨迹尚未关联。后续异步任务将有效重试的轨迹挂到这条已被覆盖的行上，形成公开可见的三种来源。这里的“第三次”以本地触发器对目标行的观察计数，不能据此断言生产的第三条 SQL 就是该语句。

[离线交互时间线](history/explore.html)可切换三个点、十组试验和各次 SQL 写入，默认显示首次混用。

### 在同一条记录上观察指标与两个附件

下表中的“原”均指历史判定为 false 的原件，“重”指历史判定为 true 的重试。三个来源的次序依次是核心性能指标、原始逐请求 profile 和主服务器日志。空表示当时尚未建立外键。主日志在两个 GLM 点为 `results/server.log`，在 Kimi 点为 `results/benchmark.log`。[逐事件 CSV](history/steps.csv)记录每一步的本地行 ID、事务号、完成数、吞吐和来源，[汇总清单](history/summary.json)列出每次试验全部文件的相关顺序和公开指标差异。

|目标与完整试验|第 1 步|第 2 步|第 3 步，首次混用|第 4 步，关联轨迹|最终状态|
|---|---|---|---|---|---|
|[#439242，单工作线程](history/results/439242-replacement-first.json)|重 / 空 / 空|重 / 空 / 重|原 / 空 / 重|原 / 重 / 重|原 / 重 / 重，符合公开来源|
|[#439242，四工作线程](history/results/439242-native.json)|重 / 空 / 空|重 / 空 / 重|原 / 空 / 重|原 / 原 / 重|原 / 原 / 重，轨迹与公开不同|
|[#440062，四工作线程](history/results/440062-native.json)|重 / 空 / 空|重 / 空 / 重|原 / 空 / 重|原 / 重 / 重|原 / 重 / 重，符合公开来源|
|[#445010，四工作线程](history/results/445010-native.json)|原 / 空 / 空|原 / 空 / 原|重 / 空 / 原|重 / 原 / 原|原 / 原 / 原，整批文件最后覆写指标|

同一份档案可以产生不同轨迹关联。#439242 的两个完整试验按相同顺序处理全部七份聚合文件。相关三个文件依次为有效副本（后缀 `_05`，655 次完成）、中间失败副本（`_03`，0 次完成）、无效原件（`_04`，456 次完成）。中间副本工件 9007218124 在[映射阶段](https://github.com/SemiAnalysisAI/InferenceX-app/blob/4097c8c8cc39eee541da2aaeed59434d9638f05a/packages/db/src/etl/benchmark-mapper.ts#L204-L220)被跳过，未引发目标行写入。单工作线程先将有效副本的 832 条 profile 写入，四线程那次先写了无效原件的 633 条。两次主日志都来自有效副本。只有一次符合公开轨迹，故必须保留两次结果。在本机还原目标顺序时，单线程预加载器指定两个文件的相对顺序，实测与四线程自然顺序相同。两次读取每个 ZIP 的字节完全相同。

#440062 的原生目录顺序先是有效的 `_00`，后是无效的 `_08`。先写 1,046 次完成及主日志，再写 842 次完成，关联 1,133 条有效轨迹。两条 GLM 运行的冻结清单均没有 `results_bmk`，不需要整批写入就能复现混用。两个点从未依赖手动改 SQL 或生产补丁来制造最终行。

### 分开处理的三个写入动作

1. **指标以后到者为准。** [8 月 8 日的准备器](https://github.com/SemiAnalysisAI/InferenceX-app/blob/4097c8c8cc39eee541da2aaeed59434d9638f05a/packages/db/src/lib/ci-artifact-preparation.ts#L10-L45)按完整工件名称选择最新上传。换了 runner 后缀的两份逐任务聚合均被保留。入库再次从文件系统枚举目录，[8 月 8 日](https://github.com/SemiAnalysisAI/InferenceX-app/blob/4097c8c8cc39eee541da2aaeed59434d9638f05a/packages/db/src/ingest-ci-run.ts#L394-L451)和 [8 月 19 日](https://github.com/SemiAnalysisAI/InferenceX-app/blob/28e8173332944b4b77869390ee883c4764eb6bf8/packages/db/src/ingest-ci-run.ts#L418-L475)均未在此处对名称排序。下载清单的排列不能证明后续枚举顺序。性能行的 SQL 唯一键不含工件 ID。两个版本分别在[冲突语句](https://github.com/SemiAnalysisAI/InferenceX-app/blob/4097c8c8cc39eee541da2aaeed59434d9638f05a/packages/db/src/etl/benchmark-ingest.ts#L58-L90)和[含配方的冲突语句](https://github.com/SemiAnalysisAI/InferenceX-app/blob/28e8173332944b4b77869390ee883c4764eb6bf8/packages/db/src/etl/benchmark-ingest.ts#L91-L111)中替换核心指标，保留附件外键，并返回相同主键。
2. **主日志以先关联者为准。** 旧程序[按文件后缀定位主日志](https://github.com/SemiAnalysisAI/InferenceX-app/blob/4097c8c8cc39eee541da2aaeed59434d9638f05a/packages/db/src/ingest-ci-run.ts#L539-L563)，随后[只对空外键写入](https://github.com/SemiAnalysisAI/InferenceX-app/blob/4097c8c8cc39eee541da2aaeed59434d9638f05a/packages/db/src/etl/benchmark-ingest.ts#L93-L134)。每个文件原本与自身日志正确配对，但两份文件写到了同一主键。查询观察到第一次关联后，冲突更新前后的日志 ID 和主文本 SHA-256 完全相同。
3. **轨迹取决于谁先锁到尚未关联的行。** 入库[提交 worker 任务](https://github.com/SemiAnalysisAI/InferenceX-app/blob/4097c8c8cc39eee541da2aaeed59434d9638f05a/packages/db/src/ingest-ci-run.ts#L570-L617)，压缩和计算可以和下一份指标写入重叠。持久化再次[锁行检查空外键](https://github.com/SemiAnalysisAI/InferenceX-app/blob/4097c8c8cc39eee541da2aaeed59434d9638f05a/packages/db/src/etl/trace-replay-ingest.ts#L254-L270)，先取得锁且符合条件的任务[设置轨迹外键并补充部分派生指标](https://github.com/SemiAnalysisAI/InferenceX-app/blob/4097c8c8cc39eee541da2aaeed59434d9638f05a/packages/db/src/etl/trace-replay-ingest.ts#L347-L383)。另一任务见已有外键便跳过。这里检查的是外键是否为空，缺少“当前指标是否仍属于本次测量”的条件。具体主键上的 SQL 写入经行锁串行化，仍允许过时任务绑定到已经变更身份的主键。

### #445010 的终态为何看似一致

10 月版本改为[按目录名排序](https://github.com/SemiAnalysisAI/InferenceX-app/blob/b13806f86e03eeb7d5aa436463505c1b60e14c83/packages/db/src/etl/benchmark-artifacts.ts#L40-L62)。两个逐任务文件先后排在第 5、6 位，整批在第 11 位，和[生产日志](production/evidence/october-steps.json)对应。第 5 个文件带来 1 次完成的原件，第 6 个冲突更新为 2,543 次完成。旧日志外键仍在，异步关联的是 289 条原始轨迹。第 11 个文件中，同一槽位的两行[按最后出现的副本合并](https://github.com/SemiAnalysisAI/InferenceX-app/blob/b13806f86e03eeb7d5aa436463505c1b60e14c83/packages/db/src/etl/benchmark-ingest.ts#L62-L87)，随后[写回](https://github.com/SemiAnalysisAI/InferenceX-app/blob/b13806f86e03eeb7d5aa436463505c1b60e14c83/packages/db/src/etl/benchmark-ingest.ts#L121-L142)原件的指标。此时三个来源重新一致，最终测量仍无效。保留两份真实候选并[撤去整批文件](history/controls/445010-original-no-bulk.json)，终态就停在“重试指标、原件轨迹、原件主日志”。两种结果说明，仅检查最终三种来源是否相同，会漏掉中间混用和最终无效这两个问题。

### 对照与复核边界

**控制目录顺序。** 取两次 GLM 运行中目标槽位的全部逐任务候选及对应原始和日志 ZIP，保留合并运行元数据，固定一个工作线程，只交换两份可映射聚合的目录位置。两点均从“原指标、重试轨迹、重试主日志”翻转为“重试指标、原轨迹、原主日志”。这表明首个文件能决定日志，而最后一个可映射文件能决定核心指标。#445010 的两组对照固定其正式代码的字典序，仅改变是否提供整批文件。合计四组完整输入、六组缩小范围的对照。缩小范围会改变并发负载，用来检验代码机制。完整输入的实验使用全部可复核的源运行库存，分别为 28、30、64 个工件，并提供各自合并运行的元数据与工件。实际准备和入库的文件由当时的正式程序选择。

**核对来源的依据。** [SQL 观察器](history/observe.sql)安装在每次新建并按历史提交迁移的 PostgreSQL 17.11 临时库。在每次行写入后保存旧值、新值、事务号、SQL 开头和附件摘要。[来源判定](history/observer.py)解压关联的 profile 与归档逐字节核对，比较主日志 SHA-256 和各候选日志成员。核心指标按完成数、吞吐及 TTFT 中位数识别，[核验程序](history/check.py)再以[真实原件统计量](../agentx-current-replay/pipeline/provenance.json)核对可用的 TTFT、端到端延迟及长度统计，GLM 每组 18 项，Kimi 取消副本 8 项。全部十次试验中，首次可识别的来源不一致均发生于第二次聚合 upsert。本批记录 53 次目标行 SQL 写入。序号表示观察器触发的顺序，事务号可区分同一次提交中的多条语句。在历史代码中，涉及外键的每次写入都会触发观察器。它不会记录只读查询或单纯更新附件表的事务。

**公开吻合的范围。** 公开状态以[上一轮冻结的响应和逐件复核](../agentx-history-correction/seed.md)为依据。本次未用公开响应覆盖本地指标。三个目标均有完整批次试验复现公开的核心指标来源、profile 和主日志。后两项可按解压后的原始字节核对。与公开 API 的全量指标对象比较，#439242 的匹配试验仍有四个差异（两种缓存命中率和两个推测解码字段），#440062 有四个差异（GPU 缓存命中率、KV 池容量和两个推测解码字段），#445010 有三个差异（GPU 缓存命中率和两个推测解码字段）。它们可能涉及后续回填和计算口径。历史 SQL 观察证明一次入库足以造成核心指标与附件混用，无法排除生产后来还有重导入或回填。生产证据和可确证顺序见[生产回执调查](production.md)。

**复现条件。** [运行脚本](history/replay.py)从本地仓库按三个固定 SHA 提取代码，匹配提交指定的 Bun 1.3.14、1.3.14 和 1.4.0。[依赖核验](history/deps.py)比对 DB 包精简锁文件与历史完整锁里的版本和完整性摘要。运行时从 `~/.cache/inferencex-replay/bun-版本号/bun` 或当前 PATH 读取相应版本。默认离线，仅在显式设置 `--online-deps` 时下载 npm 依赖。GitHub 下载和元数据查询从已有 ZIP 和 API 库存重放。使用真实程序完成准备、迁移与入库，不发送通知或缓存刷新。Kimi 的辅助日志单文件上限为 32 MiB，目标日志 ZIP 的全部内容在此限额内，主日志完整摘要与原件吻合。实验机是 macOS，历史 runner 为 Linux。标记 `native` 的试验采用本机实际目录顺序和四个工作线程，这与 16 vCPU runner 的[默认线程数](https://github.com/SemiAnalysisAI/InferenceX-app/blob/4097c8c8cc39eee541da2aaeed59434d9638f05a/packages/db/src/etl/trace-replay-worker-pool.ts#L12-L31)一致。文件系统、机器负载、网络延迟和观察器本身都可改变异步竞速，无法期待每次回放都复现同一线程先完成。单线程实验提供稳定的顺序对照。

在案例目录执行 `python3 -B history/check.py` 可离线检查现有证据。执行 [`bash history/verify.sh 新目录`](history/verify.sh) 可串行重放全部十组并保存新证据。需要 Python 3.11、PostgreSQL 工具、相应 Bun 版本及缓存和上轮归档。新建的数据库限定在回环地址，每次试验从空库开始，退出时关闭。输出每组 SQL 的 JSON、程序 stdout 的 gzip、汇总 JSON 和逐步 CSV。重新执行时应检验写入机制和指纹关系，事务号、异步步骤的相对顺序及具体事件数可能变化。


---

## 上一次有效性补丁还会混用附件吗

**【已证实事实】完整批次首次写入空库，三个槽位都选中有效重试，指标和附件一致。换成非空库，上一次补丁仍会写出混合记录。** 有效性检查作用于新来的候选。数据库按配置、运行和并发等业务键更新记录，没有检查已经挂接的附件来自哪次测量。于是，即使收到有效重试和全部配套附件，旧行的指标会更新，旧附件仍可能留在原位。反过来，在有效记录上补传没有原始汇总的旧聚合，已有的重试附件也会留下。

[31 组串行对照的逐点结果](current/matrix.csv) · [所有性能行 SQL 事件](current/events.csv) · [汇总与同源指标差分](current/summary.json) · [复现脚本](current/verify.sh)

### 同一批工件下的两个版本

旧补丁固定为 `b219002`，增量修复为 `22bb3c0`。分别对 #439242、#440062、#445010 做十项对照，另加 #445010 单独补传整批工件，共 31 组串行试验。每组在新克隆的临时数据库里执行，一组内所有步骤共享同一个库。模拟存量无效记录时先用未加有效性门槛的旧版 `3aa13ad` 写入，再迁移到所测试的版本。其余前置状态按表中指定的版本生成。`A` 代表无效原件，`B` 代表有效重试，三个字母依次表示**指标、请求轨迹、主日志**的来源，`–` 表示没有附件。

|输入与初始条件|上一次补丁的最终来源|增量修复的最终来源|
|---|---|---|
|空库，完整批次|BBB|BBB|
|已有 AAA，再给 B 的全套原件|BAA|AAA，拒绝自动替换|
|已有 AAA，再给全部源批次|BAA|AAA，其他测点仍可写入|
|已有 BBB，只补传 A 的旧逐任务聚合，缺原始判定|ABB|BBB，拒绝改源|
|已有 BBB，再给 A 的全套原件|BBB|BBB，按明确无效拒绝|
|本版本写入 B 后，再给完全相同的 B|BBB|BBB，保留附件 ID|
|从上一次补丁升级，旧库先写 BBB，随后给 B|BBB|BBB，存量行缺来源指纹，拒绝重写|
|先用上一次补丁造成 ABB，再给 B|BBB|ABB，保留旧记录并告警，需要单独纠正|
|先写入 B，模拟链接丢失后重放同一输入|BBB|BBB，重新挂接两项附件|
|上一次补丁只写入 A 的指标，再给 B|BBB|A––，即使没有附件也不自动改源|
|仅 #445010，已有 BBB，补传历史 `results_bmk` #11881350124|ABB|BBB，拒绝改源|

从一致状态出发，旧版本有 **10 组**在最后一次入库期间新产生混用，分别是 3 组原件后补重试、3 组原件后补全批、3 组重试后补原件指标、1 组重试后补整批。新版本 **0 组**造成新的混用。另有 3 组从已有混用状态开始，新增保护会拒绝未经授权改源，保留原有混用。不能将“没有新增”解释成“没有存量”。在两版的完整输入实验中，三个来源运行除目标外分别有 4、6、8 个测点，其配置、指标和附件存在性的摘要一致。这项核对未逐一比较邻点附件的全部字节。

### SQL 事件如何归因

1. [输入选择](current/replay.py)依据[原生候选目录](../agentx-current-replay/pipeline/provenance.json)，从同一源运行取得明确的逐任务聚合 ZIP、原始 ZIP 和日志 ZIP，校验归档 SHA-256。完整批次模式使用全部工件，合并运行的元数据和 changelog 由本地快照提供。“缺原始判定”模式仅移除配套 ZIP，保留聚合字节。全部模式均不修改原件的性能值或有效标记。
2. 新建 PostgreSQL 17.11，用正式迁移、工件准备和入库 CLI，执行原生回执检查。测试写入限制在临时集群，GitHub 下载由离线归档替代。当前版本的串行实验证明顺序调用即可触发问题，使用一个 trace 工作线程，日志单文件上限 32 MiB，目标主日志已核对完整摘要。未执行部署、缓存刷新和功耗发布验证。这一部分检验入库过程。
3. [数据库观察器](history/observe.sql)记录性能表每次行级写入的先后、事务 ID、语句前缀和变化前后的来源。用完成数、每 GPU 吞吐与 TTFT 中位数匹配候选，保存完整指标对象的 SHA-256。对轨迹取存储后的 profile 解压并比对 JSONL 字节，对主日志取数据库主文本 SHA-256 并比对真实 ZIP 成员。三个测点的候选在这些指纹下可区分。序号属于本地观察器，不能作为生产时间戳。
4. 冲突拒绝时，[样例回执](current/fixed/439242-existing-invalid.json)的决定为 `source_conflict`，目标没有产生新的写入事件，`xmin` 和 `ctid` 不变。告警不使整次 CI 失败，其他槽位照常处理。已有明确无效行仍须采用[单独的纠正流程](../agentx-history-correction/report.html)。新 guard 生效前已经混用的记录不自动恢复。

### 两个实际入库进程争用同一行

以 #445010 做[受控并发](current/race.py)。进程一对 B 执行正式入库，在第一次插入时等待本地数据库锁。进程二只给 A 的旧逐任务聚合，并在同一槽位上执行 upsert。确认第二条语句在 PostgreSQL 中确实等待第一条事务，才释放锁。两个进程随后各自按真实代码处理附件。

[旧补丁](current/previous/race.json)最终为 ABB，[新补丁](current/fixed/race.json)为 BBB，第二个写入者收到 `source_conflict`。这说明单靠准备阶段去重不足以约束多个独立进程。此实验人为控制了两个写入者相遇的时机，不能据此推断当年的生产调度。真实串行调用也能混用，因此并发不是产生问题的必要条件。

### 同源重入的另一项限制

相同来源再次写入可以保留两项附件 ID，仍会执行原有的指标 upsert。对三个 B 连续写两次，#439242、#440062、#445010 分别有 34、1、2 个指标字段发生变化，两个版本相同，详见[逐字段差分](current/summary.json)。原因包括覆盖聚合后，已链接的轨迹跳过派生字段重算。三项身份判据和附件来源保持一致。本补丁只保证拒绝跨来源覆盖，不保证同源任意派生指标逐字不变。若需严格幂等，应把派生字段重算作为独立回归处理。

### 单独复现

```bash
bash current/verify.sh
# 一次特定顺序，输出两轮 CLI 回执和 SQL 逐步记录
out=$(mktemp -d)
bash current/run.sh previous --out "$out/old" --point 440062 --scenario late-unknown
bash current/run.sh fixed --out "$out/new" --point 440062 --scenario late-unknown
```

每次命令有自己的临时集群，没有生产连接参数。跨运行比较来源组合、结果、告警、同源差分与邻点不变量。并发中的事件交错、内部事务号和本地主键可能不同。


---

## 现有行再次摄取时怎样避免更换测量来源

**【已证实事实】上次有效性补丁保护了本批候选，仍允许下一批在同一个数据库槽位改写指标。** 原代码的性能 upsert 更新 `metrics`，已有的轨迹与主日志继续引用旧记录。下一步附件任务发现引用非空，会跳过轨迹插入，并保留已挂接的主日志。因此一个输入批次单独看完全正确，写入已有点时仍可能产生混用。无需同时启动两个任务即可复现。**新增补丁在 SQL 冲突行锁内比较来源指纹，只有可确认同源的输入才能更新，只有获准的行 ID 才交给附件任务。** 这项检查防止后续摄取制造新的混用。已存在的混用保留原样，交由[显式纠正流程](../agentx-history-correction/correction.md)处理。

[增量补丁](patches/InferenceX-app.patch)基于上次的本地提交 `b219002268eec783f471365758efb3a05498cda3`，本次独立工作树提交为 `22bb3c0139f816011f32d4cec3c4546b7d615e22`。没有推送或运行生产迁移。本文解释当前修复的保证与边界，历史写入顺序须依据[主报告](README.md)中的生产证据判断。

### 1. 有效性与来源是两个问题

| 问题 | 上次补丁 | 增量补丁 |
|---|---|---|
| 此次候选明确无效吗 | 若聚合或可靠配对的原始汇总明确为 `false`，在选择重试前拒绝。旧字段缺失为未知。 | 保留原规则。 |
| 本批有逐任务副本与同键整批行吗 | 逐任务行占用槽位，整批无法再次写回。 | 保留原规则。 |
| 数据库已经有同键点，新输入来自同一份测量吗 | 自然键相同就可更新性能。键区分配置、并发和配方，不能区分同一槽位的重试来源。 | 在 SQL upsert 内验证指纹，跨来源和无法证明同源的冲突均拒绝。 |
| 同一批里首次出现的多个有效测量怎样处理 | 在已选文件内按原有规则去重。 | 选定行首次写入时与实际附件绑定。该槽位其后仅接受相同指纹。 |

这里的两个未知值也需要分别理解。**`submission_valid=null` 表示未获得测量有效性的布尔判定**，仍可按旧规则初次写入。**`agentx_source_sha256 IS NULL` 表示存量行没有可比对的来源指纹**，不能据此允许冲突更新。即使新测量明确有效，自动覆盖旧记录仍会影响该点已有的附件关联与历史身份。

### 2. 补丁在哪里生效

1. [迁移 030](worktrees/InferenceX-app/packages/db/migrations/030_agentx_source.sql)只新增可空列 `benchmark_results.agentx_source_sha256`。旧行保持 `NULL`，不推断旧点来自哪次重试。部署新摄取代码前需应用迁移，旧写入者也需停用。
2. [来源指纹计算](worktrees/InferenceX-app/packages/db/src/etl/agentx-source.ts#L9-L38)以 `agentx-source-v1` 为版本标记，绑定聚合成员的相对路径与 SHA-256、对象下标、原始汇总相对路径与 SHA-256、实际选择的 profile、服务器指标 CSV/JSON、主日志和其他待存日志文件。每个附件使用路径与未截断的原始字节摘要，缺失也进入指纹。文件按约 1 MiB 的块顺序读取，避免一次载入全部日志。绝对解压目录不参与计算，因此重新解压相同工件仍能得到同一指纹。[调用点](worktrees/InferenceX-app/packages/db/src/ingest-ci-run.ts#L714-L762)先解析实际输入，随后的写入任务复用同一套路径。GCS 等不提供指纹的入口首次插入仍允许，遇到冲突不能覆盖已有 AgentX 行。
3. [原子检查](worktrees/InferenceX-app/packages/db/src/etl/benchmark-ingest.ts#L93-L162)在同一条 `INSERT … ON CONFLICT … DO UPDATE … WHERE` 中完成。对于 `agentic_traces`，要求输入指纹是 64 位小写十六进制，且与已存值相等。已有值为空时 SQL 相等条件不成立。竞争的写入者需等待同一冲突行锁，取得锁后对照已生效的来源。失败的候选不更新行，也不会出现在 `RETURNING` 的 ID 列表中。其余基准类型沿用原 upsert。
4. [摄取回执](worktrees/InferenceX-app/packages/db/src/ingest-ci-run.ts#L751-L815)按自然键区分已获准行与拒绝行。拒绝行的 `decision=source_conflict`，附尝试写入的指纹与警告，计为 skipped，其他键可继续。拒绝行不进入本次功耗发布清单和可用性记录，也不把 ID 传给 GPU、[服务器日志](worktrees/InferenceX-app/packages/db/src/ingest-ci-run.ts#L884-L903)或[轨迹](worktrees/InferenceX-app/packages/db/src/ingest-ci-run.ts#L908-L977)写入任务。冲突警告本身不要求整个 CLI 失败，操作方应读取逐行回执。单纯检查退出码不足以确认某一测量已写入。

| 输入与数据库状态 | 预期结果 |
|---|---|
| 新槽位，输入合格 | 正常插入，记录所用附件集合的来源指纹。 |
| 已有槽位，指纹相同 | 允许原有 upsert，允许完成之前中断的同一套附件写入。不会把重复执行等同于整个指标 JSON 逐字不变。 |
| 已有槽位，下一次只带整批文件 | 聚合路径与逐任务路径不同，拒绝覆盖逐任务测量。 |
| 已有槽位，相同聚合和指标但 profile 或主日志改变 | 指纹改变，拒绝更新。比较几个性能指标无法获得这一保证。 |
| 已有槽位，原先缺失的附件后来出现在输入里 | 输入集合改变，保守拒绝。需确认来源后显式纠正。若附件本来就在输入集合中、仅前次 SQL 附件写入中断，则可同源重跑。 |
| 已有槽位，旧行没有指纹 | 拒绝覆盖，保留现状。旧行已经混用时不会自动修复。 |
| 第一次写入尚未挂接日志或轨迹，另一份来源到达 | 首次性能插入已持有来源，拒绝第二份来源；第一个任务仍可完成自身附件挂接。 |

### 3. 验证与复现

运行 [fix/test.sh](fix/test.sh) 会从公开提交 [`3aa13ade`](https://github.com/SemiAnalysisAI/InferenceX-app/commit/3aa13aded9b8636c8c1ef3594f8a75303415ee7f)重建干净工作区，先应用[上次有效性补丁](../agentx-validity-fix/patches/InferenceX-app.patch)，再应用本次增量。只安装 DB 工作区依赖，使用 Bun 1.4.4 和仓库锁文件。默认离线，首次安装可用 `ONLINE_INSTALL=1`。PGlite 执行真实 SQL，不依赖外部数据库。

```sh
bash fix/test.sh
```

- [最初的 SQL 红灯](fix/red-sql.log)显示 6 条失败，包含已有行遇到不同来源、单侧或双侧指纹未知、附件尚未完成时第二写入者取到 ID，以及同批中有一个冲突时的隔离。相同来源仍可重入。[修复后 SQL 文件](fix/green-sql.log)中 11 项全通过。
- [指纹与 CLI 红灯](fix/red-source.log)覆盖相同指标但附件不同、同名文件内容变化、缺失与存在、解压目录变化、对象下标和写入回执。[修复后两文件](fix/green-source.log)中 15 项全通过。在干净工作区，按工作区声明的 ESNext、DOM、DOM.Iterable 对 DB 执行 TypeScript 6.0.3 检查通过，原生 DB 套件 **1,873/1,873 通过，141 个文件、9,832 条断言**，见[执行记录](fix/native-tests.txt)。站点 Cypress 不在本次 DB 验证范围。
- 三个真实点的两段写入和竞争测试由[独立 PostgreSQL 重放](current/run.sh)执行。其结果可判定本地能否按某个顺序混用，不能补足已经过期的生产日志，也不能证明线上必然采用该写入顺序。

### 4. 代价与边界

**指纹证明输入集合一致。** 它依赖私有解压目录在摄取期间保持不变，以及上游把正确的文件放进对应目录。首次导入的工件若已经装错附件，指纹只会记下实际选择的组合。它不验证生产者签名，也无法证明工件内部一定来自同一作业。此处范围是聚合性能、所用原始摘要、profile 与服务器日志，不为独立 GPU 遥测提供全量来源证明。

**使用严格的字节一致性。** 整份聚合成员的空白、文件路径、相邻行或辅助日志变化都可能导致拒绝。多行文件中一行被修改，其他行的文件摘要也会变化。额外读取字节的成本与工件大小成正比。同一来源重入时，原 upsert 仍会按照本次映射重建指标，已挂接的轨迹不会重跑[派生指标合并](worktrees/InferenceX-app/packages/db/src/etl/trace-replay-ingest.ts#L412-L436)。因此保住来源不意味着所有派生字段值原封不动。

**保护范围是使用共享 upsert 的摄取路径。** 独立 SQL 回填、跨库同步和升级前的旧程序不执行这个条件。此次未增加全表触发器或修改这些管理工具。历史混用的处理应先区分性能与附件各自的来源，核对逐点回执，再按经验证的独立事务撤下或替换。切勿根据最高 attempt 给旧行批量填指纹。
