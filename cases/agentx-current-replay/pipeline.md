# 从合并派发到 PostgreSQL 读取

## 同一批工件在三种重放中回答三个问题

【已证实事实】最新 App 的正式摄取代码能把七个原始无效测量分别写入临时 PostgreSQL。在同时提供重试副本的完整批次中，最终留下四个历史无效测量，另外三个位置由新副本占据。**对同一工件只改标记，三种重放均未观察到任何测点的去留、入库指标或查询结果改变。** 比较的是原测量身份和整行读数，单看同一配置有一个点容易误判。

|输入范围|每点的三个输入|实际执行|观察|
|---|---|---|---|
|原测量单独入库|原始 raw、同后缀 bmk、现有配套 server log 与合并 changelog，raw 中仅变更 `metadata.submission_valid`|7 × 3|每态 7/7 原测量保留，见[查询行](pipeline/database.json)|
|以当前代码重新聚合|同组 raw 三态分别经 InferenceX 生成新 bmk，再进入同一 App 流程|7 × 3|每态 7/7 原测量保留，见[查询行](pipeline/regenerated.json)|
|完整运行重放|每次恢复一个含所有尝试的原始源运行及合并工件，只改目标 raw 的标记，同批其他点不变|7 × 3|每态 4/7 原测量保留，3/7 被替代，见[全部同批行](pipeline/selectedRuns.json)|
|其他校验对照|#439301 的三种标记分别叠加同一项独立条件|3 × 3|每态均可复现拦截，见下表|

**身份与变量控制。** 按上次核定的[点与配套工件清单](../agentx-validity-history/matching/siblings/manifest.json)选择基准。保留 `false` 使用原 ZIP，另外两态在摘要 JSON 上替换单个字面量或删除键值对，解压后其他成员字节不变。原始无效原因、取消状态、请求数、测量时间均不动。对每组输入移除目标字段后计算规范化 JSON 的 SHA-256，三态哈希相等，保留字段时三个摘要哈希互异。重打包的 ZIP 压缩字节和大小可能变化，目录的 size 和 digest 同步变更，工件 ID、名称、上传时间和尝试保持原样。故意制造的 `true` + 无效原因组合用于隔离布尔字段，不将它视为合格测量。

每次独立建库，使用同一个迁移完毕的空模板。身份按来源运行及模型、硬件、框架、精度、并发、推测解码、TP 和卸载方式定位，再用 TTFT 与端到端时延各四个分位、吞吐和成功数等判定原测量是否仍在。另用原始摘要与同后缀聚合对所选副本做[独立归属核验](pipeline/provenance.json)。所有实验均将历史点 ID 作为索引标签，数据库主键由本地 PostgreSQL 生成。完整批次没有对应历史测量时，结果表中的数值属于该配置的新副本。

[72 份逐次记录](pipeline/trials.json)含试验类型、原件和对照哈希、工件准备结果、各 CLI 退出码、写入错误/告警数、SQL 存储数、历史查询和最新查询。所有 63 次主试验的准备、入库、覆盖修正、数据库校验、写入回执检查和本地 PowerX 核对均返回 0。每种主试验中，每点三态读回的完整行相同，包括其指标字典。整批模式进一步核对同运行全部返回行三态相同。试验库内的 latest 仅含本批测量，线上当前曲线的竞争范围见[前沿实验](frontier.md)。

## 合并前先选来源运行

读取[五个 PR 的真实复用指令](pipeline/prs.json)，使用当前 [命令解析](https://github.com/SemiAnalysisAI/InferenceX/blob/86b4838bee9107d22b839914aee3bf01a3b823d7/inferencex-e2e/infx/workflows/reuse.py#L82-L102)、[运行校验](https://github.com/SemiAnalysisAI/InferenceX/blob/86b4838bee9107d22b839914aee3bf01a3b823d7/inferencex-e2e/infx/workflows/reuse.py#L143-L211)及[来源选择](https://github.com/SemiAnalysisAI/InferenceX/blob/86b4838bee9107d22b839914aee3bf01a3b823d7/inferencex-e2e/infx/workflows/reuse.py#L213-L261)。当命令已获维护者授权，明确指定运行号时允许已结束的 success、failure 或 cancelled，仍会校验事件、工作流、SHA、标签和[可用结果工件的名称](https://github.com/SemiAnalysisAI/InferenceX/blob/86b4838bee9107d22b839914aee3bf01a3b823d7/inferencex-e2e/infx/workflows/sweep_runs.py#L146-L172)。没有指定运行号时从 PR 提交对应的成功运行中选择。此处只读工件目录，无需读取原始摘要。

|PR|旧命令|归档目录上的现行选择|目标点|
|---|---|---|---|
|#2448|`/reuse-sweep-run`|31141585420，success|439242|
|#2528|`/reuse-sweep-run 31229823255`|31229823255，failure|439301|
|#2487|`/reuse-sweep-run 31558297538`|31558297538，success|439555、439560、439567|
|#2576|`/reuse-sweep-run`|31765309673，success|440062|
|#3951|`/reuse-sweep-run 38451594384`|38451594384，success|445010|

[重放脚本](pipeline/reuse_probe.py)直接运行现行解析与来源选择函数，从工作流取出[真实派发脚本](https://github.com/SemiAnalysisAI/InferenceX/blob/86b4838bee9107d22b839914aee3bf01a3b823d7/.github/workflows/merge-ingest.yml#L121-L144)，以本地函数捕获载荷。五次均选中原运行并生成 `ingest-agentic-results`、`database-target=production`，未发送事件。若移除可用工件或加 `agentx-fast` 标签，五次均失败。若要求来源运行本身成功，#439301 所在运行被拒。该 PR 的[真实命令](https://github.com/SemiAnalysisAI/InferenceX/pull/2528)明确指定了失败运行，因此可通过现行复用检查。详见[逐 PR 选取结果与调用记录](pipeline/reuse.json)。

**两种可得性。** 使用原目录能重放五批。直接采用采证日的[GitHub 在线工件清单](pipeline/reuse-inputs.json)，四个 8 月源运行均无可复用工件，仅 10 月运行可选。归档保留当时的输入，使这两种条件可分别测试。实验从“已授权、已合并且计划含 AgentX”开始，不重建仓库管理员权限、分支保护、所有 PR 检查或旧配置在今天能否重新触发 GPU 作业。未指定运行号的来源选择参考可查的 PR 提交和合并前创建的分支运行，标签和运行元数据取自可用记录，无法恢复历史上每一次 GitHub 状态变化。

## 为什么改标记没有改变入库

1. [AgentX 的聚合和原始工件上传](https://github.com/SemiAnalysisAI/InferenceX/blob/86b4838bee9107d22b839914aee3bf01a3b823d7/.github/workflows/benchmark-tmpl.yml#L413-L430)使用 `always()`。上游评分失败仍可能写出 bmk 结果，独立测量失败的作用见[上游实验](upstream.md)。
2. [正式 App 工作流](https://github.com/SemiAnalysisAI/InferenceX-app/blob/3aa13aded9b8636c8c1ef3594f8a75303415ee7f/.github/workflows/ingest-results.yml#L279-L322)先检查迁移，准备源运行和合并运行的工件，再入库并应用覆盖修正。实际运行的[准备 CLI](https://github.com/SemiAnalysisAI/InferenceX-app/blob/3aa13aded9b8636c8c1ef3594f8a75303415ee7f/packages/db/src/prepare-ci-artifacts.ts#L130-L199)先按[名称和时间](https://github.com/SemiAnalysisAI/InferenceX-app/blob/3aa13aded9b8636c8c1ef3594f8a75303415ee7f/packages/db/src/lib/ci-artifact-preparation.ts#L24-L60)建立目录，再按[配置、并发、配方指纹等](https://github.com/SemiAnalysisAI/InferenceX-app/blob/3aa13aded9b8636c8c1ef3594f8a75303415ee7f/packages/db/src/etl/retry-copies.ts#L31-L45)识别重复，按[可比较的尝试号、时间、ID](https://github.com/SemiAnalysisAI/InferenceX-app/blob/3aa13aded9b8636c8c1ef3594f8a75303415ee7f/packages/db/src/etl/retry-copies.ts#L68-L109)选择副本。这里没有比较布尔标记。
3. [基准文件读取](https://github.com/SemiAnalysisAI/InferenceX-app/blob/3aa13aded9b8636c8c1ef3594f8a75303415ee7f/packages/db/src/etl/benchmark-artifacts.ts#L8-L45)枚举 `bmk_*`、`results_*` 中的 JSON。原始 `agentic_*` 用于关联轨迹等资料。当前 InferenceX 聚合未向 bmk 传递 `metadata.submission_valid`，[App 映射](https://github.com/SemiAnalysisAI/InferenceX-app/blob/3aa13aded9b8636c8c1ef3594f8a75303415ee7f/packages/db/src/etl/benchmark-mapper.ts#L152-L202)检查其他失败条件。[逐文件编排](https://github.com/SemiAnalysisAI/InferenceX-app/blob/3aa13aded9b8636c8c1ef3594f8a75303415ee7f/packages/db/src/ingest-ci-run.ts#L545-L585)跳过已由单点包覆盖的整批行，合格行[写入数据库](https://github.com/SemiAnalysisAI/InferenceX-app/blob/3aa13aded9b8636c8c1ef3594f8a75303415ee7f/packages/db/src/ingest-ci-run.ts#L701-L722)。实验已执行[按运行及历史读取](https://github.com/SemiAnalysisAI/InferenceX-app/blob/3aa13aded9b8636c8c1ef3594f8a75303415ee7f/packages/db/src/queries/benchmarks.ts#L464-L493)和[最新曲线查询](https://github.com/SemiAnalysisAI/InferenceX-app/blob/3aa13aded9b8636c8c1ef3594f8a75303415ee7f/packages/db/src/queries/benchmarks.ts#L373-L411)。
4. [后置检查](https://github.com/SemiAnalysisAI/InferenceX-app/blob/3aa13aded9b8636c8c1ef3594f8a75303415ee7f/.github/workflows/ingest-results.yml#L323-L364)核对 PowerX、数据库和写入日志。[反馈](https://github.com/SemiAnalysisAI/InferenceX-app/blob/3aa13aded9b8636c8c1ef3594f8a75303415ee7f/.github/workflows/ingest-results.yml#L417-L451)报告作业状态。在本地实验，原始标记没有单独改变这些阶段的结果。云缓存和回调未触发。

|独立条件，以 #439301 为基准|三态结果|拦截发生的位置|
|---|---|---|
|原工件，仅改标记|均写入 1 行|无|
|聚合增加 `benchmark_outcome.status=failed`|均写入 0 行|映射器跳过，摄取 CLI 仍成功|
|聚合 `num_requests_successful=0`，保持数值总请求数|均写入 0 行|映射器跳过，摄取 CLI 仍成功|
|设置 `INGEST_REQUIRE_POWER=true`，原批次无必需的清单|均写入 0 行|[准备阶段](https://github.com/SemiAnalysisAI/InferenceX-app/blob/3aa13aded9b8636c8c1ef3594f8a75303415ee7f/packages/db/src/etl/required-power-publication.ts#L243-L263)退出 1，尚未进入摄取|

上述三项是主动设置的对照。默认合并派发未强制设置 `require-power`。没有据此推断任意失败工件都能入库。`#445010` 的 1 次成功请求恰好通过“零成功”检查，旧原件在单独摄取时仍产生零吞吐。

## 临时环境与复现边界

使用三仓[固定提交](versions.json)，App 版本锁定 Bun 1.4.4，PostgreSQL 17.11，以正式迁移脚本应用 29 份迁移。归档五个源运行加五个合并运行的 209 份真实 ZIP，8 月 144 份来自 [GCS](pipeline/inventory.json)，10 月 65 份见[重试工件目录](retry/inventory.json)。全部逐包比对原目录的 SHA-256。重放时，GitHub CLI 与 HTTP 传输返回本地归档，App 的准备、映射、摄取、覆盖、写入回执和查询代码未经修改。临时数据库只监听回环地址，试验以独立连接写入，退出时清理。没有修改线上数据。

在 16 GB 内存机器上，回放将并发读取轨迹的工作线程限制为 1 或 4 个，线上工作流请求 8 个。#445010 完整运行另设 `SERVER_LOG_MAX_FILE_BYTES=65536`，限制存储的辅助文本日志，原始工件和聚合保持完整，可能影响辅助日志派生信息。PowerX 核验的基准 API 读取用本地正式按运行查询结果作为响应，GPU 遥测 API 没有外部服务，显式返回 503。其 CLI 退出码不能证明遥测可用。图表 GET 的实际处理器另行运行。未连接生产数据库、Vercel、Slack 或回调服务，不将本地写入记录称为新生产回执。

```bash
# 在案例目录执行，默认离线。输出目录使用绝对路径。
python3 pipeline/reuse_probe.py | diff -u pipeline/reuse.json -
out=$(mktemp -d)
bash pipeline/run.sh --out "$out"
python3 pipeline/check.py "$out"
# 快速重放一个完整运行的三态
bash pipeline/run.sh --out "$out/one" --mode selected --point 440062
```

完整模式耗时取决于解压和轨迹解析，最大单次解压数 GB，建议预留 15 GB 临时空间。`pipeline/run.sh` 需要 Git、Bun 1.4.4、PostgreSQL 17 的命令行、jq、unzip、Python 3.11。若本地缺少 Bun 依赖缓存，设置 `OFFLINE=0` 安装锁定依赖。复核归档不需要 gh 登录或外部数据库凭据。获取输入的只读脚本为[工件下载](pipeline/collect.py)、[PR 记录](pipeline/collect_reuse.py)、[来源目录](pipeline/reuse_inputs.py)，重新获取的元数据可能随保留期变化。
