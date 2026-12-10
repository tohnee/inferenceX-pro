# #445010 的失败副本怎样被成功重试替换

**【已证实事实】对同一批历史 ZIP，PR #1374 的父提交写入首次失败的 1 个成功请求和零吞吐。合并提交与本次固定的默认分支均写入成功重试的 2,543 个请求和 11,984.78628 token/s/GPU。** [默认分支于 2026-12-05 核对](versions.json)。本次使用三版 App 自己的准备脚本、摄取脚本、SQL 迁移和查询函数，在独立 PostgreSQL 数据库里重放。交换两份原始汇总的 `submission_valid` 后，各版本的选择均保持原状。只交换两份单点聚合的上传时间，两个修复版本都会改选带 `false` 的失败副本。**从当前结果读到成功重试，可以证明副本选择已修正。它不能证明 App 检查过原始有效性。**

[12 个实验的逐项结果](retry/matrix.json) · [65 份输入的元数据、下载地址与摘要](retry/inventory.json) · [离线核验脚本](retry/verify.py) · [完整重放脚本](retry/replay.py) · [当年的生产发布证据](../agentx-validity-history/publication.md)

## 1. 真实候选行与历史生产事件

对象是 Kimi K3、MI355X、vLLM、TP8/DCP8、MTP、DRAM KV offload、并发 24。两份单点的配方指纹相同，均为 `44a49a20b029e398ab8b1830347e6cb2fa428b8517abcc6b6de0fa449c9f91f2`。作业、工件和整批文件可以在[源运行 38451594384](https://github.com/SemiAnalysisAI/InferenceX/actions/runs/38451594384)及[归档作业记录](../agentx-validity-history/publication/445010/jobs.json)中对应起来。下表时间为 UTC。

| 身份 | 首次失败 A | 成功重试 B |
|---|---|---|
| 作业 attempt、结论 | 1，failure | 2，success |
| 原始汇总 ZIP | [11868038479](retry/archives/11868038479.zip) | [11874120780](retry/archives/11874120780.zip) |
| 单点 bmk ZIP | [11868197219](retry/archives/11868197219.zip) | [11874035970](retry/archives/11874035970.zip) |
| 单点 bmk 创建时间 | 2026-10-14 03:39:06 | 2026-10-14 06:09:31 |
| 同后缀 server log ZIP | [11867973552](retry/archives/11867973552.zip) | [11873796531](retry/archives/11873796531.zip) |
| 原始判定 | false，`run_cancelled` | true |
| 成功请求 | 1，另有 23 个错误 | 2,543 |
| TTFT 中位数，秒 | 0.86684 | 1.05938 |
| 端到端时延中位数，秒 | 0.86684 | 4.56505 |
| 总吞吐，token/s/GPU | 0 | 11,984.78628 |
| 输出吞吐，token/s/GPU | 0 | 86.08797 |

源运行最后在 attempt 3 完成，[三次整批上传](retry/inventory.json)同名 `results_bmk`，ID 依次为 11870215839、11873568188、[11881350124](retry/archives/11881350124.zip)。最后一批共 10 行，覆盖 9 个点。将其中 C24 的两行 JSON 与两份单点分别做结构相等比较，顺序恰为 **B → A**。两份单点均未写入 `run_attempt` 或 `submission_valid`。SQL 记录的 attempt 3 描述整次源运行，不能用它判定 C24 来自第三次测量。

2026-10-15，[合并运行 38788276037](https://github.com/SemiAnalysisAI/InferenceX/actions/runs/38788276037)复用源运行，并提供[变更日志工件](retry/archives/11998778167.zip)。[正式 App 作业](https://github.com/SemiAnalysisAI/InferenceX-app/actions/runs/38788334369/job/116606047684)使用 `b13806f86e03eeb7d5aa436463505c1b60e14c83`，生产日志中的点 ID 为 445010，[公开点的存档](../agentx-validity-history/publication/445010/point.json)对应 A。[PR #1374](https://github.com/SemiAnalysisAI/InferenceX-app/pull/1374)于次日 19:40:47 UTC 合入。本次对比它的直接父提交与合入提交，隔离补丁影响。父提交与当年生产部署的 SHA 各自独立，后者的 SQL 顺序实验和回执保存在[上次研究](../agentx-validity-history/publication.md)。

## 2. 输入不变时，哪一步改变了结果

| App 版本 | 准备完后保留的 C24 单点 | 对整批文件的处理 | SQL 实存与两种查询 |
|---|---|---|---|
| PR 父提交 [ef4bdb4b](https://github.com/SemiAnalysisAI/InferenceX-app/commit/ef4bdb4bba7b0466656c66e29e537f6024706912) | A、B 都保留 | 先写 A，再写 B，随后写整批 B → A，同键取最后一行 | [A，零吞吐](retry/results/before_archive.query.json) |
| PR 合入 [fbc880f9](https://github.com/SemiAnalysisAI/InferenceX-app/commit/fbc880f90133b647428f3883b2ad388b87ada455) | B，移除 A 的三份同后缀目录 | 10 行均已有单点覆盖，全部跳过 | [B，11,984.78628](retry/results/after_archive.query.json) |
| 默认分支 [3aa13ade](https://github.com/SemiAnalysisAI/InferenceX-app/commit/3aa13aded9b8636c8c1ef3594f8a75303415ee7f) | B，移除 A 的三份同后缀目录 | 同上 | [B，11,984.78628](retry/results/latest_archive.query.json) |

1. **文件名去重先发生。** [父提交的下载计划](https://github.com/SemiAnalysisAI/InferenceX-app/blob/ef4bdb4bba7b0466656c66e29e537f6024706912/packages/db/src/lib/ci-artifact-preparation.ts#L20-L49)按相同名称保留创建时间较晚的工件。三个 `results_bmk` 因此只保留最后一个，A 和 B 的哈希后缀不同，两份都被下载。父提交和合入版的准备日志选出 64 份源上传中的 56 份，加一份合并变更日志。最新版本[过滤无同后缀配对 bmk 的服务器日志](https://github.com/SemiAnalysisAI/InferenceX-app/blob/3aa13aded9b8636c8c1ef3594f8a75303415ee7f/packages/db/src/lib/ci-artifact-preparation.ts#L7-L18)后选出 52 份，两份 C24 都有配对文件。[旧摄取循环](https://github.com/SemiAnalysisAI/InferenceX-app/blob/ef4bdb4bba7b0466656c66e29e537f6024706912/packages/db/src/ingest-ci-run.ts#L567-L605)按文件顺序映射，[SQL 批内去重](https://github.com/SemiAnalysisAI/InferenceX-app/blob/ef4bdb4bba7b0466656c66e29e537f6024706912/packages/db/src/etl/benchmark-ingest.ts#L64-L85)保留最后一行，[冲突更新](https://github.com/SemiAnalysisAI/InferenceX-app/blob/ef4bdb4bba7b0466656c66e29e537f6024706912/packages/db/src/etl/benchmark-ingest.ts#L120-L143)写回指标。[父提交日志](retry/results/before_archive.txt)可见文件 5/11、6/11、11/11 依次为 A、B、整批，共 9 个新增、10 次重复更新计数。
2. **补丁引入按测点去重。** [准备脚本](https://github.com/SemiAnalysisAI/InferenceX-app/blob/fbc880f90133b647428f3883b2ad388b87ada455/packages/db/src/prepare-ci-artifacts.ts#L149-L162)解压后调用 `dropSupersededJobCopies`。[测点键](https://github.com/SemiAnalysisAI/InferenceX-app/blob/fbc880f90133b647428f3883b2ad388b87ada455/packages/db/src/etl/retry-copies.ts#L59-L85)包括配置、类型、ISL、OSL、并发、offload 模式及配方指纹。[排序](https://github.com/SemiAnalysisAI/InferenceX-app/blob/fbc880f90133b647428f3883b2ad388b87ada455/packages/db/src/etl/retry-copies.ts#L101-L139)优先比较双方都有且不同的整数 attempt，否则依次比较 bmk 上传时间、工件 ID。本例双方都缺少 attempt，上传时间决定结果。胜者 B 的时间更晚，[删除](https://github.com/SemiAnalysisAI/InferenceX-app/blob/fbc880f90133b647428f3883b2ad388b87ada455/packages/db/src/etl/retry-copies.ts#L151-L207)发生在 App 临时解压目录，A 的原始包、单点 bmk 和服务器日志目录一起移除，归档保留。[最新排序函数](https://github.com/SemiAnalysisAI/InferenceX-app/blob/3aa13aded9b8636c8c1ef3594f8a75303415ee7f/packages/db/src/etl/retry-copies.ts#L37-L110)沿用这些比较条件。
3. **整批文件无法再覆盖选出的单点。** [合入后的摄取](https://github.com/SemiAnalysisAI/InferenceX-app/blob/fbc880f90133b647428f3883b2ad388b87ada455/packages/db/src/ingest-ci-run.ts#L580-L633)先收集单点键，遇到整批里对应的行即跳过。最新版本同样在[映射后逐行检查](https://github.com/SemiAnalysisAI/InferenceX-app/blob/3aa13aded9b8636c8c1ef3594f8a75303415ee7f/packages/db/src/ingest-ci-run.ts#L541-L598)。[合入日志](retry/results/after_archive.txt)与[最新日志](retry/results/latest_archive.txt)都显示移除了旧副本的三个目录，跳过 10 行，9 个新增，0 次重复更新。最终的 C24 行恰好一条。
4. **不同回执回答不同问题。** 最新的[数据库写入回执](retry/results/latest_archive.receipt.json)无错误，[摄取报告](retry/results/latest_archive.report.json)统计 9 个新增。[功耗发布清单](retry/results/latest_archive.power.json)中的来源路径和 JSON 成员 SHA-256 指向 B。值得注意的是，[父提交功耗清单](retry/results/before_archive.power.json)也指向 B，而其[同轮实存性能数据](retry/results/before_archive.query.json)来自 A。原因是[功耗清单有自己的更新条件](https://github.com/SemiAnalysisAI/InferenceX-app/blob/ef4bdb4bba7b0466656c66e29e537f6024706912/packages/db/src/ingest-ci-run.ts#L688-L705)。验证性能数据必须读回数据库并比对请求数、时延和吞吐。清单里的路径本身不足以鉴定最终性能行。

## 3. 两组干预把“较新”和“有效”分开

下面每格都是独立的数据库实验。三列使用同一份上传目录和各自版本的原生代码。A、B 始终指上一节定义的两份测量。表中括号仅表示所选行对应的原始标记，SQL 性能指标对象中没有保存该字段。

| 对照及原始标记 A / B | 父提交 | 合入提交 | 默认分支 |
|---|---|---|---|
| `archive`，原始数据 false / true | A（false） | B（true） | B（true） |
| `invert_flags`，仅交换两个原始标记 true / false | A（true） | B（false） | B（false） |
| `missing_flag`，仅删除 B 的标记 false / 缺失 | A（false） | B（缺失） | B（缺失） |
| `invert_times`，仅交换两个 bmk 的 `created_at`，标记仍为 false / true | A（false） | A（false） | A（false） |

翻转标记与删除字段只改临时 ZIP 中 `aiperf_artifacts/profile_export_aiperf.json` 的对应键，保留原因、请求数、逐请求记录、bmk、整批和上传时间，再重算临时 ZIP 大小及摘要。此处特意保留与新标记可能矛盾的原因，以隔离单个变量。交换时间只改下载目录中的两条元数据，全部 ZIP 与上传原件逐字节相同。干预属于**反事实**，不能计为新的真实发布事件。这里从 App 接收已有工件开始重放，harness 重判与重新聚合见[上游实验](upstream.md)。

对每个版本逐一比较原始、翻转和缺失实验导出的 SQL 实存行及两份查询行，整份结构化结果在组内相等。在[最新的时间交换实验](retry/results/latest_invert_times.query.json)中，A 的原始汇总仍标为 `false`，数值也仍然只有 1 个成功请求。它通过当前 App 的[已知失败与零成功检查](https://github.com/SemiAnalysisAI/InferenceX-app/blob/3aa13aded9b8636c8c1ef3594f8a75303415ee7f/packages/db/src/etl/benchmark-mapper.ts#L160-L202)，成功入库并被两种查询返回。相应地，[仅翻转标记](retry/results/latest_invert_flags.query.json)时，当前 App 选择标记已变为 `false` 的 B。这两组干预分别说明上传时间能改变选择，单独改变标记无法改变这里的选择。图表还会根据指标、时间与其他候选点做筛选，详见[前沿实验](frontier.md)。

## 4. 复现与适用边界

在本案例根目录执行以下命令。第一条只用 Python 标准库，逐份检查 65 个 ZIP 的大小和 SHA-256、整批行的内容及顺序、12 个实验的去重记录、数据库和两种查询中的请求数与 4 项指标，并核验保存的回执。其余命令创建临时 PostgreSQL 实例重跑，再核对同样的断言。重跑需 Python 3.11、Git、Bun 1.3.14、PostgreSQL 17.11 命令行工具、`unzip` 和 `tar`，本地 `InferenceX-app` 必须具备表列三个提交。推荐保留至少 8 GiB 临时磁盘空间。

```sh
python3 retry/verify.py
out=$(mktemp -d)
python3 retry/replay.py --out "$out"
python3 retry/verify.py --results "$out"
```

- [原始输入](retry/inventory.json)来自 GitHub 运行和工件 API，保留源运行 64 份和合并运行 1 份，总共 183,896,278 字节。ZIP 可从 GitHub 或公开 GCS 备份恢复，与 GitHub 元数据的 SHA-256 比较。[下载脚本](retry/acquire.py)需 `requests` 和 `gh`，在本地档案已完整时无需联网。仓库可见性按该公开仓库设置，运行元数据保留了摄取所用字段。
- 每次从指定提交以 `git archive` 导出 `packages/db` 和 `packages/constants`，以[固定依赖](retry/lock/latest/package.json)在临时目录安装必要运行时，执行对应版本的 `migrate.ts --yes`、`prepare-ci-artifacts.ts`、`ingest-ci-run.ts`，不修改这三个入口或其业务依赖源码。依赖直接版本对齐各提交的锁文件，精简依赖树另有 Bun 锁文件。默认只用本机包缓存，首次安装可加 `--online-install`。加 `--versions latest --scenarios archive` 可只跑一格。
- [gh 适配器](retry/gh.py)和 [fetch 适配器](retry/fixture-fetch.ts)提供冻结的目录、运行信息和原始字节。App 决定下载哪些包、怎样去重、怎样映射和写入。没有手工选择最终输入行。每格数据库从空库开始，[查询驱动](retry/query.ts)直接读取数据库，并调用该版本的 [`getLatestBenchmarks`](https://github.com/SemiAnalysisAI/InferenceX-app/blob/3aa13aded9b8636c8c1ef3594f8a75303415ee7f/packages/db/src/queries/benchmarks.ts#L373-L402)，分别不设日期和设为 2026-10-15。各格整个运行均有 9 个性能点，C24 恰好一行。查询结果只覆盖该运行，本地自增 ID 不等于生产 ID 445010。
- 为控制资源，重放用单个 trace 工作线程，设置 `INGEST_REQUIRE_POWER=false`，未要求额外的功耗门槛。三版本共 12 个实验均使用 App 的[服务器日志存储上限](https://github.com/SemiAnalysisAI/InferenceX-app/blob/3aa13aded9b8636c8c1ef3594f8a75303415ee7f/packages/db/src/etl/server-log-limits.ts#L1-L19) 65,536 字节。该设置作用于临时数据库中的辅助日志文本，完整原件、两份 bmk 和原始有效性标记不受影响。父提交和合入提交额外用默认 128 MiB 跑过[父基线](retry/default-cap/before_archive.query.json)与[合入基线](retry/default-cap/after_archive.query.json)，请求数与 4 项性能指标完全吻合。若要按默认 128 MiB 上限重跑，可在命令前增加 `SERVER_LOG_MAX_FILE_BYTES=134217728`。最新版本使用默认上限时内存换页严重，未完成该额外基线。最新版本[从截断后的日志提取 KV 池大小](https://github.com/SemiAnalysisAI/InferenceX-app/blob/3aa13aded9b8636c8c1ef3594f8a75303415ee7f/packages/db/src/etl/benchmark-ingest.ts#L163-L188)，这里没有将该辅助指标列为验证对象。
- **证据边界。** 本地回执证明固定版本摄取了这些行。运行分发、合并授权、上游测量、生产历史库自动回填、部署后的缓存和线上图表未在本实验中重演。任何单点落入当前数据库仍取决于它能否被映射、是否被显式覆盖或清除、以及其他独立门槛。这里的已证结论适用于指定工件与三个提交。

**务实建议。** 审计重试时同时保留测量 attempt、原始汇总摘要、所选单点 bmk 摘要和 SQL 实存值。若希望发布资格取决于原始判定，需要把该判定及原因传入聚合行，定义缺失时的策略，并把“较新但无效”和“已有有效重试”两类冲突加入测试。历史回填应先核对数据写入回执和公开查询，明确哪些既有点需要处理。
