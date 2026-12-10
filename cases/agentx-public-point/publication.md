# 测量点 448824 的生产入库证据与 submission_valid 审计

核验日期 2026-12-05（北京时间）。下表运行时间统一使用 UTC。本章将三个问题分开验证。这个点是否正式入库，原始回放是否标为有效，正式链路是否以该字段作决策。

## 核心结论

- **【已证实事实】点 448824 已经走完生产摄取。** PR #5375 的合并作业复用测量运行 47192298516，触发 App 运行 47224036656。机器人回执写明 production。App 工件进一步把 **448824**、具体镜像与配方指纹、GPU 遥测序列 7236 和可读的 API 连在一起。这个证据强于仅观察到 PR 页面上的预览链接。
- **【已证实事实】该点原始文件中 `metadata.submission_valid=true`，正式 benchmark 聚合 JSON 未保留该字段。** 归档统计成功 282、错误 1、完成 283、上下文溢出 0，未取消。一个标为 true 的点被发布，只能证明两件事同时发生，无法单独证明该字段是发布的必要条件。
- **【已证实事实】在当时的公开实现中，改变该字段无法改变本地重演的评分、入库与查询结果。** 仅把真实工件的 `metadata.submission_valid` 改为 false、添加无效理由或删除字段，历史 InferenceX 的验证器和评分函数都通过，重建的聚合完全相同。历史 App 的映射器、实际 SQL 写入和最新/指定日期查询均返回同一个实验点。错误率超过 10%、回放进程失败、App 接收到明确失败的 benchmark outcome 或零成功请求则会影响对应阶段。
- **【推测性观点，高置信度】就这次发布路径而言，`submission_valid` 是 harness 场景合规结论，公开的下游代码没有把这个布尔值本身设为独立的发布门槛。** 部分触发无效的原因另有阻断逻辑，例如指标覆盖不足会同时产生致命错误。以下实验没有向生产库提交 false，不能据此声称所有无效点都能上榜，或所有人工审查与私有策略都忽略它。

## 一、从 PR 到生产点的证据链

| UTC 时间 | 事件 | 证明力 |
|---|---|---|
| 2026-12-03 20:06:17 | [Run Sweep 47192298516，attempt 1](https://github.com/SemiAnalysisAI/InferenceX/actions/runs/47192298516/attempts/1) | PR 事件的 head SHA 为 c652792a，作业实际工作树为测试合并提交 1ab14727。两种 SHA 表示不同对象 |
| 22:59:25 | [PR 自动预览](https://github.com/SemiAnalysisAI/InferenceX/pull/5375#issuecomment-7394954859) | 明示 unofficial，无法证明生产发布 |
| 23:02:38 / 23:03:01 | [显式选择源运行](https://github.com/SemiAnalysisAI/InferenceX/pull/5375#issuecomment-7395025679) 与 [暂存确认](https://github.com/SemiAnalysisAI/InferenceX/pull/5375#issuecomment-7395033858) | 维护者用 `/use 47192298516` 指定复用该次测量。暂存与生产有独立状态 |
| 23:04:59 | [PR #5375 合并](https://github.com/SemiAnalysisAI/InferenceX/pull/5375)，[Merge Ingest 47223955139](https://github.com/SemiAnalysisAI/InferenceX/actions/runs/47223955139) | 合并提交 ebf5ad13。主分支使用已有工件，没有重新进行该点的 GPU 测量 |
| 23:05:31 | [App 摄取 47224036656，attempt 1](https://github.com/SemiAnalysisAI/InferenceX-app/actions/runs/47224036656/attempts/1) | `repository_dispatch` 事件、标题 `ingest-agentic-results`、App SHA 65377362。[作业日志](https://github.com/SemiAnalysisAI/InferenceX-app/actions/runs/47224036656/job/144673469013) 明示目标 production、源测量 ID 和合并 ID，随后报告 10 条 trace 已关联、10 个新 benchmark |
| 23:07:14 | [App 生成的工件 15784130383](https://github.com/SemiAnalysisAI/InferenceX-app/actions/runs/47224036656/artifacts/15784130383) | 验证报告 `status=matched`，`telemetry.points` 中该点的 ID 为 448824，`storage.status=complete`、`api.status=readable`。此处 API 专指 [GPU 遥测端点](https://inferencex.semianalysis.com/api/v1/gpu-metrics-point?id=448824) |
| 23:08:33 | [生产回调](https://github.com/SemiAnalysisAI/InferenceX/pull/5375#issuecomment-7395155899) | 同时链接源、合并、App 三个 run。benchmark 新增 10、跳过 10、失败 0，trace 新增 10，power 新增 10。跳过计数与新增按文件行计，不宜解读为 10 个测量失败 |

连接依据为运行 ID、attempt、point ID、模型、平台、框架、精度、并发、TP、镜像与配方指纹，不能只靠时间相近或模型名相同。源 benchmark 工件 15776675691 和 App 遥测回执均指向 `glm5.3 / b300 / sglang / fp4 / mtp / TP8 / C1`，配方指纹均为 `d3b9d9d2f3df536745229d016d0d9c400b4858be62490fe92d3b09c77ada3070`。原始回执 ZIP 的 SHA-256 与 GitHub 元数据一致，为 `084dcb946705e870ffb4fa0f280134e35225fbd2e9ac84ab2371f4b5951a4816`。**功耗发布验证证明了点身份和该类遥测的读回，无法代替场景合规审查。**

[PR 信息](publication/pr.json) · [评论](publication/comments.json) · [合并作业](publication/47223955139.json) · [App 作业](publication/47224036656.json) · [日志节选](publication/job-144673469013.excerpts.txt) · [工件元数据](publication/artifact.json) · [原始 ZIP](publication/power-publication.zip) · [提取的点身份](publication/receipt.json)

## 二、哪个步骤消费哪个判定

源码链接固定在本次测量、合并、摄取各自使用的历史提交。测量提交中[依赖声明](https://github.com/SemiAnalysisAI/InferenceX/blob/1ab14727142865d5b1315fc278fdbed1f7d5dae6/inferencex-e2e/infx/bench/agentic/requirements.txt#L1-L2)固定 `agentx-harness==1.0.14`，对应 [AgentX 标签](https://github.com/SemiAnalysisAI/agentx-harness/releases/tag/agentx-v1.0.14) 18015a2d。安装版本声明和 Git 标签不能代替对生产 wheel 字节的校验。App 的 65377362 是摄取作业提交，不能据此假定当前线上前端部署也运行该提交。

| 阶段 | 公开实现的条件 | 与字段的关系 |
|---|---|---|
| 回放前 | [发行入口](https://github.com/SemiAnalysisAI/agentx-harness/blob/18015a2d77a6077bee9750c6929a889d52c7df54/src/agentx_cli.py#L42-L54) 注入 AgentX 场景。[场景锁](https://github.com/SemiAnalysisAI/agentx-harness/blob/18015a2d77a6077bee9750c6929a889d52c7df54/src/aiperf/common/scenario/validator.py#L83-L131) 检查 loader、时长、流式、EOS、轨迹延时等。硬违规直接抛错，普通违规且无 override 也抛错。允许覆盖的违规配合 override 时才设置 false | 配置约束可在布尔值产生前阻止回放。只传 override 且未违规时仍可能为 true |
| 导出时 | [分子与分母](https://github.com/SemiAnalysisAI/agentx-harness/blob/18015a2d77a6077bee9750c6929a889d52c7df54/src/aiperf/exporters/metrics_json_exporter.py#L151-L198) 将正常成功、错误、跳过的溢出请求合成总响应数，避免重复计算已计入错误的溢出。[最终判定](https://github.com/SemiAnalysisAI/agentx-harness/blob/18015a2d77a6077bee9750c6929a889d52c7df54/src/aiperf/exporters/aggregate/aggregate_base_exporter.py#L69-L151) 叠加溢出率、取消和运行期原因。默认溢出率严格超过 1% 才触发，等于阈值通过，阈值可由[环境设置](https://github.com/SemiAnalysisAI/agentx-harness/blob/18015a2d77a6077bee9750c6929a889d52c7df54/src/aiperf/common/environment.py#L147-L155)覆盖 | 直接产生 `metadata.submission_valid` 及无效理由。无场景时字段可缺失。总响应为零时溢出分支不触发，另有空结果处理 |
| harness 退出 | [记录管理器](https://github.com/SemiAnalysisAI/agentx-harness/blob/18015a2d77a6077bee9750c6929a889d52c7df54/src/aiperf/records/records_manager.py#L2280-L2316) 同时记录 `insufficient_profile_metric_coverage` 和 `fatal_errors`。[控制器](https://github.com/SemiAnalysisAI/agentx-harness/blob/18015a2d77a6077bee9750c6929a889d52c7df54/src/aiperf/controller/system_controller.py#L675-L689) 把致命错误加入退出错误，按[错误列表](https://github.com/SemiAnalysisAI/agentx-harness/blob/18015a2d77a6077bee9750c6929a889d52c7df54/src/aiperf/controller/system_controller.py#L1115-L1127)退出。[单次 CLI](https://github.com/SemiAnalysisAI/agentx-harness/blob/18015a2d77a6077bee9750c6929a889d52c7df54/src/aiperf/cli_runner/_single_run.py#L78-L112) 处理退出、异常和回调 | 某些原因同时导致 false 和非零退出，不能反推退出码由读取该字段决定。此前[本地 smoke 证据](../../reports/跨仓验证.md)中 unsafe override 产生 false，命令仍成功 |
| InferenceX 评分 | [历史回放器](https://github.com/SemiAnalysisAI/InferenceX/blob/1ab14727142865d5b1315fc278fdbed1f7d5dae6/inferencex-e2e/infx/bench/agentic/run.py#L113-L143) 调用外部命令并保留退出状态。[评分顺序](https://github.com/SemiAnalysisAI/InferenceX/blob/1ab14727142865d5b1315fc278fdbed1f7d5dae6/inferencex-e2e/infx/bench/agentic/run.py#L167-L186) 先产生聚合并审计功耗，按回放、聚合、请求校验、功耗返回首个非零状态，另检查必要的服务指标。[校验器](https://github.com/SemiAnalysisAI/InferenceX/blob/1ab14727142865d5b1315fc278fdbed1f7d5dae6/inferencex-e2e/infx/results/agentic/validate_agentic_result.py#L48-L90) 判断 JSON 可读、成功计数存在、完成数为正、错误率不超过[10%](https://github.com/SemiAnalysisAI/InferenceX/blob/1ab14727142865d5b1315fc278fdbed1f7d5dae6/inferencex-e2e/infx/bench/agentic/run.py#L30-L32) | 校验器读取同一个原始 JSON，却只取计数，不检查 `metadata.submission_valid`。本点 1/283≈0.353%，满足请求校验。1% 溢出率与 10% 请求错误率的定义不同 |
| 生成与保存工件 | [生产转换](https://github.com/SemiAnalysisAI/InferenceX/blob/1ab14727142865d5b1315fc278fdbed1f7d5dae6/inferencex-e2e/infx/results/agentic/process_agentic_result.py#L26-L58) 从 JSONL 和汇总读取数据，[build_result](https://github.com/SemiAnalysisAI/InferenceX/blob/1ab14727142865d5b1315fc278fdbed1f7d5dae6/inferencex-e2e/infx/results/agentic/__init__.py#L251-L288) 从 metadata 复制 dataset 等指定信息。[工作流](https://github.com/SemiAnalysisAI/InferenceX/blob/1ab14727142865d5b1315fc278fdbed1f7d5dae6/.github/workflows/benchmark-tmpl.yml#L413-L429) 以 `always()` 上传聚合和原始工件 | 字段保留在原始 profile，正式 bmk 未携带。失败时也能留存工件，工件存在不能证明作业通过 |
| 复用与生产分发 | [复用授权](https://github.com/SemiAnalysisAI/InferenceX/blob/ebf5ad13a39e58d4d5a930c9648b4ff550e920c6/inferencex-e2e/infx/workflows/reuse.py#L119-L166) 和[运行来源检查](https://github.com/SemiAnalysisAI/InferenceX/blob/ebf5ad13a39e58d4d5a930c9648b4ff550e920c6/inferencex-e2e/infx/workflows/reuse.py#L183-L216)检查权限、事件、工作流、完成状态和工件。未指定 run 默认找成功运行，[显式选择](https://github.com/SemiAnalysisAI/InferenceX/blob/ebf5ad13a39e58d4d5a930c9648b4ff550e920c6/inferencex-e2e/infx/workflows/reuse.py#L241-L261)可允许 failure/cancelled 的已完成源运行。本次源运行自身为 success。[合并工作流](https://github.com/SemiAnalysisAI/InferenceX/blob/ebf5ad13a39e58d4d5a930c9648b4ff550e920c6/.github/workflows/merge-ingest.yml#L77-L145) 要求复用并给 AgentX 指定 production，再发出 dispatch | 这里的授权和来源判断按运行与工件进行，未见逐点读取场景布尔值。显式复用机制不能证明任意失败行都会入库 |
| App 摄取 | [摄取工作流](https://github.com/SemiAnalysisAI/InferenceX-app/blob/6537736218358ea9a08d83cf951d5e4d5896fbf2/.github/workflows/ingest-results.yml#L277-L316) 准备工件、迁移并运行 CI 摄取。[读行](https://github.com/SemiAnalysisAI/InferenceX-app/blob/6537736218358ea9a08d83cf951d5e4d5896fbf2/packages/db/src/etl/benchmark-artifacts.ts#L34-L69) 接 [mapper](https://github.com/SemiAnalysisAI/InferenceX-app/blob/6537736218358ea9a08d83cf951d5e4d5896fbf2/packages/db/src/etl/benchmark-mapper.ts#L152-L200)，遇到 `benchmark_outcome.status=failed`、缺必要身份或零成功等情形会跳过。[编排](https://github.com/SemiAnalysisAI/InferenceX-app/blob/6537736218358ea9a08d83cf951d5e4d5896fbf2/packages/db/src/ingest-ci-run.ts#L566-L600) 处理重复、失败和未映射行，[写入前](https://github.com/SemiAnalysisAI/InferenceX-app/blob/6537736218358ea9a08d83cf951d5e4d5896fbf2/packages/db/src/ingest-ci-run.ts#L621-L723) 处理覆盖、清除、功耗审计并批量写入 | `benchmark_outcome`、功耗判定、场景合规是不同字段。原始 profile 的布尔值未传入正式 bmk。trace 另从原始工件摄取，不能仅凭 trace 可用就认为布尔值是发布条件 |
| 持久化与查询 | [写入结构](https://github.com/SemiAnalysisAI/InferenceX-app/blob/6537736218358ea9a08d83cf951d5e4d5896fbf2/packages/db/src/etl/benchmark-ingest.ts#L22-L88) 保存配置与数值指标等。[发布点迁移](https://github.com/SemiAnalysisAI/InferenceX-app/blob/6537736218358ea9a08d83cf951d5e4d5896fbf2/packages/db/migrations/028_published_benchmark_state.sql#L130-L151) 检查行错误及运行结论。[查询](https://github.com/SemiAnalysisAI/InferenceX-app/blob/6537736218358ea9a08d83cf951d5e4d5896fbf2/packages/db/src/queries/benchmarks.ts#L373-L407) 对指定日期重建快照，无日期走[最新点](https://github.com/SemiAnalysisAI/InferenceX-app/blob/6537736218358ea9a08d83cf951d5e4d5896fbf2/packages/db/src/queries/benchmarks.ts#L442-L454)。[服务端取数](https://github.com/SemiAnalysisAI/InferenceX-app/blob/6537736218358ea9a08d83cf951d5e4d5896fbf2/packages/app/src/lib/benchmarks/benchmark-query-cache.server.ts#L1-L25)调用跨库查询 | 本地 SQL 回读确认三种字段状态均可见。App [FAQ](https://github.com/SemiAnalysisAI/InferenceX-app/blob/6537736218358ea9a08d83cf951d5e4d5896fbf2/packages/app/src/components/about/agentx-faq.tsx#L138-L144) 建议读者检查该字段，文案不能证明数据库执行了同名判断 |

## 三、真实工件的反事实对照

仅使用点 448824 的原始归档和当时源码，保留逐请求 JSONL 与服务指标。**改动发生在回放后的本地副本**。调用实际 `validate_result` 和 `_score`，重建聚合，然后调用历史 App 的 `mapBenchmarkRow`、`getOrCreateConfig`、`bulkIngestBenchmarkRows` 与 `getLatestBenchmarks`。数据库使用 App 自带的[迁移测试工具](https://github.com/SemiAnalysisAI/InferenceX-app/blob/6537736218358ea9a08d83cf951d5e4d5896fbf2/packages/db/src/lib/test-pglite.ts#L17-L35)创建 PGlite，模拟已完成运行。每个条件独立清空测试表，避免上一次结果残留。表中“可见”指本地最新和指定日期两种查询各返回 1 行。

| 改动 | 生产者评分退出码 | 本地入库与查询 | 解释 |
|---|---:|---|---|
| 原始 true | 0 | 可见 | 基线 |
| 只改 false | 0 | 可见 | 和基线聚合、映射分别逐项相同 |
| false 并加 unsafe_override 理由 | 0 | 可见 | 理由也未传播 |
| 删除字段 | 0 | 可见 | 缺失与 true 在这条处理路径等价 |
| 保持 true，改错误计数为 10/100 或 11/100 | 0 或 1 | 未向 App 传递该对照 | 边界为严格大于 10%。人为改变汇总计数，不是重新生成 100 次请求 |
| 保持 true，注入回放退出码 7 | 7 | 未向 App 传递该对照 | 上游进程状态会影响评分，聚合仍可生成 |
| 把 false 和理由直接注入原版 bmk 的 metadata | 不涉及 | 可见 | 与原版 bmk 映射完全相同，排除了重建聚合时缺功耗等字段的影响 |
| 给原版 bmk 注入顶层 `submission_valid=false` | 不涉及 | 可见 | [通用数值提取](https://github.com/SemiAnalysisAI/InferenceX-app/blob/6537736218358ea9a08d83cf951d5e4d5896fbf2/packages/db/src/etl/benchmark-mapper.ts#L297-L313) 把它记为数值 0。存下来也不会自动成为过滤条件。这种结构是人工构造 |
| 给原版 bmk 注入 `benchmark_outcome.status=failed`，或令成功数为 0 | 不涉及 | 两者均跳过，查询 0 行 | 阳性对照证明探针能观察到真实拦截 |

[生产者的逐组结果与 SHA-256](publication/producer.json) · [App 的逐组结果与 SHA-256](publication/app.json) · [生产者探针](publication/probe.py) · [App 数据库探针](publication/probe.ts)

**边界。** 本地评分注入既定的回放退出码，关闭功耗检查和额外指标前缀要求，以隔离布尔字段的作用。未重新运行推理服务、完整 GitHub 工作流、人工审批或生产数据库写入。两份 SHA-256 比较分别发生在同环境不同条件之间，不表示重建聚合的所有字段都与生产工件相同。PGlite 执行历史 App 的迁移、批量写入与公开查询函数，跳过环境特有的审批、完整摄取编排、线上缓存和渲染。当前真实点的发布身份由上节回执独立验证。

## 四、复现和下一步

在 inferenceX-pro 根目录执行。第一条仅依赖 Python 标准库，核对官方 ZIP 摘要、原始文件、两个作业、回调和点身份。第二条需要本地 Git 已含历史提交、Python 3.12、uv、Bun 和缓存中的锁定依赖。首次需要获取依赖时去掉 `OFFLINE=1`。本机使用 Python 3.12.1、Bun 1.3.14、PGlite 0.5.16，已在隔离环境执行两条命令，并逐字对比三份输出。运行过程中不写生产数据库。

```bash
python3 cases/agentx-public-point/publication/verify_receipt.py
OFFLINE=1 bash cases/agentx-public-point/publication/reproduce.sh
```

如果研究方希望把场景合规作为正式规则，建议在聚合中保留原始三态与原因，并在摄取决策处实现可审计的明确策略。对历史缺失记录应保留“未知”，不能默认为通过。验收测试应分别覆盖真、假、缺失、阈值边界，以及“有工件但作业失败”。如果目标是进一步证明线上是否接纳某类 false，应寻找已经正式发布、且原始 profile 为 false 的历史观测，再逐点核对同一回执与身份。无需向生产系统注入伪造数据。
