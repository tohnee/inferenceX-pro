# 两个真实反例的发布溯源

核验日为 2026-12-05（北京时间），下述运行时间以 UTC 记。这里的“公开”指正式历史 API 能返回点 ID 和测值，图中是否画点、能否进入前沿、能否读取 GPU 遥测各有独立条件。本章的两点取自[全量看板记录](population/points.jsonl)。[逐点匹配结果](matching/false.jsonl.gz)和[批量发布链核验](audit/trace.json)另行保留。

## 核心结论

**【已证实事实】有真实点在原始汇总标为 `false` 且所属单点作业失败后正式入库。** 最完整的证据来自 **#445010**。生产摄取日志明确写出源运行、目标 production、点 ID 及零吞吐，公开历史记录的指标取自被取消的第一次尝试。运行随后成功重试，第二次尝试有 2,543 个成功请求。两次结果都被保存，最后导入的整批文件把失败副本排在成功副本之后。使用当时的数据库代码重放文件顺序，能从成功重试值重现正式记录中的零吞吐。

**【已证实事实】#439242 显示另一种无效原因。** 一小时测量有 456 次成功请求，但 TTFT 和 ITL 的时间覆盖分别只有 73.8% 和 74.1%，低于 harness 要求的 98%。当前公开点的正吞吐及延时与该无效副本一致。源作业失败、合并作业随后明确分发到 production，App 作业成功。早期 App 日志已过期，缺少可以直接把写入时刻和点 ID 连起来的回执。两个案例的证据等级不同。

**【推测性观点，高置信度】历史问题跨越两个不同层次。** 一方面，harness 会标记无效并可令单点作业失败。另一方面，工件保存与生产摄取可以在后续运行成功时复用旧点，聚合行又未携带原始场景判定。旧版 App 按文件顺序处理同键副本，可能让失败结果覆盖成功重试。2026-10-16 已合入针对重试副本的[修复](https://github.com/SemiAnalysisAI/InferenceX-app/commit/fbc880f90133b647428f3883b2ad388b87ada455)。这些历史反例不能直接证明当前代码还会按同样的顺序错选。

| 核验项 | #445010 | #439242 |
|---|---|---|
| 模型、平台、并发 | Kimi K3，MI355X，vLLM，C24 | GLM-5.2，B200，SGLang，C16 |
| 原始判定与原因 | false，`run_cancelled` | false，`insufficient_profile_metric_coverage` |
| 成功请求 / 中位 TTFT | 1 / 0.86684 s | 456 / 64.23350 s |
| 公开总吞吐，token/s/GPU | 0 | 2,602.39471 |
| 看板所指尝试 / 原始测量尝试 | 3 / 1 | 3 / 1 |
| 入库证据 | 生产日志逐点读回、PowerX 工件 ID、公开点和原始数据匹配 | 生产分发载荷、成功 App 工作流元数据、公开点和原始数据匹配 |
| 对解释的限制 | 点在公开历史记录中，不能把零吞吐表述为可用的性能结果 | 缺少当时的逐点入库日志，无法确定数据库历次改写的顺序 |

## 一、#445010 为什么能在重试成功后保留失败数值

### 1. 从首次失败到成功重试

[源运行](https://github.com/SemiAnalysisAI/InferenceX/actions/runs/38451594384)来自 [PR #3951](https://github.com/SemiAnalysisAI/InferenceX/pull/3951)。执行树为测试合并提交 `542351007aacb4ed44d611eb15fe2c1f0a7fa01b`，[依赖声明](https://github.com/SemiAnalysisAI/InferenceX/blob/542351007aacb4ed44d611eb15fe2c1f0a7fa01b/inferencex-e2e/infx/bench/agentic/requirements.txt#L1-L4)固定 `agentx-harness==1.0.7`。原始汇总也记录版本 1.0.7，对应标签提交 `0f885254c30522e58b601848ca70d5bed1662694`。合并到 main 时 InferenceX 已有不同版本的依赖，按最终合并提交分析会误判实际回放版本。

| UTC | 证据 | 事件 |
|---|---|---|
| 2026-10-14 03:38:17–03:38:35 | [首次作业 115523679947](https://github.com/SemiAnalysisAI/InferenceX/actions/runs/38451594384/job/115523679947)、[原始包](publication/445010/11868038479.zip) | 汇总 `was_cancelled=true`、`submission_valid=false`，成功 1、错误 23、完成 24，错误率 95.83%。首次作业失败，进程返回 1 |
| 03:39 | [首次聚合 11868197219](publication/445010/11868197219.zip) | 与 raw 共用后缀 `b0e4ce8dca9586438cd7`。聚合保留 1 成功请求，缺场景标记，TTFT 中位数 0.86684 s |
| 05:07 起 | [第二次作业 115682983722](https://github.com/SemiAnalysisAI/InferenceX/actions/runs/38451594384/job/115682983722)、[第二次聚合 11874035970](publication/445010/11874035970.zip) | 同一配置重跑成功，原始包 11874120780 标为 true，成功 2,543，请求 TTFT 中位数 1.05938 s，后缀 `d3c2150a569a6bd8df31` |
| 08:43:39 | [最终整批工件 11881350124](publication/445010/11881350124.zip) | 后续按第三次尝试发布。整批 `agg_bmk.json` 中 C24 出现两次，逐对象比较顺序为 **成功行在前、失败行在后**。两行的配方指纹相同 |
| 2026-10-15 18:45:31–18:45:59 | [合并作业 38788276037](https://github.com/SemiAnalysisAI/InferenceX/actions/runs/38788276037)、[App 作业 38788334369](https://github.com/SemiAnalysisAI/InferenceX-app/actions/runs/38788334369) | PR 明确请求 `/reuse-sweep-run 38451594384`。App 作业日志列出目标 production、源运行 attempt 3、合并运行 attempt 1 |
| 18:48:48 | [生产作业日志](https://github.com/SemiAnalysisAI/InferenceX-app/actions/runs/38788334369/job/116606047684)、[本地节选](publication/445010/app-job.txt) | 日志明确给出 `[445010] 2026-10-15 mi355x vllm kimik3 isl=null osl=null conc=24 tput=0`。这直接证明首次摄取时已是零吞吐，无需假设后来回填才产生该值 |

辅助 [PowerX 回执](publication/445010/power.zip)的 `telemetry.points` 列出 `benchmarkResultId=445010`，配方指纹与首次聚合、成功重试和[公开点](publication/445010/point.json)完全一致。**遥测另有失败**，该点的 storage 为 incomplete，GPU 遥测 API 验证为 failed。不能用总体 `status=matched` 声称所有遥测通过，也不能把 GPU 遥测端点的失败解释成 benchmark 行未入库。

### 2. 校验拦住了当次作业，失败副本仍在工件中

[当时 harness](https://github.com/SemiAnalysisAI/agentx-harness/blob/0f885254c30522e58b601848ca70d5bed1662694/src/aiperf/exporters/aggregate/aggregate_base_exporter.py#L132-L150)在取消时设置 false 并附 `run_cancelled`。[InferenceX 评分](https://github.com/SemiAnalysisAI/InferenceX/blob/542351007aacb4ed44d611eb15fe2c1f0a7fa01b/inferencex-e2e/infx/bench/agentic/run.py#L179-L200)先构建聚合，再检查回放、聚合、请求错误率与功耗等状态。[请求校验器](https://github.com/SemiAnalysisAI/InferenceX/blob/542351007aacb4ed44d611eb15fe2c1f0a7fa01b/inferencex-e2e/infx/results/agentic/validate_agentic_result.py#L48-L87)的错误率独立于布尔字段，23/24 已超过[10% 阈值](https://github.com/SemiAnalysisAI/InferenceX/blob/542351007aacb4ed44d611eb15fe2c1f0a7fa01b/inferencex-e2e/infx/bench/agentic/run.py#L31-L35)。不能只凭最终退出码判断哪个检查先导致取消，原始原因代码能确认取消，但无法单凭该字串断定是人工中止。

[聚合构建](https://github.com/SemiAnalysisAI/InferenceX/blob/542351007aacb4ed44d611eb15fe2c1f0a7fa01b/inferencex-e2e/infx/results/agentic/__init__.py#L197-L225)只取指定 metadata，[工作流](https://github.com/SemiAnalysisAI/InferenceX/blob/542351007aacb4ed44d611eb15fe2c1f0a7fa01b/.github/workflows/benchmark-tmpl.yml#L359-L375)以 `always()` 保存 AgentX 产物。故单次失败可以同时留下可读取的原始 ZIP 和 bmk ZIP。本例的发布单位是随后成功的**整个 run**。API 返回的 attempt 3 标示发布源运行的最后尝试，无法代表每一个工件都由第三次尝试生成。

### 3. 生产日志与真实 SQL 的顺序相符

历史 App 提交为 `b13806f86e03eeb7d5aa436463505c1b60e14c83`。[映射器](https://github.com/SemiAnalysisAI/InferenceX-app/blob/b13806f86e03eeb7d5aa436463505c1b60e14c83/packages/db/src/etl/benchmark-mapper.ts#L269-L288)会否决零成功行，首次取消结果恰有 1 成功，因此仍能映射。[编排](https://github.com/SemiAnalysisAI/InferenceX-app/blob/b13806f86e03eeb7d5aa436463505c1b60e14c83/packages/db/src/ingest-ci-run.ts#L560-L603)逐文件处理，[批量写入](https://github.com/SemiAnalysisAI/InferenceX-app/blob/b13806f86e03eeb7d5aa436463505c1b60e14c83/packages/db/src/etl/benchmark-ingest.ts#L62-L84)按相同配置/配方/场景/并发保留最后一行，冲突时[更新已存指标](https://github.com/SemiAnalysisAI/InferenceX-app/blob/b13806f86e03eeb7d5aa436463505c1b60e14c83/packages/db/src/etl/benchmark-ingest.ts#L117-L140)。[生产日志顺序](publication/445010/ingest-order.txt)分别是第 5/11 个失败副本文件、第 6/11 个成功副本文件、第 11/11 个整批文件。整批 10 行落到 9 个不同的点。

使用历史 mapper、迁移和实际 SQL，以 PGlite 临时数据库重放 C24，得到下表。最后一行是只翻转两行顺序的反事实对照。实验证明**当时的文件顺序足以重现失败点覆盖成功点**。历史日志证明发布作业最终值相同，无法从公开日志恢复每一步独立数据库事务的全量快照。

| 写入步骤 | 输入成功请求数（按行序） | 库中 TTFT 中位数 s | 库中总吞吐 token/s/GPU |
|---|---|---:|---:|
| 首次单点 | 1 | 0.86684 | 0 |
| 重试单点 | 2,543 | 1.05938 | 11,984.78628 |
| 整批实际行序 | 2,543 → 1 | 0.86684 | 0 |
| 整批反序对照 | 1 → 2,543 | 1.05938 | 11,984.78628 |

2026-10-16 的 [PR #1374](https://github.com/SemiAnalysisAI/InferenceX-app/pull/1374)改为选择较新的重试副本，并跳过已有单点文件覆盖的整批行。它处理的是**候选副本选择**，没有为 `submission_valid` 添加同名准入条件。本次未对最新代码执行完整摄取，无法判断既有历史记录是否会被自动回填修正。

[完整身份与工件清单](publication/445010/chain.json) · [三次作业](publication/445010/jobs.json) · [整批及重试工件摘要](publication/445010/siblings.json) · [SQL 实验](publication/445010/order.json)

## 二、#439242 为什么有正吞吐仍然无效

[源运行 31141585420](https://github.com/SemiAnalysisAI/InferenceX/actions/runs/31141585420)的[第一次 C16 作业](https://github.com/SemiAnalysisAI/InferenceX/actions/runs/31141585420/job/92752700218)在 2026-08-07 04:45:25–05:46:05 产生结果。实际测试合并提交为 `eceb9d7de3d8bb8a438b823617378e5573b725ba`，使用子模块 harness 提交 `b7b16cf851885567988a643282266bce74e34437`。原始导出自报 AIPerf 0.12.0，此时尚不能按较晚的 AgentX wheel 版本求对应实现。

[原始 GCS ZIP](publication/439242/8983565236.zip)中的 `aiperf_artifacts/logs/aiperf.log` 记录一小时目标时长和 **TTFT 73.8%、ITL 74.1%** 的覆盖率，门槛为 **98.0%**。这里的百分比描述时间覆盖，与请求成功比例不同。[当时的覆盖校验](https://github.com/SemiAnalysisAI/agentx-harness/blob/b7b16cf851885567988a643282266bce74e34437/src/aiperf/records/records_manager.py#L1816-L1836)生成致命错误并[设置无效原因](https://github.com/SemiAnalysisAI/agentx-harness/blob/b7b16cf851885567988a643282266bce74e34437/src/aiperf/records/records_manager.py#L2128-L2144)，[控制器](https://github.com/SemiAnalysisAI/agentx-harness/blob/b7b16cf851885567988a643282266bce74e34437/src/aiperf/controller/system_controller.py#L675-L690)消费致命错误。请求存在且可计算统计量，不能据此推断测满了规定时长。原始结果未取消，归档的 456 个成功请求与[同后缀 bmk](publication/439242/8983562945.zip)一致。[当时基线提交的独立请求校验器](https://github.com/SemiAnalysisAI/InferenceX/blob/7667f21ba20b0b6ea0fa1cf8d950540d68f023d8/utils/agentic/validation/validate_agentic_result.py#L49-L91)看错误计数与阈值，场景时间覆盖由 harness 检查。正式 bmk 不携带 `submission_valid`。本次对旧测试合并 SHA 的原始校验文件请求返回 404，所链接的是作业日志记录的基线版本，更多交叉核验见[历史代码审计](audit/links.md)。

[三次 C16 作业](publication/439242/jobs.json)依次失败、失败、成功，第三次原始包 9012457399 记录 true、655 成功。公开点链接的是 attempt 3，**中位 TTFT 64.23350 秒和总吞吐 2,602.39471 token/s/GPU 对应第一次的失败副本**。在[公开点记录](publication/439242/point.json)与 GCS 原始汇总、同名聚合之间，TTFT 和 E2EL 的 8 个分位数均对上。全量匹配器还比较输入与输出长度。成功重试的数据无法解释此点的完整数值。

[PR #2448](https://github.com/SemiAnalysisAI/InferenceX/pull/2448)经 `/stage-results 31141585420` 与 `/reuse-sweep-run` 后于 2026-08-08 01:31:21 合并。[合并作业](https://github.com/SemiAnalysisAI/InferenceX/actions/runs/31232842323)备份日志记录 `source-run-id=31141585420`、`merge-run-id=31232842323`、`database-target=production`，见[批量核验的原始日志节选](audit/trace.json)。01:32:17 的 [App 作业 31232878647](https://github.com/SemiAnalysisAI/InferenceX-app/actions/runs/31232878647)为成功，提交为 `4097c8c8cc39eee541da2aaeed59434d9638f05a`，[映射器](https://github.com/SemiAnalysisAI/InferenceX-app/blob/4097c8c8cc39eee541da2aaeed59434d9638f05a/packages/db/src/etl/benchmark-mapper.ts#L203-L220)和[冲突更新](https://github.com/SemiAnalysisAI/InferenceX-app/blob/4097c8c8cc39eee541da2aaeed59434d9638f05a/packages/db/src/etl/benchmark-ingest.ts#L31-L42)允许有成功请求的副本入库。

**证据缺口。** GitHub 原始 artifact 查询返回 404，GCS 备份仍可下载，已核验完整 ZIP 的 MD5 与 GCS 对象元数据相同。App [作业日志](https://github.com/SemiAnalysisAI/InferenceX-app/actions/runs/31232878647/job/93040000897)读取返回 HTTP 410，未找到可下载的逐点生产回执。公开归档能确认目标生产分发、时间上对应的成功 App 作业和当前正式点来源，无法证明 #439242 在该次写入的确切顺序，也不能排除后续重导入。没有把 #445010 的覆盖顺序直接套到该点。详见[身份、版本和读取错误记录](publication/439242/chain.json)。

## 三、复现方式与建议

在案例目录运行前两条命令即可离线核查。第一条使用 Python 标准库重算 ZIP 校验和、比较 8 个分位数并关联作业时间、点身份、回执和整批双行。第二条使用 Bun 1.3.14、PGlite 0.5.16、postgres.js 3.4.9 和历史 App 的真实 SQL，在临时目录把结果逐字对比[保存的实验输出](publication/445010/order.json)。测试驱动使用较新 App 的 PGlite socket 适配器，业务代码与迁移均取自历史提交。依赖没有本地缓存时去掉 `OFFLINE=1`。两条命令已实际执行。

```bash
python3 publication/verify_cases.py
OFFLINE=1 bash publication/replay_order.sh
```

如需重新获取在线证据，在案例副本运行 [collect_cases.py](publication/collect_cases.py) 和 [collect_retry.py](publication/collect_retry.py)，需要 requests、可用的 GCS 公共对象和 GitHub Actions 读取权限。GitHub 工件和日志会过期，保留本地副本用于离线复核。下载没有触发工作流或写入生产环境。[校验结果](publication/verified.json)包含原始成员 SHA-256。

**务实建议。** 判断历史榜单时同时记录 run ID、原始 artifact ID、实际生成 attempt、点 ID 和配方指纹。保留发布时的三态合规字段与原因，在最终写入处明确筛选规则。对同键多副本增加“一次失败、随后成功、整批逆序”的回归测试。修复选择规则后，还需要单独核查此前已入库的点，优先处理能与成功副本明确区分的反例。
