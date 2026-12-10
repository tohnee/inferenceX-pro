# 当前 InferenceX 会拦截标记无效的 AgentX 测量吗？

2026 年 12 月 5 日 · 三仓远端默认分支 · 七个曾在生产看板发布的真实反例 · 本地临时 PostgreSQL 17.11

[逐点 CSV](results.csv) · [交互前沿图](frontier/explore.html) · [复现脚本](verify.sh)

## 结论

**【已证实事实】本次固定版本的正式发布代码没有把原始 `metadata.submission_valid=false` 作为逐点否决条件。** 七个旧测量单独提交时，七个都能入库并由正式查询读回。给每个原件分别保留 `false`、改成 `true`、删除字段，同一测量的三态查询行完全一致。对同一组历史请求先用今天的 InferenceX 重新聚合，仍是每态 7/7 入库。恢复五个来源运行全部候选工件时，每态均保留 4 个原测量，另 3 个配置选中较新的重试。**原测量被替换的三例都能通过改变候选集合重新入库，改标记对结果没有影响。**

这里有三件可以分别验证的事。第一，harness 根据请求日志判定这次测量是否合规。第二，发布代码决定采用哪份工件以及是否将其写入数据库。第三，图表按日期、坐标和竞争集合选出前沿。我们分别重放了这三个步骤，沿用原始点 ID 标记实验对象。替代副本和本地生成的主键均不继承原点的生产身份。

## 七个原测量分别去了哪里

每个历史原件最初都标为 `false`。下表“当前判定”由最新 harness 对旧日志重新计算。其余列使用真实工件重放，三种标记在每一列的结果均相同。吞吐为每芯片总 token/s，箭头表示旧测量与整批实际选中测量的读数变化。

|历史点 ID|当前 harness 重判|只给原测量|恢复整批后的选择|完成请求数|每芯片吞吐|
|---|---|---|---|---:|---:|
|439242|无效，覆盖不足|入库|重试替代|456 → 655|2,602.39471 → 2,977.17510|
|439301|有效，ITL 覆盖 100%|入库|原测量保留|130|778.46172|
|439555|有效，达到 95%|入库|原测量保留|309|3,170.30237|
|439560|有效，达到 95%|入库|原测量保留|167|2,115.26933|
|439567|有效，达到 95%|入库|原测量保留|167|4,240.80449|
|440062|无效，覆盖不足|入库|重试替代|842 → 1,046|10,015.67539 → 9,651.09687|
|445010|无效，运行取消|入库|重试替代|1 → 2,543|0 → 11,984.78628|

**两组 4/7 恰好是同四个点。** 它们按新的覆盖规则能够通过，整批也保留了它们。两个过程有独立证据。完整批次重放直接使用历史工件，原始标记仍为 `false`，没有调用 harness 重新评分。重评分在独立实验中执行，当前要求 TTFT 或 ITL 任一项时间覆盖达到 95%。旧规则对前五个覆盖反例要求两项均达到 98%，#440062 当时要求两项均达到 95%。[原测量与选中工件 ID](pipeline/provenance.json)、[逐点判定](upstream/harness.json)和[逐次数据库结果](pipeline/trials.json)可交叉核对。

## 两项集中检验

**#445010 证明了重试顺序的作用。** 同一份 65 个 ZIP 分别进入 [PR #1374](https://github.com/SemiAnalysisAI/InferenceX-app/pull/1374) 的父提交、合并提交和最新默认分支。父提交中混合的整批文件使失败副本覆盖成功副本，最终 1 个成功请求、吞吐 0。合并后和今天均选中 2,543 个成功请求的重试，吞吐 11,984.78628。把成功重试的标记也翻成 `false`，它仍然入选。只交换两份 bmk 的上传时间，合并后和今天都会选回吞吐 0 的失败副本。该历史工件缺少可直接比较的行内尝试号，时间顺序因此生效。见[三版本实验与本地回执](retry.md)。

**两个前沿点的结论取决于输入范围。** 在 GLM-5.2/5.3 的 549 个历史点、75 个运行中，用当前 App 正式 GET 处理器恢复原日期，按 GPU 型号及精度选择候选，开启系列最优与每 SKU 最佳。固定原测量时，#439301 和 #440062 在三态下都进入历史前沿。完整批次中，**#439301 保留原测量并进入前沿，#440062 的原测量被新副本替换**。新副本的坐标为 (74.29421 token/s/user, 9,651.09687 token/s/chip)，也进入当天相应前沿。采证时按无日期的最新曲线查询，两条旧记录均不在返回集合。见[图表实验](frontier.md)和[可切换原工件、重试与日期的散点图](frontier/explore.html)。

## 哪些检查确实能拦截

[上游重放](upstream.md)从 2,712 条日志中还原 2,095 条 profiling 记录，以默认分支和正式安装包分别计算，结果一致。对七个点、三种标记、两种回放退出码共执行 42 次真实评分。非零退出码、请求错误率可以令作业报错，评分过程中仍写出聚合且未传递有效性标记。#445010 的 23/24 请求失败，超过 10% 的错误率阈值。它单独入库的结果界定了“有工件时接收端如何处理”的行为。

[数据库重放](pipeline.md)共 **63 次主试验和 9 次负对照**。在 #439301 的聚合中显式设置 `benchmark_outcome.status=failed` 或将成功请求数设为 0，三态均在映射阶段被跳过。强制要求功耗清单而输入没有该清单，三态均在准备阶段失败。按当前规则重放旧 PR 复用指令，五个源运行在归档目录下均可被选中，#439301 的失败运行依赖显式指定运行号。相同的 `false` 字面值无法预测这些独立校验的结果。

## 版本、边界和复现

上海时间 2026-12-05 22:39 再次查询三个远端 HEAD，记录[分支、提交、树与时间](versions.json)。[InferenceX main](https://github.com/SemiAnalysisAI/InferenceX/tree/86b4838bee9107d22b839914aee3bf01a3b823d7) 为 `86b4838b`，[agentx-harness master](https://github.com/SemiAnalysisAI/agentx-harness/tree/18015a2d77a6077bee9750c6929a889d52c7df54) 为 `18015a2d`，[InferenceX-app main](https://github.com/SemiAnalysisAI/InferenceX-app/tree/3aa13aded9b8636c8c1ef3594f8a75303415ee7f) 为 `3aa13ade`。InferenceX 安装的 `agentx-harness==1.0.14` 已和默认分支对照实跑。

- **范围。** 对[上次检索](../agentx-validity-history/report.html)发现的七个历史反例做因果对照，无法据此估计新提交的失效率。使用原始请求与归档工件，无 GPU 重测。最新默认分支不代表线上每个部署实例必然已处于相同提交。
- **正式流程的含义。** 使用与生产工作流相同的准备、摄取和查询代码，部署目标限于本机临时数据库。假定合并授权与 AgentX 计划成立，GitHub 返回归档元数据与字节，未派发真实任务、写生产库或触发缓存更新。四个 8 月运行的 GitHub 工件已不可直接复用，测试使用官方 GCS 备份。工作线程和大日志的资源设置见[环境说明](pipeline.md)。#445010 在最新分支按默认辅助日志上限重放时遇到内存压力，完整批次采用 64 KiB 日志存储上限，所有原始 ZIP 保持完整。实验不产生新的生产回执，也不推断生产旧行已被修正。
- **建议。** 如果正式发布必须满足场景判定，应把原始标记、原因和原件身份传至聚合与入库回执，明确缺失值的处理，先筛合规候选再选重试。将此次七点和交换上传时间的实验加入回归测试，以便同时检验选择规则与图表结果。

```bash
# 在本案例目录运行，默认核验归档和结果
bash verify.sh
# 逐阶段重算，使用临时 PostgreSQL，默认离线
bash verify.sh --full
```

校验清单为 [SHA256SUMS](SHA256SUMS)。完整运行需要 Python 3.11、uv、Bun、PostgreSQL 17、Git、jq、unzip 和本地依赖缓存，浏览器检查需要 Playwright。复现沿用同级的历史案例与项目根目录三个源码仓库。分阶段运行见[发布与数据库](pipeline.md)、[harness 与聚合](upstream.md)、[重试选择](retry.md)和[前沿](frontier.md)。完整运行建议预留 15 GB 临时磁盘空间，逐阶段执行以控制内存。


---

## 从合并派发到 PostgreSQL 读取

### 同一批工件在三种重放中回答三个问题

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

### 合并前先选来源运行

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

### 为什么改标记没有改变入库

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

### 临时环境与复现边界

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


---

## 从历史请求到当前可发布工件

### 结论

**【已证实事实】在 2026-12-05 核对的默认分支上，`metadata.submission_valid` 本身不决定 InferenceX 是否生成或收集 AgentX 聚合行。** 对 7 个正式发布过的历史反例，每份原始摘要分别保留 false、改为 true、删除该键。7 组的组内聚合 JSON 均逐字节相同。7 组原始测量按当前 Harness 的实际校验逻辑重判，4 个通过、3 个仍失败。**3 个失败点也全部生成了聚合 JSON**。作业失败后，工作流仍可能上传已经写出的文件。生产入库和前沿选择见[主报告](README.md)。

这两项实验回答不同问题。修改已导出标记，可以隔离字段本身对后续处理的影响。依据同一组历史请求重跑规则，可以判断当年的数据按今天的标准是否合格。后者未重新启动服务器、生成响应或测量 GPU 性能。

### 逐点结果

7 组完整原始工件共含 2,712 条请求记录，其中 2,095 条属于 profiling 阶段。按该阶段计算，前 6 组均无请求报错，最后一组 24 次请求中有 23 次报错。下表中的覆盖率是**最后一次信号相对阶段起点的时间 / 配置时长**，限制在 0 到 1，与成功请求比例分开计算。所有点的原始布尔值均为 false。

| 原测点 ID | 历史覆盖要求 | TTFT / ITL 末次信号覆盖 | 当前 Harness 重判 | InferenceX 错误率检查 | 按当前判定推得的评分退出码 | 三态聚合 |
|---|---|---|---|---|---:|---|
| 439242 | 两者均 ≥ 98% | 73.77% / 74.13% | false，覆盖不足 | 0/456，通过 | 1 | 相同 |
| 439301 | 两者均 ≥ 98% | 93.03% / 100.00% | true，ITL 达标 | 0/130，通过 | 0 | 相同 |
| 439555 | 任一 ≥ 98% | 96.85% / 97.50% | true，两者均达标 | 0/309，通过 | 0 | 相同 |
| 439560 | 任一 ≥ 98% | 97.42% / 97.47% | true，两者均达标 | 0/167，通过 | 0 | 相同 |
| 439567 | 任一 ≥ 98% | 97.19% / 97.23% | true，两者均达标 | 0/167，通过 | 0 | 相同 |
| 440062 | 任一 ≥ 95% | 65.49% / 66.70% | false，覆盖不足 | 0/842，通过 | 1 | 相同 |
| 445010 | 取消，跳过覆盖检查 | 无 | false，运行取消 | 23/24，失败 | 1 | 相同 |

- **#439301 的变化来自“任一信号达标”这一规则。** 该点 ITL 达 100%，在 98% 阈值下也能通过新规则。若仍要求两者达标，仅放宽至 95% 也不足以让 TTFT 通过。[当年的判断](https://github.com/SemiAnalysisAI/agentx-harness/blob/bcfc235c552a17de6d1a7a5d2345cf012401588d/src/aiperf/common/models/record_models.py#L440-L446)与 [PR #39 所引入的判断](https://github.com/SemiAnalysisAI/agentx-harness/commit/49634d1c6c2e6dcc18979d704a65e7c7064efc49)可以直接比较。
- **#439555、#439560、#439567 的变化来自阈值。** 当年已经允许两种信号择一，但它们的最大覆盖率都小于 98%。[PR #41](https://github.com/SemiAnalysisAI/agentx-harness/commit/754356e9a39acc6cc6afb242d123bb57c3fb6f75)降至 95% 后三点均通过。#440062 测量时已采用 95% 阈值，今天仍无法通过。历史作业与确切版本见[上轮代码索引](../agentx-validity-history/audit/links.md)。
- **#445010 在两道独立的请求错误率检查中失败。** Harness 在累计到 `max(并发, 10) = 24` 条 profiling 记录时，23/24 = 95.833% 超过 10%，触发取消。当前控制器记录 `ProfileAborted`，跳过覆盖率检查，导出原因 `run_cancelled`。第二道检查在 InferenceX 评分时读取摘要里的计数，同样失败。因此即使强制把布尔值改为 true，或在评分入口把 replay 退出码设为 0，仍返回 1。[计数下限](https://github.com/SemiAnalysisAI/agentx-harness/blob/18015a2d77a6077bee9750c6929a889d52c7df54/src/aiperf/records/records_manager.py#L593-L605)、[实时取消](https://github.com/SemiAnalysisAI/agentx-harness/blob/18015a2d77a6077bee9750c6929a889d52c7df54/src/aiperf/records/records_manager.py#L716-L764)、[控制器响应](https://github.com/SemiAnalysisAI/agentx-harness/blob/18015a2d77a6077bee9750c6929a889d52c7df54/src/aiperf/controller/system_controller.py#L450-L479)、[评分时错误率校验](https://github.com/SemiAnalysisAI/InferenceX/blob/86b4838bee9107d22b839914aee3bf01a3b823d7/inferencex-e2e/infx/results/agentic/validate_agentic_result.py#L47-L88)分别说明这两道检查。这里是失败尝试的测量数据，成功重试的选择见主报告。

### 三个可以独立核查的实验

#### 一、用当前 Harness 重判历史记录

[重判脚本](upstream/harness.py)以原始摘要的 `input_config` 构造 `BenchmarkRun`，执行[场景约束](https://github.com/SemiAnalysisAI/agentx-harness/blob/18015a2d77a6077bee9750c6929a889d52c7df54/src/aiperf/common/scenario/validator.py#L61-L131)，7 份配置均通过。随后逐条读取 `profile_export.jsonl`，从毫秒恢复内部纳秒表示，用真实 [MetricsAccumulator](https://github.com/SemiAnalysisAI/agentx-harness/blob/18015a2d77a6077bee9750c6929a889d52c7df54/src/aiperf/metrics/accumulator.py#L193-L221) 累积时间戳，并用 [RecordsManager](https://github.com/SemiAnalysisAI/agentx-harness/blob/18015a2d77a6077bee9750c6929a889d52c7df54/src/aiperf/records/records_manager.py#L1901-L2019) 运行阶段校验。TTFT 信号取请求开始时刻加 TTFT，ITL 信号取具有有效 ITL 的请求的结束时刻，预热记录不参与覆盖率。非取消的 6 份工件，重算两种比例与历史摘要的差异均小于 10⁻⁹。[覆盖率计算](https://github.com/SemiAnalysisAI/agentx-harness/blob/18015a2d77a6077bee9750c6929a889d52c7df54/src/aiperf/metrics/accumulator.py#L360-L405)、[95% 阈值](https://github.com/SemiAnalysisAI/agentx-harness/blob/18015a2d77a6077bee9750c6929a889d52c7df54/src/aiperf/common/scenario/inferencex_agentx_mvp.py#L32-L46)和[择一判定](https://github.com/SemiAnalysisAI/agentx-harness/blob/18015a2d77a6077bee9750c6929a889d52c7df54/src/aiperf/common/models/record_models.py#L444-L451)共同决定结论。

脚本还运行真实的失败请求取消、[控制器错误收集](https://github.com/SemiAnalysisAI/agentx-harness/blob/18015a2d77a6077bee9750c6929a889d52c7df54/src/aiperf/controller/system_controller.py#L666-L696)和[导出有效性计算](https://github.com/SemiAnalysisAI/agentx-harness/blob/18015a2d77a6077bee9750c6929a889d52c7df54/src/aiperf/exporters/aggregate/aggregate_base_exporter.py#L123-L148)。当前 Harness 可因场景违规、上下文溢出、取消或运行期校验失败写出无效原因。即使控制器已有致命错误，[仍会先导出可用指标，再以非零退出](https://github.com/SemiAnalysisAI/agentx-harness/blob/18015a2d77a6077bee9750c6929a889d52c7df54/src/aiperf/controller/system_controller.py#L1124-L1141)。实验用进程内的记录计数器和消息接收函数连接真实判定方法，省略异步服务、网络与停机动作。**当前 replay 退出码是依据控制器已收集的错误推得的值**，假设没有额外服务故障。阶段起点取自摘要，精度为微秒。完整结果见 [harness.json](upstream/harness.json)。

[InferenceX 安装配置](https://github.com/SemiAnalysisAI/InferenceX/blob/86b4838bee9107d22b839914aee3bf01a3b823d7/inferencex-e2e/infx/bench/agentic/requirements.txt#L1-L2)固定为 `agentx-harness==1.0.14`，通过[独立 Python 环境安装](https://github.com/SemiAnalysisAI/InferenceX/blob/86b4838bee9107d22b839914aee3bf01a3b823d7/inferencex-e2e/infx/bench/agentic/venv.py#L74-L92)。默认分支 master 与标签 `agentx-v1.0.14` 在此次快照恰好指向同一提交。仓库根 [pyproject.toml](https://github.com/SemiAnalysisAI/agentx-harness/blob/18015a2d77a6077bee9750c6929a889d52c7df54/pyproject.toml#L12-L23) 仍写 `aiperf 0.13.0`。我们从 [PyPI 1.0.14](https://pypi.org/project/agentx-harness/1.0.14/) 获取正式 wheel 并校验 SHA-256。包内 801 份 aiperf Python 文件中，799 份与默认分支逐字节相同，差异仅为 `__init__.py` 和 `_build_info.py` 的构建信息。分别从分支源码和正式包导入方法，7 份重判输出完全一致。[包元数据](upstream/package/release.json)和[比对记录](upstream/gates.json)可复查。

#### 二、单独改标记，运行 InferenceX 评分

[评分脚本](upstream/replay.py)读取 [7 份原始 ZIP 及其哈希](upstream/results.json)。对每份工件做三种输入，false 使用原字节，true 仅替换布尔字面量，missing 仅删除键值对及相应逗号。逐次断言解析后的全部其他字段与原始摘要相等，保持 `submission_invalid_reasons`、覆盖率、取消状态、版本、计数以及所有请求和服务端记录不变。故意保留 true 和历史无效原因并存的输入，目的是隔离布尔字段，不能将该对照当成 Harness 真实导出的结果。

每种输入向当前 [`_score`](https://github.com/SemiAnalysisAI/InferenceX/blob/86b4838bee9107d22b839914aee3bf01a3b823d7/inferencex-e2e/infx/bench/agentic/run.py#L167-L187) 分别传入 `replay_rc=0` 和 `replay_rc=1`，合计 **7 × 3 × 2 = 42 次真实评分**。每次启动聚合、分布分析和失败率校验子进程，均未替换返回值。改变退出码前删除输出文件，确保第二次确实重新生成文件。42 次都写出聚合，每个测点的 6 份输出字节完全相同。聚合与分布分析退出码均为 0。评分函数在写完文件后按 replay、聚合、失败率、功耗的顺序返回首个失败。当 `replay_rc=0` 时，仅 #445010 得到非零评分。当 `replay_rc=1` 时，7 点均得到非零评分。每一组中修改标记均不改变评分结果。

前 6 点的历史作业直接打印 replay 退出码 1。#445010 首次作业打印外层 benchmark 退出码 1，原始 `benchmark.log` 有 `AIPerf System Exit Errors` 和 `ProfileAborted`。其[历史 1.0.7 控制器](https://github.com/SemiAnalysisAI/agentx-harness/blob/0f885254c30522e58b601848ca70d5bed1662694/src/aiperf/controller/system_controller.py#L1124-L1141)据错误列表返回 1。没有取得明确打印该子进程退出码的行，因此仅推定 replay 退出码为 1。对这个点取 0 或 1 都不会改变最终评分或聚合。[逐点历史证据与两种评分](upstream/gates.json)保留准确的日志成员与行。

[聚合入口](https://github.com/SemiAnalysisAI/InferenceX/blob/86b4838bee9107d22b839914aee3bf01a3b823d7/inferencex-e2e/infx/results/agentic/process_agentic_result.py#L32-L69)读取原始摘要、逐请求记录及服务器指标，[过滤预热和错误记录](https://github.com/SemiAnalysisAI/InferenceX/blob/86b4838bee9107d22b839914aee3bf01a3b823d7/inferencex-e2e/infx/results/agentic/artifacts.py#L38-L77)，按实际成功记录构造输出。[构造器](https://github.com/SemiAnalysisAI/InferenceX/blob/86b4838bee9107d22b839914aee3bf01a3b823d7/inferencex-e2e/infx/results/agentic/__init__.py#L216-L268)从摘要的 metadata 取数据集信息，不将有效性或无效原因写入聚合。所有聚合均无 `benchmark_outcome`。该键可由[固定序列结果处理器](https://github.com/SemiAnalysisAI/InferenceX/blob/86b4838bee9107d22b839914aee3bf01a3b823d7/inferencex-e2e/infx/results/fixed_sequence.py#L67-L78)产生。因此，下游对显式 `benchmark_outcome.status=failed` 的过滤不会自动覆盖这些 AgentX 工件。供下游读取的 [aggregates.json](upstream/aggregates.json)按测点 ID、三种状态保存 21 份原行，生成作业的 `run_attempt` 均为 1。

#### 三、评分退出后，结果仍可到达收集阶段

当前[单节点工作流](https://github.com/SemiAnalysisAI/InferenceX/blob/86b4838bee9107d22b839914aee3bf01a3b823d7/.github/workflows/benchmark-tmpl.yml#L322-L333)另设一项错误率检查，阈值[为 10%](https://github.com/SemiAnalysisAI/InferenceX/blob/86b4838bee9107d22b839914aee3bf01a3b823d7/.github/workflows/benchmark-tmpl.yml#L145-L150)。AgentX 聚合和原始文件的上传步骤由 [`always()`](https://github.com/SemiAnalysisAI/InferenceX/blob/86b4838bee9107d22b839914aee3bf01a3b823d7/.github/workflows/benchmark-tmpl.yml#L413-L429)控制，只要文件存在，前置步骤失败仍有机会上传。[多节点模板](https://github.com/SemiAnalysisAI/InferenceX/blob/86b4838bee9107d22b839914aee3bf01a3b823d7/.github/workflows/benchmark-multinode-tmpl.yml#L453-L462)也有类似条件，本文 7 组都是单节点。流程中断、文件不存在或上传失败仍可使下游拿不到文件。

在 setup 成功、有结果计划等前提下，[工作流收集条件](https://github.com/SemiAnalysisAI/InferenceX/blob/86b4838bee9107d22b839914aee3bf01a3b823d7/.github/workflows/run-sweep.yml#L941-L960)允许 agentic sweep 的结果是 failure。[收集作业](https://github.com/SemiAnalysisAI/InferenceX/blob/86b4838bee9107d22b839914aee3bf01a3b823d7/.github/workflows/collect-results.yml#L26-L46)下载 `bmk_*` 并执行 [collect_results](https://github.com/SemiAnalysisAI/InferenceX/blob/86b4838bee9107d22b839914aee3bf01a3b823d7/inferencex-e2e/infx/results/collect_results.py#L6-L22)。本地把 7 行放入临时目录，按 true、false、missing 分别运行真实收集命令，三次结果各含 7 行，SHA-256 完全相同。此测试隔离了拼接逻辑，未将 7 个点视为历史上同一次运行。

[合并入库工作流](https://github.com/SemiAnalysisAI/InferenceX/blob/86b4838bee9107d22b839914aee3bf01a3b823d7/.github/workflows/merge-ingest.yml#L89-L141)还要求复用来源，并在 AgentX 路径派发生产目标。以真实源运行元数据和聚合工件名调用[复用运行校验](https://github.com/SemiAnalysisAI/InferenceX/blob/86b4838bee9107d22b839914aee3bf01a3b823d7/inferencex-e2e/infx/workflows/reuse.py#L177-L214)，明确指定运行时 5 个源运行均满足此项。若没有指定，#439301 所在运行的结论为 failure，不满足仅接收 success 的条件。其余 4 个运行总体为 success。此项仅核实运行条件，完整授权、下游选择、入库和图表的实测见主报告。没有调用线上上传、派发或写入。

### 证据边界与复现

- 7 份完整 ZIP 都以 GCS 对象代次、大小和 MD5 校验，原始摘要与上轮提取的原字节逐一相同。两份复用上轮 ZIP，其余五份位于 [archives](upstream/archives)。[输入清单](upstream/results.json)逐点记录来源链接、压缩包及成员 SHA-256、实际使用的文件、配置参数和历史差异。
- 配置取自历史聚合和作业日志，GPU 数从历史作业或既有聚合读取。未恢复历史主机内存的精确 MiB，也未把完整的外部 Hugging Face 数据集当作输入，因此省略 `allocated_cpu_dram_gb` 与预期输出长度的分布。历史行与重建行共有的数值没有变化，当前代码为部分点增加了时延指标等字段。差异已逐路径列于 `changes_from_historical_aggregate`。采用功耗检查关闭、无必需服务器指标前缀的评分配置，隔离标记和失败率的行为。功耗、审批和其他运行条件的失败仍可能单独阻止发布。
- 在本案例目录执行 `bash upstream/verify.sh`，会用 uv 缓存创建临时 Python 3.11 环境，分别从源码和正式包导入 Harness，重跑 42 次评分、三次收集并比对所有 JSON。若本机缓存不齐，可运行 `bash upstream/verify.sh --install` 联网安装依赖，或设置 `AGENTX_PYTHON` 为已安装固定包的解释器绝对路径。源码默认使用同项目下的两个仓库，须处于本次固定提交。也可通过 `INFERENCEX_REPO` 和 `AGENTX_HARNESS_REPO` 指定对应提交的独立工作树。运行时读取相邻旧案例与本案例的归档，只在临时目录写结果。最大的单个服务端指标 JSON 解压后约 665 MB，解析时需要数 GB 内存。


---

## #445010 的失败副本怎样被成功重试替换

**【已证实事实】对同一批历史 ZIP，PR #1374 的父提交写入首次失败的 1 个成功请求和零吞吐。合并提交与本次固定的默认分支均写入成功重试的 2,543 个请求和 11,984.78628 token/s/GPU。** [默认分支于 2026-12-05 核对](versions.json)。本次使用三版 App 自己的准备脚本、摄取脚本、SQL 迁移和查询函数，在独立 PostgreSQL 数据库里重放。交换两份原始汇总的 `submission_valid` 后，各版本的选择均保持原状。只交换两份单点聚合的上传时间，两个修复版本都会改选带 `false` 的失败副本。**从当前结果读到成功重试，可以证明副本选择已修正。它不能证明 App 检查过原始有效性。**

[12 个实验的逐项结果](retry/matrix.json) · [65 份输入的元数据、下载地址与摘要](retry/inventory.json) · [离线核验脚本](retry/verify.py) · [完整重放脚本](retry/replay.py) · [当年的生产发布证据](../agentx-validity-history/publication.md)

### 1. 真实候选行与历史生产事件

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

### 2. 输入不变时，哪一步改变了结果

| App 版本 | 准备完后保留的 C24 单点 | 对整批文件的处理 | SQL 实存与两种查询 |
|---|---|---|---|
| PR 父提交 [ef4bdb4b](https://github.com/SemiAnalysisAI/InferenceX-app/commit/ef4bdb4bba7b0466656c66e29e537f6024706912) | A、B 都保留 | 先写 A，再写 B，随后写整批 B → A，同键取最后一行 | [A，零吞吐](retry/results/before_archive.query.json) |
| PR 合入 [fbc880f9](https://github.com/SemiAnalysisAI/InferenceX-app/commit/fbc880f90133b647428f3883b2ad388b87ada455) | B，移除 A 的三份同后缀目录 | 10 行均已有单点覆盖，全部跳过 | [B，11,984.78628](retry/results/after_archive.query.json) |
| 默认分支 [3aa13ade](https://github.com/SemiAnalysisAI/InferenceX-app/commit/3aa13aded9b8636c8c1ef3594f8a75303415ee7f) | B，移除 A 的三份同后缀目录 | 同上 | [B，11,984.78628](retry/results/latest_archive.query.json) |

1. **文件名去重先发生。** [父提交的下载计划](https://github.com/SemiAnalysisAI/InferenceX-app/blob/ef4bdb4bba7b0466656c66e29e537f6024706912/packages/db/src/lib/ci-artifact-preparation.ts#L20-L49)按相同名称保留创建时间较晚的工件。三个 `results_bmk` 因此只保留最后一个，A 和 B 的哈希后缀不同，两份都被下载。父提交和合入版的准备日志选出 64 份源上传中的 56 份，加一份合并变更日志。最新版本[过滤无同后缀配对 bmk 的服务器日志](https://github.com/SemiAnalysisAI/InferenceX-app/blob/3aa13aded9b8636c8c1ef3594f8a75303415ee7f/packages/db/src/lib/ci-artifact-preparation.ts#L7-L18)后选出 52 份，两份 C24 都有配对文件。[旧摄取循环](https://github.com/SemiAnalysisAI/InferenceX-app/blob/ef4bdb4bba7b0466656c66e29e537f6024706912/packages/db/src/ingest-ci-run.ts#L567-L605)按文件顺序映射，[SQL 批内去重](https://github.com/SemiAnalysisAI/InferenceX-app/blob/ef4bdb4bba7b0466656c66e29e537f6024706912/packages/db/src/etl/benchmark-ingest.ts#L64-L85)保留最后一行，[冲突更新](https://github.com/SemiAnalysisAI/InferenceX-app/blob/ef4bdb4bba7b0466656c66e29e537f6024706912/packages/db/src/etl/benchmark-ingest.ts#L120-L143)写回指标。[父提交日志](retry/results/before_archive.txt)可见文件 5/11、6/11、11/11 依次为 A、B、整批，共 9 个新增、10 次重复更新计数。
2. **补丁引入按测点去重。** [准备脚本](https://github.com/SemiAnalysisAI/InferenceX-app/blob/fbc880f90133b647428f3883b2ad388b87ada455/packages/db/src/prepare-ci-artifacts.ts#L149-L162)解压后调用 `dropSupersededJobCopies`。[测点键](https://github.com/SemiAnalysisAI/InferenceX-app/blob/fbc880f90133b647428f3883b2ad388b87ada455/packages/db/src/etl/retry-copies.ts#L59-L85)包括配置、类型、ISL、OSL、并发、offload 模式及配方指纹。[排序](https://github.com/SemiAnalysisAI/InferenceX-app/blob/fbc880f90133b647428f3883b2ad388b87ada455/packages/db/src/etl/retry-copies.ts#L101-L139)优先比较双方都有且不同的整数 attempt，否则依次比较 bmk 上传时间、工件 ID。本例双方都缺少 attempt，上传时间决定结果。胜者 B 的时间更晚，[删除](https://github.com/SemiAnalysisAI/InferenceX-app/blob/fbc880f90133b647428f3883b2ad388b87ada455/packages/db/src/etl/retry-copies.ts#L151-L207)发生在 App 临时解压目录，A 的原始包、单点 bmk 和服务器日志目录一起移除，归档保留。[最新排序函数](https://github.com/SemiAnalysisAI/InferenceX-app/blob/3aa13aded9b8636c8c1ef3594f8a75303415ee7f/packages/db/src/etl/retry-copies.ts#L37-L110)沿用这些比较条件。
3. **整批文件无法再覆盖选出的单点。** [合入后的摄取](https://github.com/SemiAnalysisAI/InferenceX-app/blob/fbc880f90133b647428f3883b2ad388b87ada455/packages/db/src/ingest-ci-run.ts#L580-L633)先收集单点键，遇到整批里对应的行即跳过。最新版本同样在[映射后逐行检查](https://github.com/SemiAnalysisAI/InferenceX-app/blob/3aa13aded9b8636c8c1ef3594f8a75303415ee7f/packages/db/src/ingest-ci-run.ts#L541-L598)。[合入日志](retry/results/after_archive.txt)与[最新日志](retry/results/latest_archive.txt)都显示移除了旧副本的三个目录，跳过 10 行，9 个新增，0 次重复更新。最终的 C24 行恰好一条。
4. **不同回执回答不同问题。** 最新的[数据库写入回执](retry/results/latest_archive.receipt.json)无错误，[摄取报告](retry/results/latest_archive.report.json)统计 9 个新增。[功耗发布清单](retry/results/latest_archive.power.json)中的来源路径和 JSON 成员 SHA-256 指向 B。值得注意的是，[父提交功耗清单](retry/results/before_archive.power.json)也指向 B，而其[同轮实存性能数据](retry/results/before_archive.query.json)来自 A。原因是[功耗清单有自己的更新条件](https://github.com/SemiAnalysisAI/InferenceX-app/blob/ef4bdb4bba7b0466656c66e29e537f6024706912/packages/db/src/ingest-ci-run.ts#L688-L705)。验证性能数据必须读回数据库并比对请求数、时延和吞吐。清单里的路径本身不足以鉴定最终性能行。

### 3. 两组干预把“较新”和“有效”分开

下面每格都是独立的数据库实验。三列使用同一份上传目录和各自版本的原生代码。A、B 始终指上一节定义的两份测量。表中括号仅表示所选行对应的原始标记，SQL 性能指标对象中没有保存该字段。

| 对照及原始标记 A / B | 父提交 | 合入提交 | 默认分支 |
|---|---|---|---|
| `archive`，原始数据 false / true | A（false） | B（true） | B（true） |
| `invert_flags`，仅交换两个原始标记 true / false | A（true） | B（false） | B（false） |
| `missing_flag`，仅删除 B 的标记 false / 缺失 | A（false） | B（缺失） | B（缺失） |
| `invert_times`，仅交换两个 bmk 的 `created_at`，标记仍为 false / true | A（false） | A（false） | A（false） |

翻转标记与删除字段只改临时 ZIP 中 `aiperf_artifacts/profile_export_aiperf.json` 的对应键，保留原因、请求数、逐请求记录、bmk、整批和上传时间，再重算临时 ZIP 大小及摘要。此处特意保留与新标记可能矛盾的原因，以隔离单个变量。交换时间只改下载目录中的两条元数据，全部 ZIP 与上传原件逐字节相同。干预属于**反事实**，不能计为新的真实发布事件。这里从 App 接收已有工件开始重放，harness 重判与重新聚合见[上游实验](upstream.md)。

对每个版本逐一比较原始、翻转和缺失实验导出的 SQL 实存行及两份查询行，整份结构化结果在组内相等。在[最新的时间交换实验](retry/results/latest_invert_times.query.json)中，A 的原始汇总仍标为 `false`，数值也仍然只有 1 个成功请求。它通过当前 App 的[已知失败与零成功检查](https://github.com/SemiAnalysisAI/InferenceX-app/blob/3aa13aded9b8636c8c1ef3594f8a75303415ee7f/packages/db/src/etl/benchmark-mapper.ts#L160-L202)，成功入库并被两种查询返回。相应地，[仅翻转标记](retry/results/latest_invert_flags.query.json)时，当前 App 选择标记已变为 `false` 的 B。这两组干预分别说明上传时间能改变选择，单独改变标记无法改变这里的选择。图表还会根据指标、时间与其他候选点做筛选，详见[前沿实验](frontier.md)。

### 4. 复现与适用边界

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


---

## 两个历史测点还能进入当前算法选出的图表前沿吗

[返回总报告](README.md) · [打开交互散点图](frontier/explore.html) · [逐场景结果](frontier/outcomes.json) · [全部竞争点的坐标与标记](frontier/projections.json.gz) · [公开对照的 URL、时间和摘要](frontier/public/http.json)

**【已证实事实】固定旧工件，两点都能进入前沿。重新选择完整批次，只有 #439301 仍以原测量入选，#440062 被更新的重试替换。** 用 2026-12-05 的 App 默认分支代码，将原工件重新入库后放回原日期的完整竞争集合，`#439301` 与 `#440062` 均通过 **系列内 Pareto 前沿** 和 **每 SKU 最佳系列** 两项筛选。把同一工件的 `metadata.submission_valid` 分别设为 `false`、`true`、删除字段，各次查询返回的点集、坐标和筛选标记一致。用当前代码重新聚合原工件也得到相同坐标。**保留原测量日期而查询最新曲线时，两者都未入选。** 此时两个旧 ID 都已被同系列后续运行替换。要判断布尔标记是否有效，必须固定日期与竞争集合。

### 1. 按历史日期回放，两个测点都过了两项筛选

模型组 GLM-5.2/5.3，场景 Agentic Traces，横轴 P90 用户速度，纵轴每芯片总吞吐。按 `date` 查询**截至该日**每条系列最新的完整运行，纳入更早日期仍有效的竞争系列。只选 GPU 基础型号与精度，开放全部框架、配置和并发，设置 `best=true&optimal=true`。另作精确运行、全部硬件、API 默认参数及最新曲线对照。所有查询均未使用 `unofficialrun`。

| 固定历史工件 | [#439301](https://inferencex.semianalysis.com/zh/infx/inference/agentic/439301) | [#440062](https://inferencex.semianalysis.com/zh/infx/inference/agentic/440062) |
|---|---:|---:|
| 日期 / [来源运行](frontier/public/http.json) | 2026-08-08 / [31229823255](https://github.com/SemiAnalysisAI/InferenceX/actions/runs/31229823255) | 2026-08-19 / [31765309673](https://github.com/SemiAnalysisAI/InferenceX/actions/runs/31765309673) |
| SKU、精度、框架 | MI325X FP8 SGLang | MI355X FP4 ATOM |
| 并发 / TP | 2 / 8 | 8 / 4 |
| 截至当天，模型组 AgentX 查询返回点数 | 17 | 47 |
| 限定 SKU 和精度，不限框架 | 7（SGLang） | 17（ATOM 7、SGLang 10） |
| 开启两项筛选 | 3 个，包含原测量 | 6 个，包含原测量 |
| 历史工件的 P90 ITL（秒） | 0.04828 | 0.01430 |
| 原坐标与现行 GET 坐标 x（tok/s/user） | 20.712510356255176 | 69.93006993006993 |
| 原坐标与现行 GET 坐标 y（tok/s/chip） | 778.46172 | 10015.67539 |
| 仅更改标记，按 false / true / 删除字段排列 | 保留 / 保留 / 保留 | 保留 / 保留 / 保留 |

**#439301 的取舍很直观。** `#439298` 吞吐较高但速度较低（16.787、813.031），`#439299` 速度较高但吞吐较低（27.086、688.241）。目标在这两个点之间。该 SKU 当日只有一个系列，系列天然入选，7 个并发点中 3 个进入前沿。

**#440062 经历了真实的框架竞争。** ATOM 有 6 个系列内前沿点，SGLang 有 5 个。按正式算法从大到小的 x 顺序累加 `x × 本次 y 相对之前覆盖的增量`，独立复算 ATOM 的面积为 1,168,536.659，SGLang 为 780,849.841。前者胜出，双筛后保留 `#440061/62/64/65/66/67`。面积只用于同 SKU 的曲线排序。**跨 GPU 的全局非支配集合是另一个问题。** 例如截至各自日期，B300 的 `#439192`（150.491、8131.688）在两轴都超过 `#439301`，GB300 的 `#439925`（86.505、23267.054）在两轴都超过 `#440062`。图表仍能显示这两个 AMD 测点，因为前沿按系列和 SKU 判定。

### 2. 固定工件、重新聚合与完整批次分别回答什么

| 本地输入 | 变更范围 | #439301 的历史前沿 | #440062 的历史前沿 |
|---|---|---|---|
| [固定原工件入库](pipeline/database.json) | 把重新入库的目标行替回原槽位，同 run 的其他点以及其他 run 均保留 | 三态均保留 | 三态均保留 |
| [重新聚合后入库](pipeline/regenerated.json) | 从相同原始请求与摘要再次构建聚合，只替换目标行 | 三态均保留 | 三态均保留 |
| [完整批次重新选择](pipeline/selectedRuns.json) | 移除原运行整批旧点，放入当前工件选择与入库代码从该 run 返回的全部行 | 三态均保留原测量并进入前沿 | 三态均改选重试，旧测量退出，新测量进入前沿 |

**#440062 的替换发生在工件选择阶段。** 两件不同的原始摘要在同一来源运行对应相同的 MI355X、ATOM、FP4、TP4、并发 8、offload 配置。只改旧摘要标记时，整批模式在三态下均选了较新工件。两条测量都能构成此前日期的系列内前沿。新工件的 ATOM 系列面积为 1,183,728.576，仍高于竞争 SGLang，双筛后仍有 6 个点。新值不能归给生产 ID `#440062`。该替换解释了为什么今天整批处理无法重现旧值，其中没有证据表明布尔标记发挥了拦截作用。

| 来源运行 31765309673，同槽位 | 发布记录 #440062 的原测量 | 整批回放选到的新测量 |
|---|---:|---:|
| [原始摘要工件](pipeline/inventory.json) / 聚合工件 ID | [9210205845](upstream/archives/9210205845.zip) / 9210205002 | [9211896755](pipeline/archives/9211896755.zip) / [9211895828](pipeline/archives/9211895828.zip) |
| 原始工件创建时间（UTC） | 08-14 06:37:13 | 08-14 07:51:52 |
| 工件本来的标记 | false | true |
| 完成请求 / 时长（秒） | 842 / 2401.23881 | 1046 / 3608.22158 |
| 输入 / 生成 token 总量 | 112,439,468 / 704,779 | 156,309,841 / 1,130,257 |
| x / y | 69.930070 / 10015.67539 | 74.294205 / 9651.09687 |

`#439301` 整批重新选择后，7 个点的投影与原视图一致，目标的 130 个完成请求、3675.18519 秒时长及 token 总量均吻合。它提供了**即使不单独指定旧件，当前代码仍可让标记为 false 的原测量进入正式图表前沿**的本地实例。

针对每个入库方法，先对照配置、精度、并发、offload 和 recipe 识别槽位，再用测量时长、完成请求数、输入和生成 token 总量辨认是否仍是原测量。原点 ID 只用于跨系统对照，临时数据库新分配的主键不会自动等于生产主键。整批中未能与原测量对应的行使用 9000000 起的模拟 ID，避免把重试的坐标记到历史 ID 上。没有向生产写入任何数据。

### 3. 当前代码、最新曲线与默认视图的区别

| 时间和参数 | #439301 | #440062 |
|---|---|---|
| 原日期，模型组全部 GPU、FP4+FP8、总吞吐，两项筛选 | 出现，模型组共 12 点 | 出现，模型组共 32 点 |
| 原日期，仅指定模型与 AgentX 场景，其他按视图 API 默认 | 出现，横轴 P90、纵轴每美元 token 数 | 出现，横轴 P90、纵轴每美元 token 数 |
| 无日期，固定总吞吐、SKU 与精度，关闭两项筛选 | 原 ID 不在 SQL 结果中 | 原 ID 不在 SQL 结果中 |
| **反事实**，让原批次在采集日排最新，限定原 SKU 与精度、总吞吐，两项筛选 | 保留，通过两项筛选 | 系列内前沿仍保留，SKU 最佳改由 `mi355x_mooncake-atom` 获得 |

**逐日解释。** 在模型组 49 个有新 AgentX 数据的日期中，从两个测量日开始逐个执行正式查询。按照当前代码回放，`#439301` 直到 9 月 22 日同系列被更新才退出 SQL 截面。`#440062` 在 9 月 13 日仍处于 ATOM 前沿，同日 SGLang 成为 MI355X 最佳系列，令目标不再通过双筛。9 月 19 日 ATOM 发布新曲线，旧点退出 SQL 截面。见 [transitions 明细](frontier/outcomes.json)。无日期查询返回 171 个模型组 AgentX 点，两个旧 ID 均不在其中。历史记录仍可由日期或精确运行查询读到。

**“默认”须说明入口。** `/views/inference` 只传模型时默认场景为固定 8k/1k，需显式选择 Agentic Traces。选择 AgentX 后默认 P90、两项筛选开启、纵轴 `y_tokensPerDollarH`，与此处的总吞吐视图不同。历史两日未传精度也解析为 FP4+FP8。最新 API 自动精度只选 FP4，网页的 GLM AgentX 精度预设是 FP4+FP8，故另测显式 FP4+FP8 的模型组视图。以上涉及当前代码查历史日期，不推断发布当日用户浏览器的初始选项。

**反事实单列。** 为回答“若同样的性能今天刚发布”，将历史同 run 全部点的测量日期和 run 排序时间置于 2026-12-05 23:59:59 UTC，其他运行保持不变，再执行无日期 GET。这样会替换同系列现有批次。该实验模拟排序条件，只能说明给定竞争数据时筛选如何响应，不构成新的 GPU 测量或实际发布日期。此时 `#439301` 在显式 FP8 下保留，若让 API 自动选 FP4 则不出现。`#440062` 的线内前沿和 SKU 胜者分离。将这项实验与原日期查询分开，能够隔离曲线新旧顺序的影响。

### 4. 正式代码与复现

1. **竞争集合。** [线上历史接口](https://inferencex.semianalysis.com/api/v1/benchmarks/history?model=glm5.2&benchmarkType=agentic_traces) 返回 549 个物理点、75 个工作流，覆盖 [同一展示名的两个模型键](https://github.com/SemiAnalysisAI/InferenceX-app/blob/3aa13aded9b8636c8c1ef3594f8a75303415ee7f/packages/constants/src/models.ts#L260-L270)。未观察到跨 run 携带的旧点。再取两个历史日期、精确 run 和最新截面的完整 `/benchmarks` 行，恢复 `history` 接口省略的延迟统计。仅从已有公开记录重建竞争数据，未批量重新执行其他 GPU 工作负载。还原 config、运行、公开测量行，保留原日期和运行开始时间。无法从行得知的 workflow conclusion 用非空占位值 `published` 表示公开资格，未推断真实作业成功状态。6 个未展示来源 URL 的运行，其编号来自 [公开 reproduce 元数据](frontier/public/anonymous-runs.json)。两个目标历史日期前没有这类运行。
2. **数据库查询。** 在独立 PostgreSQL 17.11 集群执行 App 的 29 个正式迁移，由 [曲线行触发器](https://github.com/SemiAnalysisAI/InferenceX-app/blob/3aa13aded9b8636c8c1ef3594f8a75303415ee7f/packages/db/migrations/023_benchmark_curve_run_lines.sql#L22-L68) 和 [事务提交时的发布触发器](https://github.com/SemiAnalysisAI/InferenceX-app/blob/3aa13aded9b8636c8c1ef3594f8a75303415ee7f/packages/db/migrations/028_published_benchmark_state.sql#L180-L205) 生成发布状态。AgentX [曲线的替换范围](https://github.com/SemiAnalysisAI/InferenceX-app/blob/3aa13aded9b8636c8c1ef3594f8a75303415ee7f/packages/db/migrations/014_agentic_curve_snapshots.sql#L1-L17) 包含模型、硬件、框架、精度和场景，合并同一曲线内的多种 offload 与拓扑。[按日期选最近运行与精确运行](https://github.com/SemiAnalysisAI/InferenceX-app/blob/3aa13aded9b8636c8c1ef3594f8a75303415ee7f/packages/db/src/queries/benchmarks.ts#L268-L325)和[无日期最新点查询](https://github.com/SemiAnalysisAI/InferenceX-app/blob/3aa13aded9b8636c8c1ef3594f8a75303415ee7f/packages/db/src/queries/benchmarks.ts#L379-L459)均实际执行。
3. **直接运行 API。** 使用 `NextRequest` 调用原版 [图表 GET](https://github.com/SemiAnalysisAI/InferenceX-app/blob/3aa13aded9b8636c8c1ef3594f8a75303415ee7f/packages/app/src/app/api/v1/views/inference/route.ts#L349-L398) 与 [数据 GET](https://github.com/SemiAnalysisAI/InferenceX-app/blob/3aa13aded9b8636c8c1ef3594f8a75303415ee7f/packages/app/src/app/api/v1/benchmarks/route.ts#L12-L25)，不替换数据库查询、精度选择、映射、Pareto 或 SKU 算法。图表路由[读取数据库并构建系列](https://github.com/SemiAnalysisAI/InferenceX-app/blob/3aa13aded9b8636c8c1ef3594f8a75303415ee7f/packages/app/src/app/api/v1/views/inference/route.ts#L181-L244)，按场景[去重、选择 GPU、计算坐标](https://github.com/SemiAnalysisAI/InferenceX-app/blob/3aa13aded9b8636c8c1ef3594f8a75303415ee7f/packages/app/src/lib/views-api/series.ts#L275-L341)，[按系列、精度、日期、角色计算前沿并应用双筛](https://github.com/SemiAnalysisAI/InferenceX-app/blob/3aa13aded9b8636c8c1ef3594f8a75303415ee7f/packages/app/src/lib/views-api/series.ts#L374-L450)。[有效横轴条件](https://github.com/SemiAnalysisAI/InferenceX-app/blob/3aa13aded9b8636c8c1ef3594f8a75303415ee7f/packages/app/src/lib/charts/chart-utils.ts#L483-L489)为有限正数，[此处使用的 Pareto 扫描](https://github.com/SemiAnalysisAI/InferenceX-app/blob/3aa13aded9b8636c8c1ef3594f8a75303415ee7f/packages/app/src/lib/charts/chart-utils.ts#L513-L540)会删除被支配点。[SKU 选择](https://github.com/SemiAnalysisAI/InferenceX-app/blob/3aa13aded9b8636c8c1ef3594f8a75303415ee7f/packages/app/src/components/inference/utils/best-series-per-sku.ts#L324-L371)和[面积计算](https://github.com/SemiAnalysisAI/InferenceX-app/blob/3aa13aded9b8636c8c1ef3594f8a75303415ee7f/packages/app/src/components/inference/utils/best-series-per-sku.ts#L419-L470)使用坐标，未读取原始摘要标记。网页精度依据[模型预设](https://github.com/SemiAnalysisAI/InferenceX-app/blob/3aa13aded9b8636c8c1ef3594f8a75303415ee7f/packages/app/src/lib/catalog/data-mappings.ts#L385-L397)与[筛选状态](https://github.com/SemiAnalysisAI/InferenceX-app/blob/3aa13aded9b8636c8c1ef3594f8a75303415ee7f/packages/app/src/providers/GlobalFilterContext.tsx#L558-L583)，纵轴可查[默认项](https://github.com/SemiAnalysisAI/InferenceX-app/blob/3aa13aded9b8636c8c1ef3594f8a75303415ee7f/packages/app/src/components/inference/metric-registry.ts#L475-L475)。
4. **逐点对照。** [本地脚本](frontier/replay.ts)先对原公开行建立基线，30 次对照覆盖 26 条不同 URL。数据 GET 校验**整个**模型组 AgentX 点 ID 集合。图表 GET 逐点比对 ID、坐标、并发、系列、两个筛选标记，并核对生效精度、轴及方向。随后替换待测行或整个运行，重复同一批查询，断言三态投影一致。在此限定范围内，本地原版代码的基线与线上逐点一致。线上实际部署 SHA、历史当天的缓存和浏览器会话均不可由结果相等推定。

```bash
# 在案例目录执行。使用已保存的三组 pipeline 入库输出和公开竞争数据。
out=$(mktemp -d)
bash frontier/run.sh "$out" "$PWD/pipeline"
python3 frontier/check.py "$out"
# 可选，在已安装 Playwright 和 Chromium 的环境检验离线交互
python3 frontier/check.py "$out" --browser
# 打开 "$out/explore.html" 可切换场景与布尔标记。
```

需要 Git、PostgreSQL 17 客户端与服务端、Python 3、App 清单固定的 Bun 1.4.4。可用 `BUN_FOR_FRONTIER` 指定其绝对路径。默认从本地 Bun 缓存安装锁定依赖，首次备依赖可设置 `OFFLINE=0`。脚本使用临时目录、随机本地端口，执行完清除数据库与临时工作树。公开数据原文以压缩 JSON 留存，脚本读取前核对解压后的 SHA-256。需要另取线上快照时运行 `python3 frontier/capture.py "$out/public"`，然后用 `PUBLIC_FRONTIER_SNAPSHOT="$out/public"` 指定其绝对路径。网站更新可能改变最新截面，冻结结果以本次 [采集清单](frontier/public/http.json) 为准。
