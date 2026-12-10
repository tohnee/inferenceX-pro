# AgentX 入库修复与七个历史反例的回归

2026 年 12 月 6 日 · 以上一轮三仓提交为基线 · 本地 PostgreSQL 17.11 · 未连接生产库

[逐点对照 CSV](regression/points.csv) · [前沿交互图](frontier/explore.html) · [InferenceX 补丁](patches/InferenceX.patch) · [App 补丁](patches/InferenceX-app.patch) · [复核脚本](verify.sh)

## 核心结论

**【已证实事实】只提交七个原生标为 `false` 的测量时，旧代码写入 7 个，补丁写入 0 个。** 对每个原件只把标记改成 `true` 或删除字段，两组都仍能写入 7 个。回执将删除字段的情况记录为 `null`。恢复五个源运行的完整批次后，七个目标槽位中有 **3 个写入原生有效的重试，4 个不写入**。旧代码在这 4 个槽位写入过无效原件。所有结果都来自隔离重放，线上历史点保持原状。

这里的“原生”指历史工件原本携带的判定。七个反例中，六个原因为 `insufficient_profile_metric_coverage`，#445010 为 `run_cancelled`。沿用[上次重放](../agentx-current-replay/report.html)的代码提交和[原件身份](../agentx-validity-history/report.html)，用当时的判定检验传递与入库。部分旧日志按更新后的 harness 阈值可通过，重新评分会改变待检验的问题。

## 七个点的去向

七个历史 ID 用来定位原测量。表中“槽位”指软件以配置、基准类型、输入与输出长度、并发、offload 模式及配方指纹识别的同一测试条件。替代测量有独立的工件与本地主键。以下比较使用未改动的源工件，吞吐单位为 token/s/chip。

|历史 ID|只提交原件，修复前 → 后|完整批次，修复前 → 后|修复后完成请求|修复后吞吐|
|---|---|---|---:|---:|
|#439242|写入 → 拒绝|有效重试 → 同一重试|655|2,977.17510|
|#439301|写入 → 拒绝|无效原件 → 无记录|—|—|
|#439555|写入 → 拒绝|无效原件 → 无记录|—|—|
|#439560|写入 → 拒绝|无效原件 → 无记录|—|—|
|#439567|写入 → 拒绝|无效原件 → 无记录|—|—|
|#440062|写入 → 拒绝|有效重试 → 同一重试|1,046|9,651.09687|
|#445010|写入 → 拒绝|有效重试 → 同一重试|2,543|11,984.78628|

[逐点清单](regression/points.csv)、[修复前试验](regression/before/trials.json)、[修复后试验](regression/after/trials.json)和[逐行写入回执](regression/after/receipts.jsonl.gz)可交叉核对。下游走官方准备、入库、覆盖规则、查询及回执检查，各阶段退出码单列。下载服务由本地已校验的工件归档替代。

### #445010 能否回退

**能。** 历史批次中的有效副本本来就较新。只调换两份逐任务聚合的上传时间，保持两个测量的内容和整批文件不变，才会暴露排序缺陷。旧代码选取消的副本（1 次完成，吞吐 0），修复后选有效副本（2,543 次完成，吞吐 11,984.78628）。使用有行内 `run_attempt` 的新聚合，也检验了较高尝试号无效的情况。把两份都设为 `false` 后，两份逐任务记录均被拒绝，原整批文件里的两个对应行均被跳过，并发 24 的槽位为空，另外 8 个测点仍入库。详见[完整对照](regression.md)。

### #439301 和 #440062 的前沿有何变化

在 [GLM-5.2/5.3 的 549 个历史点、75 个运行](frontier.md)中，用正式 GET 处理器重放，固定原日期与同 GPU、精度，启用系列最优和每 SKU 最佳。**#439301** 在完整批次里没有合格替代，前沿从 `[439298, 439299, 439301]` 变为 `[439298, 439299]`。**#440062** 单独提交无效原件时，前沿从 6 点变为 5 点。恢复整批后，修复前后均选中 1,046 请求的有效重试，前沿仍为 6 点。两组固定原件退出时均无其他点补位。无日期的最新截面本来就没有这两个旧点。可在[交互图](frontier/explore.html)切换输入范围和三态。

## 两个补丁改变的规则

|环节|实施规则|
|---|---|
|评分与聚合|[harness 已产生两个字段](upstream.md)，保持评分阈值不变。InferenceX 将原始 `metadata` 中的布尔判定和字符串原因列表写到每个聚合行的顶层，收集整批时保留各份候选。|
|兼容与排除|[App](app.md) 检查聚合，并读取能可靠配对的原始汇总。任一来源明确为布尔 `false` 就排除，冲突时 `false` 优先。原因合并去重，并保留来源。缺失、`null` 和非布尔值均不推断为有效。没有可用布尔判定时为未知，仍须通过已有校验。|
|重试排序|先排除无效行，再按原有顺序在合格副本中选择。未知行可参与排序，较新的未知副本也可能替代较早的 `true`。多并发文件按行处理。|
|整批去重|逐任务行即便被拒绝，其可识别的槽位仍由逐任务来源占据。整批文件中同槽位的行不能绕过拒绝或覆盖重试。没有逐任务对应项的独立槽位仍按该行判定处理。|
|入库回执|[`agenticSubmissions[]`](worktrees/InferenceX-app/packages/db/src/etl/ingest-receipts.ts#L10-L29) 记录路径、聚合成员 SHA-256、对象序号、并发、判定、原因、证据来源及去向。`written` 在数据库 upsert 成功后记录。没有 AgentX 行时维持原回执格式。[工作流](worktrees/InferenceX-app/.github/workflows/ingest-results.yml#L358-L365)增加留存 JSON 回执的步骤。|

没有数据库迁移，保留现有数值指标、图表算法和 API 契约。新字段用于资格判定和审计。拒绝一条测量不会自动令整个运行失败，其他检查仍独立执行。聚合端和入库端分别位于本地 `codex/agentx-validity-fix` 分支，原仓库默认分支未变。[版本清单](versions.json)记录两份补丁的基线、提交、树、文件和 SHA-256，harness 沿用基线且未改动。

## 校验结果

[独立复跑](checks/validation.txt)从基线加导出的补丁构建代码。每版 85 次临时数据库试验，得到 87 条测点对照，同一次源运行包含三个目标点。每版全部 20 份结构化结果与回执和首次运行一致，图表的完整投影也一致。五次原生批次的总入库记录从 45 行降至 41 行，其余 41 行的指标保持不变。[全部实验 CSV](regression/experiments.csv)和[汇总 JSON](regression/summary.json)保留了三态与排序对照。

- [上游](upstream.md)对 8 份汇总（七个原件和 #445010 有效副本）按三态、两个版本重聚合，共 48 次。10 个新增断言从失败变为通过，209 项 AgentX 结果测试通过。上游全量测试在本机有 4 项矩阵测试遇到 `os.killpg` 权限错误，未修复基线亦复现相同失败。其余 4,120 项通过，6 项跳过，另有 499 个子测试通过。功耗模型套件 401 项通过。
- [App](app/native-tests.txt)的 15 项新增筛选断言在基线均失败。补丁后数据库套件 1,856 项通过。回执专项也完成[失败](checks/receipt-red.log)和[通过](checks/receipt-green.log)两次运行。工作区类型检查所用的库配置下，DB 类型检查通过。独立 DB 配置缺 DOM 库，两个版本均有相同的 5 项诊断。未运行全站 Cypress。
- 离线交互图已在 390 和 1,280 像素宽度实测。使用真实代码查询历史日期和默认视图，但未测试线上缓存与生产页面。

## 局限与兼容边界

- **原件缺失或配对有歧义。** 如果旧聚合未带判定，又无法唯一对应原始汇总，继续按未知处理，保留历史可读性。仅有未标记的旧逐任务聚合时，七个都能写入，回执的 `submission_valid` 均为 `null`。原始判定已经丢失的场景无法保证排除历史无效测量。若独立原因列表仍在，不用它推断真假。
- **非空数据库。** 对 #439301 先用旧代码入库，再提供无效原件和未标记整批副本。[旧代码](checks/populated-before.json)更新了已有行，[补丁](checks/populated-after.json)没有更新该行，PostgreSQL 的行位置、事务号和指标摘要均保持不变。已有记录仍存在。上述前沿变化以重建目标运行的候选集为前提。
- **备份恢复。** GCS 恢复有独立的读取路径。只安装主补丁时，恢复这七对历史聚合和原始 ZIP 仍会写入七个旧行。需要从备份恢复的使用方可额外应用[可选补丁](optional-gcs/restore.patch)，其[实测结果](optional-gcs/README.md)为七个原件均被拒绝。主补丁覆盖正式 CI 入库。
- **验证范围。** 使用公开历史归档、本地数据库与正式代码。没有启动 GPU、远端 Actions、线上部署、缓存失效或生产删改。结果适用于这些工件和固定代码。回执中 `written` 仅表示该次 SQL 写入成功，具体是否可见还取决于查询与筛选。前沿按历史快照保留其他运行的竞争点，详见[图表实验](frontier.md)。

## 复现与应用

在本案例目录运行以下命令。验证使用前两份案例已有的归档、固定提交和依赖缓存，各轮数据库在本机新建后销毁，不读取生产连接配置。

```bash
bash verify.sh            # 核对封存证据、补丁与 Git 树、逐点结果和前沿
bash verify.sh --full     # 重新聚合、分别重放两个版本、查询图表并测试备份恢复
bash checks/receipt.sh    # 单独重现回执测试先失败后通过
```

需要 Python 3.11+、Git、Bun 1.4.4、PostgreSQL 17 工具、jq、unzip 和本地缓存。浏览器校验另需 Playwright、Chromium、markdown-it-py 和 beautifulsoup4，见[依赖版本](../../reports/tools/reader-requirements.txt)。完整复现需解压较大日志，请预留至少 15 GB 临时空间，可用 `JOBS=1` 降低峰值需求。[上游测试](upstream.md)和[入库测试](app.md)另附原生套件运行方法。两个仓库的工作树已经包含补丁，若需移植到其他本地副本，按[基线](versions.json)分别执行 `git apply --check <对应补丁>` 和 `git apply <对应补丁>`。建议先升级 App，再升级 InferenceX，回滚时顺序相反。版本交叉测试中，仅升级聚合端时，旧 App 仍接受无效行，还会把新标记当成数值指标。两端都升级后，监控回执中的拒绝与未知比例。历史数据若要修订，应单独列出受影响测点和有效替代件，并核对前沿变化。


---

## 聚合端补丁与真实工件回归

**【已证实事实】修复后，原始摘要中的有效性和原因在聚合后仍可读取。** 7 个历史反例原样重建得到 7 个 false，#445010 第二次成功尝试原样重建得到 true。8 个候选均生成了聚合文件。各自改变标记为 true、false、缺失，在基线与补丁上共运行 48 次真实聚合。**修复只改变两个顶层字段，原有指标、配置和尝试号保持不变。** 生成和收集阶段保留候选及证据，正式写入前的逐行选择交给 App。见[数据库回归](regression.md)和[前沿回放](frontier.md)。

### 改动位置与字段语义

[InferenceX 生产补丁](patches/InferenceX.patch)基于 [main 的固定提交 86b4838](https://github.com/SemiAnalysisAI/InferenceX/tree/86b4838bee9107d22b839914aee3bf01a3b823d7)，本地提交 `0251afebf1efd906478c4b74f8dd906d71fcf334`。只修改 [AgentX 聚合构造器](worktrees/InferenceX/inferencex-e2e/infx/results/agentic/__init__.py#L259-L275)和[对应测试](worktrees/InferenceX/inferencex-e2e/infx/tests/results/agentic/test_process_agentic_result.py#L2525-L2555)。[基线构造器](https://github.com/SemiAnalysisAI/InferenceX/blob/86b4838bee9107d22b839914aee3bf01a3b823d7/inferencex-e2e/infx/results/agentic/__init__.py#L259-L266)仅从原始 metadata 透传数据集，导致后续行失去提交判定。修复后，字段在聚合顶层即可供逐任务文件和整批文件消费者读取。无需改动 Harness、重新测量 GPU 或更新任何数据库表。

| 原始摘要的 metadata | 聚合行顶层 | 对候选的意义 |
|---|---|---|
| `submission_valid=false` | JSON 布尔 false | 明确无效，App 在选择重试之前排除 |
| `submission_valid=true` | JSON 布尔 true | 有效性已知，仍须通过既有检查 |
| 无键、null、其他类型或无 metadata | JSON null | 有效性未知，保留旧件可用性，回执可区分 |
| `submission_invalid_reasons` 是数组 | 原数组中的字符串，保持顺序 | 独立透传原因，不用它推断布尔值 |
| 原因缺失或不是数组 | `[]` | 没有可用原因 |

数字 0 和字符串 `"false"` 不会被强转为布尔值。按需求，唯一直接排除的状态是 JSON 布尔 false。原因存在而标记缺失时仍为未知。保留原因使单字段对照成立，也方便核查输入中的矛盾。旧的聚合行没有这些键时，App 可按同工件后缀与并发绑定原始摘要。两边都没有可确认的布尔值时记录未知。既有聚合与配套原件冲突时，任一明确 false 即拒绝。

### 为什么保留无效候选

[评分入口](https://github.com/SemiAnalysisAI/InferenceX/blob/86b4838bee9107d22b839914aee3bf01a3b823d7/inferencex-e2e/infx/bench/agentic/run.py#L167-L187)先写聚合，再返回作业状态。[单节点](https://github.com/SemiAnalysisAI/InferenceX/blob/86b4838bee9107d22b839914aee3bf01a3b823d7/.github/workflows/benchmark-tmpl.yml#L413-L429)和[多节点](https://github.com/SemiAnalysisAI/InferenceX/blob/86b4838bee9107d22b839914aee3bf01a3b823d7/.github/workflows/benchmark-multinode-tmpl.yml#L453-L465)在失败时也可上传结果。保留这些文件能追踪拒绝依据，并让下游知道哪些槽位已经有逐任务判定。如果在聚合端直接丢弃无效行，只有旧的整批副本留下，后续就缺少识别该槽位的证据。

当前[单节点工件名](https://github.com/SemiAnalysisAI/InferenceX/blob/86b4838bee9107d22b839914aee3bf01a3b823d7/.github/workflows/benchmark-tmpl.yml#L277-L284)和[多节点工件名](https://github.com/SemiAnalysisAI/InferenceX/blob/86b4838bee9107d22b839914aee3bf01a3b823d7/.github/workflows/benchmark-multinode-tmpl.yml#L294-L300)都包含 `github.run_attempt`，过长时[以完整名称计算散列后截短](https://github.com/SemiAnalysisAI/InferenceX/blob/86b4838bee9107d22b839914aee3bf01a3b823d7/inferencex-e2e/infx/results/result_filename.py#L9-L29)。[收集入口](https://github.com/SemiAnalysisAI/InferenceX/blob/86b4838bee9107d22b839914aee3bf01a3b823d7/inferencex-e2e/infx/results/collect_results.py#L6-L22)将各目录里的 JSON 依次拼接，不按尝试择优。本地用 8 个原生工件分别在两个版本执行真实收集，两版都保留 8 行和 #445010 的两个尝试。补丁下标记为 7 个 false 和 1 个 true。另一端的 App 准备阶段还有独立的去重逻辑，需同步修复，否则可能在读到标记之前丢掉有效旧副本。若上传服务已经覆盖或删除原包，本补丁无法恢复未下载的字节。

### 真实输入与对照方法

[回放脚本](upstream/replay.py)用 `git archive` 在临时目录取固定基线，并对第二份快照应用独立补丁。原始 ZIP 来自[上轮七例](../agentx-current-replay/upstream/results.json)和 [#445010 成功重试 #11874120780](../agentx-current-replay/retry/archives/11874120780.zip)。核验原始 ZIP 的 SHA-256 后读取摘要、请求日志、服务器指标以及存在的服务器日志。每份输入仅改变标记字面量或删除该键，原始无效原因和其他数据不动。7 个原件的三态摘要哈希与上轮一致。真实 CLI `infx.results.agentic.process_agentic_result` 在每个版本执行 24 次。补丁的聚合行移除两个新键后与基线对照，逐点结果见[基线](upstream/before.json)、[修复](upstream/after.json)、[七点聚合](upstream/aggregates.json)和[重试聚合](upstream/retry-aggregates.json)。

这里读取的是历史 Harness 的真实结论。#439301 的旧摘要明确写 false，尽管当前 Harness 按已放宽的规则重判会通过，本补丁保留当年的标记。#445010 的成功重试原生没有无效原因，若把它改为 false 做反事实实验，原因数组仍为空。未从真实原件中推断或伪造新原因。重建环境与[上轮](../agentx-current-replay/upstream.md)一致，缺少精确主机内存和外部语料推导的预期输出长度。对比采用同一输入和环境，不会把这些差异计入补丁效果。

### 测试与复现

| 测试 | 实际结果 |
|---|---|
| 10 个生产端契约用例 | [未改基线 10 个失败](upstream/tests/red.log)，均缺字段。[修复后 10 个通过](upstream/tests/green.log) |
| AgentX 结果处理目录 | [209 个通过](upstream/tests/agentic.log) |
| 上游 CI 的 infx、CollectiveX、OperatorX、UBenchX | [4,120 个通过、4 个失败、6 个跳过，另有 499 个子测试通过和 4 个警告](upstream/tests/full.log) |
| Power Model 测试 | [401 个通过](upstream/tests/power.log) |
| Ruff | 修改的生产模块通过检查与格式验证 |

完整 CI 在 macOS 26.5.1 / Python 3.12.1 的四个失败均涉及[进程组清理](https://github.com/SemiAnalysisAI/InferenceX/blob/86b4838bee9107d22b839914aee3bf01a3b823d7/inferencex-e2e/infx/matrix/revision.py#L276-L284)的 `os.killpg` 返回 `PermissionError`。在未改的固定基线上[重跑相同四项](upstream/tests/baseline-1.log)也全部失败，另一次重跑其中一项偶尔通过。两个测试文件的具体用例如下。

- `test_revision.py::test_batch_generation_raises_the_generators_own_failure`
- `test_revision.py::test_batch_generation_fails_like_each_run_when_an_import_writes_to_stdout[False]`
- `test_revision.py::test_batch_generation_fails_like_each_run_when_an_import_writes_to_stdout[True]`
- `test_changed.py::test_a_base_with_the_same_code_and_recipes_still_reports_every_difference`

在案例目录执行 `bash upstream/verify.sh` 即可复查全部真实输入，两版重建后逐字节核对归档。仅需 Python 3.11+ 和 git，以及之前的本地仓库及工件。执行 `bash upstream/test-producer.sh` 可复现失败到通过的测试过程，需本地提交的工作树、uv 缓存和 Python 3.12。加 `--full` 可运行两个完整 CI 测试命令，上述四项在本平台可能导致非零退出。脚本不变更线上数据，也不会推送提交。


---

## App 怎样在选重试前排除无效测量

**【已证实事实】本地补丁把 AgentX 的有效性检查放在两次可能丢掉旧副本的操作之前。** 下载阶段保留候选，读取阶段先判断每一行是否明确为 `false`，然后用现有的 attempt、时间和工件 ID 规则选重试。被拒绝行仍为对应测点保留身份，整批里同键的旧行无法补回。字段未知继续参与原来的发布流程，回执保留 `null`。不增加数据库列，不改已有生产记录。

基线为 [App `3aa13ade`](https://github.com/SemiAnalysisAI/InferenceX-app/commit/3aa13aded9b8636c8c1ef3594f8a75303415ee7f)，本地提交为 `b219002268eec783f471365758efb3a05498cda3`。以下源码链接指向[独立工作树](worktrees/InferenceX-app/docs/ingesting-runs.md)。[可移植补丁](patches/InferenceX-app.patch)可用于不持有本地提交的同一基线。七例真实工件的前后对照见[主报告](README.md)，本节说明实现与兼容边界。

### 1. 三态按每一行判定

输入包括聚合行顶层和确切配套的原始 `profile_export_aiperf.json` 中的 `metadata`。只接受 JSON 布尔值。不存在、`null`、字符串和数字均不提供布尔证据。原因仅接受数组中的字符串，按照聚合、原始汇总的顺序合并并去重，缺失时保留空数组。原因文本不自行改变布尔判定。[解析与路径选择](worktrees/InferenceX-app/packages/db/src/etl/agentx-submission.ts#L22-L89)执行下表。

| 聚合判定 | 原始判定 | 最终判定 | 后续处理 |
|---|---|---|---|
| false | 任意 | false | 拒绝 |
| 任意 | false | false | 拒绝，包含聚合明确为 true 的冲突 |
| true | true 或未知 | true | 进入已有检查 |
| 未知 | true | true | 旧聚合由原始汇总补全 |
| 未知 | 未知或原始汇总不可关联 | null | 维持历史资格，保留未知 |

**原始汇总必须属于这份候选。** 对 `bmk_agentic_<suffix>` 的单点，查找 `agentic_<suffix>` 下的摘要。优先选 `conc_<N>/`，然后看根目录。两种布局中依次看 `aiperf_artifacts/`、`trace_replay/`、当前目录，因此新旧导出同时存在时优先原始 aiperf 汇总。核对可用的 `input_config.phases[].concurrency`。同目录同并发有多行时不配对。未标明并发的根摘要仅限目录中只有一行时使用。不能跨后缀、跨整个运行借其他测量的布尔值。预期位置的 JSON 损坏会使该次读取报错，避免把解析错误当成普通缺失。整批行只读自身显式标记。

### 2. 从下载到 SQL 的四道检查

| 顺序 | 行为与原因 | 实现 |
|---|---|---|
| ① 下载前保全候选 | 手工下载保留不同 runner 的 AgentX 后缀。对于源运行中多次上传且名称完全相同的 `bmk_agentic_*` 或 `agentic_*`，按各自的 GitHub 工件 ID 分开解压，同一个名称也不会在查看内容前只挑最新。新生产者的名称带 attempt。对历史同名上传，没有证据建立一一对应时不配对其 raw，仍读各聚合自身的声明。 | [临时目录命名](worktrees/InferenceX-app/packages/db/src/lib/agentic-upload-plan.ts)、[CI 计划](worktrees/InferenceX-app/packages/db/src/lib/ci-artifact-preparation.ts#L27-L47)、[手工下载](worktrees/InferenceX-app/packages/db/src/lib/github-artifacts.ts#L31-L51) |
| ② 原始判定进入行级决策 | 判断对象包含判定、原因、来源、原始摘要路径。明确无效时清空 `mapped`，保留用于比较的 `identity`。对于已被零成功或失败状态拒绝的无效行，额外计算测点键，只用于阻止整批覆盖，不会变成可写行。共享 mapper 对直接调用者也拒绝显式 false，避免布尔与原因进入数值指标。 | [读取与排除](worktrees/InferenceX-app/packages/db/src/etl/benchmark-artifacts.ts#L50-L115)、[直接映射](worktrees/InferenceX-app/packages/db/src/etl/benchmark-mapper.ts#L152-L173) |
| ③ 在剩余候选中选重试 | 只有仍可映射的行参与重试排序。已知有效和未知同属候选，未知若更新仍可能胜出。混合并发工件若因无效行让一部分并发需要回退，则在解压根目录写临时 `agentx-retry-selection.json`，只排除被替代的行，保留文件原件、SHA 和有效邻点。普通完整重试继续移除被完全替代的旧目录。 | [排序与按行保留](worktrees/InferenceX-app/packages/db/src/etl/retry-copies.ts#L69-L166) |
| ④ 阻止整批补写 | 测点键由配置、基准类型、ISL、OSL、并发、offload 和配方指纹组成。逐任务行的身份即使被拒绝也为该键保留位置。同键 `results_*` 跳过，其余测点照常。所有逐任务副本都无效时该键写入零行。只有整批、没有逐任务证据时依该行自己的三态判断。 | [测点键](worktrees/InferenceX-app/packages/db/src/etl/benchmark-artifacts.ts#L10-L22)、[逐任务占用](worktrees/InferenceX-app/packages/db/src/etl/retry-copies.ts#L43-L54)、[摄取分支](worktrees/InferenceX-app/packages/db/src/ingest-ci-run.ts#L577-L626) |

**为什么需要单独保留被拒行的身份。** 如果只在 mapper 中返回空值，默认的占用键集合看不见这条逐任务行。后续整批缺少原始标记时就会被当成普通旧点写入。这里把“没有可写值”与“已经知道该键有逐任务候选”分别表示。对一个运行只判定它自己的工件，测点键与既有重试逻辑一致。新的备用选择也不会绕过功耗、删除名单、模型映射等独立规则。

### 3. 回执能证明什么

[摄取循环](worktrees/InferenceX-app/packages/db/src/ingest-ci-run.ts#L577-L615)为进入读取阶段的每个 AgentX 对象记录 `path`、`sha256`、`objectIndex`、`concurrency`、`submission_valid`、`submission_invalid_reasons`、`source` 和 `raw_summary`。来源为 `aggregate`、`raw`、`both` 或 `unknown`，SHA 是聚合 JSON 成员的摘要。决定包含 `submission_invalid`、`superseded`、`covered_by_per_job`、`not_written` 或 `written`。有效或未知的候选还要经历后续的配置解析与 SQL 写入，最终回执在[数据库写回位置](worktrees/InferenceX-app/packages/db/src/ingest-ci-run.ts#L686-L768)更新。准备阶段已经整个删除的普通旧重试可在准备日志查看，逐行回执覆盖进入摄取阶段的候选，被拒绝的无效候选始终保留供审计。

[数据库写入回执](worktrees/InferenceX-app/packages/db/src/etl/ingest-receipts.ts)为版本 1 增加可选字段，非 AgentX 旧消费者仍可按原有字段读取。[工作流](worktrees/InferenceX-app/.github/workflows/ingest-results.yml#L350-L364)在检查写入后以 `database-writes-<source-run-id>` 保留该文件。测试仅在本地生成回执，未触发该工作流的上传步骤，未调用生产发布或改动线上数据。

### 4. 验证与复现

在本案例目录运行 [app/test.sh](app/test.sh)。需要 Git、tar 和与该工作区匹配的 Bun 1.4.4，可通过 `BUN=/absolute/path/to/bun` 指定。默认离线使用 Bun 的依赖缓存，首次安装可设置 `ONLINE_INSTALL=1`。脚本在临时目录导出干净基线，应用最终补丁，按官方锁文件只安装 DB 工作区依赖，并在退出时清理。无需连接外部数据库。

```sh
bash app/test.sh
```

| 核验 | 观测 |
|---|---|
| 先写缺陷测试 | 初次 [9 条失败](app/red-retry.log)，实现后[对应文件 18/18](app/green-retry.log)。增加[同名、独立失败、双目录等 5 个边界](app/red-edges.log)和[邻点 attempt 污染](app/red-neighbor.log)后再次分别观测红灯。 |
| 成品补丁回放 | 在未修复基线上移入三个专项测试文件，原有 32 条通过，新加 15 条全部失败。应用补丁后原生 `packages/db` 套件 1,856/1,856 通过，覆盖 140 个文件。包括真实临时目录、混合并发、独立失败和 PGlite SQL 回执测试。见[原生命令记录](app/native-tests.txt)。 |
| 类型检查 | TypeScript 6.0.3 按工作区声明的 ESNext + DOM + DOM.Iterable 对 DB 无报错。直接使用 DB 子包自己的 tsconfig 时，基线与补丁都在 `telemetry-receipt.ts` 有相同的 5 条既存诊断，脚本逐字比较。 |
| 验证范围 | 此处运行 DB 工作区的完整原生命令。7 个真实点的 PostgreSQL 回放和前沿查询由[集成脚本](regression/run.sh)与[前沿实验](frontier.md)单独验证。未执行站点 Cypress UI 测试。 |

### 5. 兼容边界与建议

**【已证实事实】此补丁治理新输入。** 对已存记录不执行 `DELETE` 或历史回填。同名上传、缺失的原始包、没有明确对应关系的原始汇总，以及只有旧整批的缺字段行，均可能落入未知类。保留未知可继续读取旧基准，也意味着无法声称所有发布点都得到有效性肯定。旧生产者若将工件误用同一后缀且并发恰好一致，目录约定本身无法证明测量身份。未来应继续使用按 attempt 隔离的名称。

主补丁的原始汇总恢复适用于正式 CI 与手工下载的普通配套目录，没有专门遍历服务器日志的压缩内层。GCS 历史恢复脚本走独立的摄取路径，直接标为 false 的新聚合受共享 mapper 保护，只有原始包保留判定的旧聚合需[单独的 GCS 可选扩展](optional-gcs/README.md)。已有数据库间的复制也不会自动重判。若考虑回填，建议先把拒绝回执与现有点 ID 对照，区分保留、替换、撤回三类，再单独制定迁移计划。


---

## 数据库重放与重试选择

**【已证实事实】七份无效原件单独提交，补丁后全部被拒绝。保留每个运行的全部候选时，三个测试条件仍有有效结果，另四个留空。** 两种输入回答不同的问题。单独提交检验判定有没有传到数据库。完整批次还检验拒绝原件后是否选对重试，以及能否挡住旧批量文件中的副本。所有结论均来自本地数据库重放，测量本身沿用历史工件。

### 先区分原件与同条件的替代测量

[逐点清单](regression/points.csv)记录七个看板 ID 对应的原始 ZIP、逐任务聚合 ZIP、判定、原因、原始吞吐和最终吞吐。新数据库为入库行分配本地主键。判断是否恢复历史原件，要核对测试配置和数值。只看到同一并发度仍有点，无法判定写入了哪次测量。

|源运行 ID|原始看板 ID|完整运行写入行数，修复前 → 后|修复后原条件的结果|
|---|---|---:|---|
|31141585420|439242|5 → 5|仍选重试，吞吐 2,977.17510|
|31229823255|439301|7 → 6|没有合格替代|
|31558297538|439555、439560、439567|17 → 14|三个条件均没有合格替代|
|31765309673|440062|7 → 7|仍选重试，吞吐 9,651.09687|
|38451594384|445010|9 → 9|仍选重试，吞吐 11,984.78628|

吞吐单位为 token/s/chip。原生批次共写入 45 → 41 行。以运行去重计数，三条来自同一运行的测量只计一次批次。比较数据库读回结果时去掉本地生成的测点、配置和运行主键，其余 41 行逐字段相同。修复后七条被拒原件的回执均为 `submission_invalid`，聚合成员的 SHA-256 与[原件清单](../agentx-validity-history/matching/siblings/manifest.json)逐条一致。#439301 的运行少了一行，#440062 的运行保留有效重试，二者在图表上呈现不同结果，见[前沿分析](frontier.md)。

### 隔离同一个布尔字段的作用

[试验输入构建](regression/runner.py)在临时副本上替换原始汇总中唯一的 `metadata.submission_valid` 布尔值，或删除该键。以 JSON 解析和移除该键后的内容摘要检查其余字段一致。原始 ZIP、原因列表、请求数与延迟统计均保留。新格式聚合由[生产聚合器实际生成](upstream.md)。下面每组三态依次为原始 `false`、人工改成 `true`、人工移除字段，单元格为七个测试条件中写入的数量。

|试验名|送入准备阶段的测量材料|修复前|修复后|修复后判定依据|
|---|---|---|---|---|
|`database`|旧逐任务聚合与对应原始汇总|7 / 7 / 7|0 / 7 / 7|原始汇总|
|`regenerated`|新逐任务聚合与对应原始汇总|7 / 7 / 7|0 / 7 / 7|两份材料一致|
|`modern-only`|新逐任务聚合，省去原始汇总|7 / 7 / 7|0 / 7 / 7|聚合行顶层|
|`legacy-only`|旧逐任务聚合，省去原始汇总|仅未知 7|仅未知 7|无可用判定|

旧聚合配原始汇总的实验检验升级 App 后可否处理历史发布材料。只有新聚合的实验检验生产端传递的两个字段能否独立支撑判定。两条路径结果一致。删除标记时回执中的值为 `null`，其余可读到的原因仍保留。人工改为 `true` 时同样保留原来的原因，用来证明是否拒绝取决于明确的布尔值。人工干预仅用于定位行为，不能据此重新评价测量质量。对于原件和标记都已遗失的旧聚合，兼容策略允许未知继续走原有校验。这七个历史例子全部放行，量化了证据缺失带来的局限。

### #445010 的原生批次掩盖了排序缺陷

运行 38451594384 的并发 24 有两份测量。取消的那份，原始工件 11868038479、聚合 11868197219，只有 1 个请求完成，吞吐 0，判定 `false`，原因为 `run_cancelled`。有效的一份，原始工件 11874120780、聚合 11874035970，完成 2,543 个请求，吞吐 11,984.78628。有效工件原本较新，因此旧代码碰巧选中有效测量。以下对照在完整库存内有控制地修改排序信息或判定，批量工件的原始摘要保持不变。

|场景|输入变化|修复前并发 24|修复后并发 24|
|---|---|---|---|
|`selected`|保留原生顺序与判定|有效，2,543 次|有效，2,543 次|
|`swap-times`|只交换两份旧逐任务聚合的上传时间|取消，1 次|回退到较早的有效测量|
|`modern-swap`|新格式聚合，令无效测量尝试号为 2、有效为 1，同时交换上传时间|取消，1 次|回退到尝试 1|
|`modern-same-name`|在上一组基础上，两个原始工件同名，两个聚合也同名，工件 ID 各异|取消，1 次|通过行内判定回退到尝试 1|
|`both-false`|在原生顺序下将有效原件的标记改为 false，保留旧聚合与整批文件|2,543 次|无行，其他 8 行保留|
|`modern-both-false`|上组改用带判定的新逐任务聚合|2,543 次|无行，其他 8 行保留|
|`invert-flags`|原生顺序，两份原始标记互换，原因和性能值不变|2,543 次|写入人工标为 true 的 1 次完成测量|

`swap-times` 是对“较新无效能否回退”最直接的检验。两个测量的汇总和逐任务聚合内容均未修改。两份均无效时，[回执](regression/after/receipts.jsonl.gz)对该并发记录两次 `submission_invalid` 和两次 `covered_by_per_job`。后两条来自整批文件，其同条件副本不能填补被拒后留下的空位。只检查整批总行数会漏掉“用错误测量填回原条件”的情况，因此还逐条检查来源、判定、数值、写入决策与发布查询。最后一组说明补丁信任生产端的判定，无法识别被故意写错的 `true`。是否需要重新评价旧日志应另行决定。

### 试验分母与复核方式

每个版本有 85 次独立建库试验。上表单点组合占 70 次，五次完整原生运行与对 #439301、#440062 的四次额外标记干预占 9 次，#445010 六次人工对照占 6 次。一个原生运行有三个目标，因此每版产生 87 条目标观察，两版共 170 次独立试验、87 条配对比较。这是针对七个已知反例的回归集，不能推算线上无效率。

[运行脚本](regression/run.sh)从固定提交提取 App 对应包，修复版额外施加导出的补丁。Bun 1.4.4 在默认离线模式安装锁定依赖，PostgreSQL 17.11 仅监听本机。每次试验从已迁移的空模板创建独立数据库。复用[上次冻结的运行库存](../agentx-current-replay/pipeline.md)与本地下载适配器，逐次执行迁移检查、准备工件、入库、覆盖规则、数据库读回和写入回执检查。脚本在退出时停止临时数据库并清理其目录。数据库目标选用正式路径对应的代码分支，连接地址始终是本机。没有启动 GPU、提交 CI 作业或验证线上对象存储的实时状态。

在本案例目录运行以下命令。第一条检查已归档证据。第二条从两版代码重新运行数据库矩阵。完整前沿、非空库和其他验证见[总入口](verify.sh)。

```bash
python3 -B regression/check.py
bash regression/verify.sh
```

[87 条对照](regression/experiments.csv)与[汇总](regression/summary.json)便于筛选。完整记录包含[修复前各阶段退出码](regression/before/trials.json)、[修复后各阶段退出码](regression/after/trials.json)、[修复前回执](regression/before/receipts.jsonl.gz)、[修复后回执](regression/after/receipts.jsonl.gz)和[完整运行读回行](regression/after/selectedRuns.json)。[断言脚本](regression/check.py)校验每个目标在历史查询和最新查询中的可见性、指标、判定来源和决策，所有新回执中的 `written` 数均与实际写入行数对应。入库操作可以成功且写入零条测量，须查看逐行回执判断某条是否被拒。新建空库的结果不能解释已有无效行是否会消失，参见[非空库实测](checks/populated-after.json)。


---

## 排除无效候选后，两个历史图表前沿怎么变

[打开前后对照图](frontier/explore.html) · [18 行逐场景比较](frontier/comparison.csv) · [每种视图的增减集合](frontier/sets.json.gz) · [修复后所有竞争点的坐标](frontier/projections.json.gz) · [修复前的同口径坐标](../agentx-current-replay/frontier/projections.json.gz)

**【已证实事实】完整批次按原始标记回放，#439301 退出双筛前沿，#440062 的槽位仍由有效重试占据。** 两个原测量单独回放时，修复前 `false` 都能进入前沿，修复后都被拒绝。打开重试选择后，情况不同。MI325X 并发 2 没有其他副本，去掉 #439301 使前沿从 3 点缩到 2 点。MI355X 并发 8 有一个较新的原生 `true` 副本，修复前的整批回放就已经选中了它，修复后仍由它入选。**后一例的曲线外观几乎不变，回执里的拒绝记录才能表明旧件已被识别为无效。** 以下均为临时库内重建，历史生产记录保持原样。

### 1. 明确为 false 时，退出与补位的逐点结果

两例位于 GLM-5.2/5.3 模型组的 Agentic Traces 场景。横轴为 P90 用户速度，单位 tok/s/user。纵轴为每芯片总吞吐，单位 tok/s/chip。按 `date` 查询截至原测量日仍有效的曲线。筛选 GPU 基础型号和精度，纳入所有框架。双筛表示同时要求该点处于系列内前沿（`optimal=true`），其系列也要成为同 SKU 的最佳系列（`best=true`）。

| 测点及入库方式 | 修复前 → 修复后，SKU/精度候选数 | 修复前 → 修复后，双筛点数 | 谁退出，谁补位 |
|---|---:|---:|---|
| #439301，2026-08-08 MI325X FP8，固定旧件或重新聚合 | 7 → 6 | 3 → 2 | 原点退出，无新增 |
| #439301，同运行完整批次 | 7 → 6 | 3 → 2 | 只剩 #439298、#439299，无新增 |
| #440062，2026-08-19 MI355X FP4，固定旧件或重新聚合 | 17 → 16 | 6 → 5 | 原点退出，无新增，ATOM 仍是最佳系列 |
| #440062，同运行完整批次 | 17 → 17 | 6 → 6 | 两版都选择同一有效重试，前沿集合不变 |

**#439301 的完整运行只有一件被拒绝。** [来源运行](https://github.com/SemiAnalysisAI/InferenceX/actions/runs/31229823255) 共 7 个候选。修复后的回执对并发 2 记为 `submission_invalid`，其余 6 个均为 `written`。原点的坐标为 (20.712510, 778.46172)，两侧的 #439298 和 #439299 分别为 (16.78697, 813.031) 和 (27.08559, 688.241)。原点消失后，其他竞争者仍被两侧的点支配，未产生新前沿点。整个模型组该日期的 SQL 结果从 17 点变为 16 点，在仅设模型、AgentX 和日期的默认视图中从 12 点变为 11 点。

**#440062 要以测量身份判断。** [来源运行](https://github.com/SemiAnalysisAI/InferenceX/actions/runs/31765309673) 在同槽位有两次上传。单独回放旧件，原坐标 (69.930070, 10015.67539) 被移除，ATOM 余下 #440061、#440064、#440065、#440066、#440067。SGLang 的 10 个候选也参与比较。移除旧件后 ATOM 的前沿面积从 1,168,536.659 降至 1,146,848.470，仍超过 SGLang 的 780,849.841，故没有换框架。整个模型组的 SQL 结果从 47 点降到 46 点，默认 AgentX 视图从 32 点降到 31 点。

| 同是 MI355X、ATOM、FP4、TP4、并发 8 | 原 #440062 | 重试测量 |
|---|---:|---:|
| 原始摘要工件 / 配套聚合工件 | 9210205845 / 9210205002 | 9211896755 / 9211895828 |
| 生成作业 | [尝试 1](https://github.com/SemiAnalysisAI/InferenceX/actions/runs/31765309673/attempts/1) | [尝试 2](https://github.com/SemiAnalysisAI/InferenceX/actions/runs/31765309673/job/94694700848) |
| 原生标记 / 完成请求 | false / 842 | true / 1046 |
| 横轴 / 纵轴 | 69.930070 / 10015.67539 | 74.294205 / 9651.09687 |
| 修复后完整批次的判定 | submission_invalid | written |

完整运行的 8 个候选中只拒绝旧件，其他 7 个进入数据库。把旧件设为 `true` 或删除字段，较新重试仍胜出。两版在这一批的原生状态下返回相同的 6 点双筛集合，重试与其余 5 个 ATOM 点共同入选。为防止误把重试称为 #440062，图中对它使用明确标注的本地模拟编号 9000003。详见[配对工件与上传作业](../agentx-current-replay/pipeline/provenance.json)、[完整批次入库行](regression/after/selectedRuns.json)和[逐候选回执](regression/after/receipts.jsonl.gz)。

### 2. 标记与重试的效果分开检查

| 实验输入 | 标记 | #439301 的原测量 | #440062 的原测量 |
|---|---|---|---|
| 固定旧聚合配套原始件，或重新聚合 | false | 入选 → 拒绝 | 入选 → 拒绝 |
| 同上 | true | 两版均入选 | 两版均入选 |
| 同上 | 缺字段 | 两版均入选，修复后标记未知 | 两版均入选，修复后标记未知 |
| 完整批次，仅改变目标旧件 | false | 入选 → 拒绝 | 两版均由有效重试占位 |
| 同上 | true 或缺字段 | 两版均入选 | 两版均由有效重试占位 |

此处“入选”同时核对了 SQL 结果、未过滤曲线与两项筛选后的曲线。精确运行查询也得到相同的目标身份。默认视图仅指定模型、AgentX 和日期，纵轴为每美元 token 数，与上述总吞吐图分开计数。**不设日期时**，冻结的最新截面有 171 个模型组 AgentX 点，两个旧 ID 在修复前已被后续批次替换。修复前后最新 SQL 点集保持一致。因此仅比较最新首页看不出这次修复有没有成功。

### 3. 回放实证与适用范围

1. **先做失败测试。** 重新执行修复前实际入库结果的图表 GET，将其交给要求排除明确 `false` 的[回归断言](frontier/check.py)。[失败日志](frontier/red.txt)显示原测量仍在 SQL 和前沿。随后同一组断言在修复后的实际入库行上[通过](frontier/green.txt)。
2. **保留真实竞争。** 复用 [2026-12-05 的公开快照](../agentx-current-replay/frontier/public/http.json)，含两个模型键、549 个物理点、75 个运行。迁移临时 PostgreSQL 17.11，按原日期与运行排序还原公开候选。先对照 30 组线上基线，核对所有 AgentX 点 ID、点坐标、系列、两个筛选标记与生效精度。单点实验只替换该点，完整运行实验替换该运行的全部已入库成员。其他运行保持冻结状态，以便识别因本次修复直接引起的增减。这次检验仅覆盖目标运行重新入库的影响。[其余 5 个反例](regression/before/database.json)中，#439242 同属 GLM 模型组，硬件为 B200，另 4 个属于 MiniMax 或 Kimi 模型组，均在两个目标的 SKU 比较范围之外。
3. **实际执行原版查询和筛选。** [回放程序](frontier/replay.ts)调用 [数据 GET](../../InferenceX-app/packages/app/src/app/api/v1/benchmarks/route.ts#L12-L25)与[图表 GET](../../InferenceX-app/packages/app/src/app/api/v1/views/inference/route.ts#L349-L398)。[历史 SQL](../../InferenceX-app/packages/db/src/queries/benchmarks.ts#L268-L325)限定日期或运行，[最新 SQL](../../InferenceX-app/packages/db/src/queries/benchmarks.ts#L379-L459)读取当前曲线。随后[选场景、映射坐标](../../InferenceX-app/packages/app/src/lib/views-api/series.ts#L275-L341)，[计算前沿并选出 SKU 最佳](../../InferenceX-app/packages/app/src/lib/views-api/series.ts#L374-L450)。[面积公式](../../InferenceX-app/packages/app/src/components/inference/utils/best-series-per-sku.ts#L450-L467)在本例等于按 x 降序累加 x 乘以新增覆盖的 y。修复发生在写入前，图表代码无需改变。
4. **区分新建与存量。** 这里将候选集重新建库，因此被拒绝的行不再出现在该次实验。对已有旧行执行修复后的再次入库，跳过候选不会删除已存在的生产行。[非空数据库对照](checks/populated-after.json)专门验证了这一边界。图表读数属于冻结负载和当前查询口径，无法用来推断部署后的历史记录已被删除或未来排名。

```bash
# 在案例根目录运行，使用已冻结的实际入库输出
out=$(mktemp -d)
bash frontier/run.sh "$out" regression/after
python3 frontier/check.py "$out"
python3 frontier/check_browser.py "$out"  # 可选，需要 Playwright 和 Chromium
# 在同一断言上复现修复前的失败
BASE_ONLY=1 bash frontier/run.sh "$out/before" ../agentx-current-replay/pipeline
python3 frontier/check.py "$out/before"  # 预期失败
```

[图表回放脚本](frontier/run.sh)默认离线，使用锁定的 Bun 1.4.4、临时源码、临时数据库和随机本地端口，结束后清理。无需生产权限。可查看[原始入库回归](regression.md)了解如何从 ZIP 重新生成输入。交互图已在离线 Chromium 的 390 和 1280 像素宽度检查切换版本、测点、标记、日期和双筛。
