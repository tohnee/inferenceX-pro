# App 怎样在选重试前排除无效测量

**【已证实事实】本地补丁把 AgentX 的有效性检查放在两次可能丢掉旧副本的操作之前。** 下载阶段保留候选，读取阶段先判断每一行是否明确为 `false`，然后用现有的 attempt、时间和工件 ID 规则选重试。被拒绝行仍为对应测点保留身份，整批里同键的旧行无法补回。字段未知继续参与原来的发布流程，回执保留 `null`。不增加数据库列，不改已有生产记录。

基线为 [App `3aa13ade`](https://github.com/SemiAnalysisAI/InferenceX-app/commit/3aa13aded9b8636c8c1ef3594f8a75303415ee7f)，本地提交为 `b219002268eec783f471365758efb3a05498cda3`。以下源码链接指向[独立工作树](worktrees/InferenceX-app/docs/ingesting-runs.md)。[可移植补丁](patches/InferenceX-app.patch)可用于不持有本地提交的同一基线。七例真实工件的前后对照见[主报告](README.md)，本节说明实现与兼容边界。

## 1. 三态按每一行判定

输入包括聚合行顶层和确切配套的原始 `profile_export_aiperf.json` 中的 `metadata`。只接受 JSON 布尔值。不存在、`null`、字符串和数字均不提供布尔证据。原因仅接受数组中的字符串，按照聚合、原始汇总的顺序合并并去重，缺失时保留空数组。原因文本不自行改变布尔判定。[解析与路径选择](worktrees/InferenceX-app/packages/db/src/etl/agentx-submission.ts#L22-L89)执行下表。

| 聚合判定 | 原始判定 | 最终判定 | 后续处理 |
|---|---|---|---|
| false | 任意 | false | 拒绝 |
| 任意 | false | false | 拒绝，包含聚合明确为 true 的冲突 |
| true | true 或未知 | true | 进入已有检查 |
| 未知 | true | true | 旧聚合由原始汇总补全 |
| 未知 | 未知或原始汇总不可关联 | null | 维持历史资格，保留未知 |

**原始汇总必须属于这份候选。** 对 `bmk_agentic_<suffix>` 的单点，查找 `agentic_<suffix>` 下的摘要。优先选 `conc_<N>/`，然后看根目录。两种布局中依次看 `aiperf_artifacts/`、`trace_replay/`、当前目录，因此新旧导出同时存在时优先原始 aiperf 汇总。核对可用的 `input_config.phases[].concurrency`。同目录同并发有多行时不配对。未标明并发的根摘要仅限目录中只有一行时使用。不能跨后缀、跨整个运行借其他测量的布尔值。预期位置的 JSON 损坏会使该次读取报错，避免把解析错误当成普通缺失。整批行只读自身显式标记。

## 2. 从下载到 SQL 的四道检查

| 顺序 | 行为与原因 | 实现 |
|---|---|---|
| ① 下载前保全候选 | 手工下载保留不同 runner 的 AgentX 后缀。对于源运行中多次上传且名称完全相同的 `bmk_agentic_*` 或 `agentic_*`，按各自的 GitHub 工件 ID 分开解压，同一个名称也不会在查看内容前只挑最新。新生产者的名称带 attempt。对历史同名上传，没有证据建立一一对应时不配对其 raw，仍读各聚合自身的声明。 | [临时目录命名](worktrees/InferenceX-app/packages/db/src/lib/agentic-upload-plan.ts)、[CI 计划](worktrees/InferenceX-app/packages/db/src/lib/ci-artifact-preparation.ts#L27-L47)、[手工下载](worktrees/InferenceX-app/packages/db/src/lib/github-artifacts.ts#L31-L51) |
| ② 原始判定进入行级决策 | 判断对象包含判定、原因、来源、原始摘要路径。明确无效时清空 `mapped`，保留用于比较的 `identity`。对于已被零成功或失败状态拒绝的无效行，额外计算测点键，只用于阻止整批覆盖，不会变成可写行。共享 mapper 对直接调用者也拒绝显式 false，避免布尔与原因进入数值指标。 | [读取与排除](worktrees/InferenceX-app/packages/db/src/etl/benchmark-artifacts.ts#L50-L115)、[直接映射](worktrees/InferenceX-app/packages/db/src/etl/benchmark-mapper.ts#L152-L173) |
| ③ 在剩余候选中选重试 | 只有仍可映射的行参与重试排序。已知有效和未知同属候选，未知若更新仍可能胜出。混合并发工件若因无效行让一部分并发需要回退，则在解压根目录写临时 `agentx-retry-selection.json`，只排除被替代的行，保留文件原件、SHA 和有效邻点。普通完整重试继续移除被完全替代的旧目录。 | [排序与按行保留](worktrees/InferenceX-app/packages/db/src/etl/retry-copies.ts#L69-L166) |
| ④ 阻止整批补写 | 测点键由配置、基准类型、ISL、OSL、并发、offload 和配方指纹组成。逐任务行的身份即使被拒绝也为该键保留位置。同键 `results_*` 跳过，其余测点照常。所有逐任务副本都无效时该键写入零行。只有整批、没有逐任务证据时依该行自己的三态判断。 | [测点键](worktrees/InferenceX-app/packages/db/src/etl/benchmark-artifacts.ts#L10-L22)、[逐任务占用](worktrees/InferenceX-app/packages/db/src/etl/retry-copies.ts#L43-L54)、[摄取分支](worktrees/InferenceX-app/packages/db/src/ingest-ci-run.ts#L577-L626) |

**为什么需要单独保留被拒行的身份。** 如果只在 mapper 中返回空值，默认的占用键集合看不见这条逐任务行。后续整批缺少原始标记时就会被当成普通旧点写入。这里把“没有可写值”与“已经知道该键有逐任务候选”分别表示。对一个运行只判定它自己的工件，测点键与既有重试逻辑一致。新的备用选择也不会绕过功耗、删除名单、模型映射等独立规则。

## 3. 回执能证明什么

[摄取循环](worktrees/InferenceX-app/packages/db/src/ingest-ci-run.ts#L577-L615)为进入读取阶段的每个 AgentX 对象记录 `path`、`sha256`、`objectIndex`、`concurrency`、`submission_valid`、`submission_invalid_reasons`、`source` 和 `raw_summary`。来源为 `aggregate`、`raw`、`both` 或 `unknown`，SHA 是聚合 JSON 成员的摘要。决定包含 `submission_invalid`、`superseded`、`covered_by_per_job`、`not_written` 或 `written`。有效或未知的候选还要经历后续的配置解析与 SQL 写入，最终回执在[数据库写回位置](worktrees/InferenceX-app/packages/db/src/ingest-ci-run.ts#L686-L768)更新。准备阶段已经整个删除的普通旧重试可在准备日志查看，逐行回执覆盖进入摄取阶段的候选，被拒绝的无效候选始终保留供审计。

[数据库写入回执](worktrees/InferenceX-app/packages/db/src/etl/ingest-receipts.ts)为版本 1 增加可选字段，非 AgentX 旧消费者仍可按原有字段读取。[工作流](worktrees/InferenceX-app/.github/workflows/ingest-results.yml#L350-L364)在检查写入后以 `database-writes-<source-run-id>` 保留该文件。测试仅在本地生成回执，未触发该工作流的上传步骤，未调用生产发布或改动线上数据。

## 4. 验证与复现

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

## 5. 兼容边界与建议

**【已证实事实】此补丁治理新输入。** 对已存记录不执行 `DELETE` 或历史回填。同名上传、缺失的原始包、没有明确对应关系的原始汇总，以及只有旧整批的缺字段行，均可能落入未知类。保留未知可继续读取旧基准，也意味着无法声称所有发布点都得到有效性肯定。旧生产者若将工件误用同一后缀且并发恰好一致，目录约定本身无法证明测量身份。未来应继续使用按 attempt 隔离的名称。

主补丁的原始汇总恢复适用于正式 CI 与手工下载的普通配套目录，没有专门遍历服务器日志的压缩内层。GCS 历史恢复脚本走独立的摄取路径，直接标为 false 的新聚合受共享 mapper 保护，只有原始包保留判定的旧聚合需[单独的 GCS 可选扩展](optional-gcs/README.md)。已有数据库间的复制也不会自动重判。若考虑回填，建议先把拒绝回执与现有点 ID 对照，区分保留、替换、撤回三类，再单独制定迁移计划。
