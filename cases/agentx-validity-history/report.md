# 七个标记无效却正式发布的 AgentX 历史测点

2026 年 12 月 5 日采证 · InferenceX 公开看板 · 2026 年 7 月 29 日至 12 月 5 日 · 13 个模型 · 648 个来源运行

[交互逐点清单](ledger.html) · [逐点 CSV](matching/points.csv) · [复现脚本](verify.sh)

## 历史上存在真实反例

**【已证实事实】公开生产看板的 6,448 个历史 AgentX 点中，至少 7 个对应的原始汇总明确写有 `metadata.submission_valid=false`。因此，这个标记在这些历史发布流程中没有起到逐点否决的作用。** 六个点在历史曲线上有正吞吐量，一个点因运行取消只完成一次请求，最终以零吞吐写入生产。七点均可用官方历史图表 API 按日期和源运行查回。采证时七点均不在最新数据集中。这个结论限定在历史版本和检索范围内。

|原始记录状态|正式历史点数|占全部历史点|
|---|---:|---:|
|`true`|6,157|95.487%|
|`false`|7|0.109%|
|已匹配汇总、字段缺失|0|0%|
|未取得可归属的原始汇总|284|4.404%|
|合计|6,448|100%|

**两个分母分别回答两个问题。** 全部正式历史点中已证实的反例占 7/6,448，给出下界。可核查原始标记的 6,164 点中，反例占 7/6,164（0.114%）。在明确指向公开 InferenceX 仓库的 6,177 点内，原始工件覆盖率达 99.79%。其余来源的工件可得性有系统差异，无依据用 0.114% 外推。未取得可归属工件的 284 点中，13 点的公开运行已无工件，50 点指向其他仓库，213 点无来源仓库 URL，8 点无正数来源运行 ID。字段缺失为零只适用于已匹配的原始汇总。看板 API 本身不携带这一标记。

![历史前沿上的点 439301，显示每芯片吞吐 778.462 和 P90 交互速度 20.713](visibility/browser/chart-439301.png)

*历史点 #439301 · MI325X · 并发 2。来源工件标记为 false，图表开启最优筛选后仍保留此点。见[浏览器记录](visibility/browser/observations.json)。*

## 哪个反例能回答哪个问题

|要核实的问题|最有辨识力的证据|
|---|---|
|无效点真的显示在历史性能图上吗？|[点 #439301](https://inferencex.semianalysis.com/zh/infx/inference/agentic/439301) 是 GLM-5.2、MI325X、并发 2。TTFT 时间覆盖率 93.03%，未达 98%，源作业和源运行均失败。历史图仍给出 **778.46172 tok/s/chip**，打开 best 与 optimal 筛选也保留。见[主图截图](visibility/browser/chart-439301.png)、[原始标记](matching/siblings/9014449911.profile_export_aiperf.json)与[作业链](audit/trace.json)。|
|有直接写明生产目标和点 ID 的回执吗？|[点 #445010](https://inferencex.semianalysis.com/zh/infx/inference/agentic/445010) 的[生产接收作业](https://github.com/SemiAnalysisAI/InferenceX-app/actions/runs/38788334369/job/116606047684)同时打印 `production`、来源运行 `38451594384` 和 `[445010] … conc=24 tput=0`。[原始工件](matching/siblings/11868038479.profile_export_aiperf.json)记录 `run_cancelled`，1 个成功请求。官方历史视图返回坐标 (0, 0)。见[回执摘录](publication/445010/app-job.txt)。|
|成功重试为何没能纠正它？|当时同配方的成功重试有 2,543 个成功请求。逐作业写入后，整批聚合末尾的失败行覆盖成功行。取真实输入，用当时 App 的映射与 SQL 在临时数据库[重放](publication/445010/order.json)，吞吐依次为 **0 → 11,984.78628 → 0 tok/s/chip**。只反转整批内两行顺序，最终值为 11,984.78628。[次日修复](https://github.com/SemiAnalysisAI/InferenceX-app/pull/1374)针对重试去重，不能据此认定已实现标记检查。|
|只检查作业成功或请求错误率足够吗？|8 月六个点的请求错误率都是零。其中三个 MiniMax-M3 作业内层回放失败，外层作业结果为成功。六点均能从逐请求时间戳[复算](audit/recomputed.json)出对应的覆盖不足，五点阈值 98%，一点为 95%。|

## 如何从看板点找到原始标记

**正式发布的操作定义**是出现在公开生产历史 API 的已发布曲线快照中，不含非正式 PR 预览。统一按看板点 ID 去重，保留原始来源运行及尝试。按仓库登记的 24 个模型键查询 [AgentX 历史接口示例](https://inferencex.semianalysis.com/api/v1/benchmarks/history?model=glm5.2&benchmarkType=agentic_traces)，并与可用性列表和最新数据集交叉检查。7,291 条返回记录去除 551 次模型别名重复和 292 次跨快照重复，得 6,448 个点。每点均有自身来源运行的快照。此口径可覆盖历史上已被更新点取代的记录，无法覆盖已删除或从未进入当前可查询快照的记录。

**逐点归属**采用源运行加请求统计，匹配过程不使用有效性标记。6,163 个点的 18 项时延和 token 统计在单位换算及舍入容差内唯一吻合。#445010 只有 8 项可比较时延，另以同后缀聚合、配方指纹、请求数、测量时窗和生产回执确认身份。7 份原始汇总、7 份同后缀聚合与 API 均完成[逐字段对照](matching/siblings/manifest.json)。七个聚合均未传递该标记。从工件反向检索得到 26 份 `false` 原始汇总，15 份与同运行正式点的测量不符，4 份的源运行不在总体，余下 7 份才可计入。[反向清单](matching/false-artifacts.jsonl)保留了排除理由。

**回执可得性分两档。** #445010 有带 ID 的接收日志及生产派发。8 月六点有源作业日志、原始摘要、聚合、生产派发和官方历史点，四个时间上相符的 App 接收作业日志均返回 HTTP 410。这六点可以确认历史正式发布，但无法提供逐点写入回执或确定最后一次改写发生在哪次入库。我们没有访问生产数据库或内部审计日志。

## 复查与使用建议

- 要复核数量，打开[逐点清单](ledger.html)，按状态、点 ID 或来源运行筛选。原始清单见 [CSV](matching/points.csv) 和 [JSONL](matching/points.jsonl.gz)，[统计 JSON](matching/counts.json)提供按月份、模型和来源拆分的结果。
- 要复核原因，先读[六点逐请求复算](audit.md)，再看[生产回执与真实 SQL 顺序实验](publication.md)。要判断对图表的影响，读[历史视图与浏览器](visibility.md)。[范围](population.md)、[下载过程](acquisition.md)、[匹配规则](matching.md)和[不可得项补查](supplemental.md)说明各自的证据边界。
- 复用这些历史数据进行性能比较时，建议单列 7 个已知无效点与 284 个状态未知点。若要保证未来逐点有效，建议保留 `submission_valid`、原因、工件 ID 和实际生成尝试，在生产写入前逐点校验，并对缺失字段单独处理。可用这七对原始与聚合工件做回归测试，同时检验重试行序不会覆盖合格结果。

在本目录运行 `bash verify.sh` 可离线复核清单、统计、反例身份、覆盖率、派发及视图。`bash verify.sh --full` 另核对历史 Git 代码、重放 SQL 并检验离线阅读器。依赖与联网重新采集方式见[复现说明](acquisition.md)。[上次十点案例](../agentx-public-point/report.html)仍保留原始观测范围。


---

## 原始标记为 false 的点是否出现在正式图表

[返回总报告](README.md) · [历史查询分母](population.md) · [匹配方法](matching.md) · [七点四种视图的逐项响应](visibility/api/points.json) · [浏览器选中读数与链接](visibility/browser/observations.json)

**【已证实事实】7/7 个点能从生产域名的历史图表按 ID 找到，其中 6 个有正吞吐。** 先据已下载工件中的 `metadata.submission_valid=false` 与同运行测量指纹完成[逐点匹配](matching/false.jsonl.gz)，再查公开图表。按 `runId` 精确查询与按 `date` 截至当天查询，两条路径都返回这七个点，`benchmark-siblings` 也全部返回原 GitHub 运行和点 ID。**其中 #439301、#440062 两个点在该硬件/精度、每卡总吞吐指标下，开启最优点和每 SKU 最佳筛选后仍然出现在历史前沿。** 另外五个可以在关闭这两项筛选后查到。七个均未出现在本次当前曲线查询中。发布、默认筛选与当前快照是不同问题。

### 1. 实际 API 响应

2026-12-05 请求生产站 `/api/v1/views/inference`，固定 `scenario=agentic-traces`、`metric=y_tpPerGpu`、模型、硬件与精度。默认横轴为 P90 交互速度。依次查询精确运行、历史日期、相同历史日期开启 `best=true&optimal=true`、无时间限制的当前曲线。除第三种状态外，明确设置 `best=false&optimal=false` 保留非前沿点。四种请求均无 `unofficialrun` 参数。另用 `/api/v1/benchmark-siblings?id=…` 对照详情 ID 和来源运行。原始请求 URL、响应时间和 SHA-256 见 [HTTP 清单](visibility/api/http.json)。

| 点详情 | 日期 | 模型 / 硬件 / 计算框架 | 并发 | 主图 x（tok/s/user） | 主图 y（tok/s/chip） | 截至当天，仅最优与每 SKU 最佳 |
|---|---|---|---:|---:|---:|---|
| [#439242](https://inferencex.semianalysis.com/zh/infx/inference/agentic/439242) | 08-08 | GLM-5.2 / B200 / SGLang | 16 | 10.154918 | 2602.39471 | 隐藏 |
| [#439301](https://inferencex.semianalysis.com/zh/infx/inference/agentic/439301) | 08-08 | GLM-5.2 / MI325X / SGLang | 2 | 20.712510 | 778.46172 | **保留** |
| [#439555](https://inferencex.semianalysis.com/zh/infx/inference/agentic/439555) | 08-12 | MiniMax M3 / MI355X / vLLM | 4 | 36.363636 | 3170.30237 | 隐藏 |
| [#439560](https://inferencex.semianalysis.com/zh/infx/inference/agentic/439560) | 08-12 | MiniMax M3 / MI355X / vLLM | 1 | 52.576236 | 2115.26933 | 隐藏 |
| [#439567](https://inferencex.semianalysis.com/zh/infx/inference/agentic/439567) | 08-12 | MiniMax M3 / MI355X / vLLM | 1 | 53.022269 | 4240.80449 | 隐藏 |
| [#440062](https://inferencex.semianalysis.com/zh/infx/inference/agentic/440062) | 08-19 | GLM-5.2 / MI355X / ATOM | 8 | 69.930070 | 10015.67539 | **保留** |
| [#445010](https://inferencex.semianalysis.com/zh/infx/inference/agentic/445010) | 10-15 | Kimi K3 / MI355X / vLLM | 24 | 0（横轴值不可用） | 0 | 隐藏 |

#445010 的 `tput_per_gpu` 为 0，历史行缺少有效的 `p90_itl`/`p90_intvty`。视图返回坐标 (0,0)，只说明该 ID 在返回集合中，无法把它当作有意义的成功运行或据此判定用户速度为零。六个正吞吐点给出独立的反例。表中的“保留”限定该日期、轴、硬件和精度，未声称当时网站首页默认选中该模型，或当年页面外观与今天相同。

### 2. 在公开主图实际点选

**[打开 #439301 的历史图表](https://inferencex.semianalysis.com/zh/infx/inference/glm-5-3?i_gpus=mi325x_sglang&i_seq=agentic-traces&i_prec=fp8&i_metric=y_tpPerGpu&i_best=1&i_optimal=1&i_xmode=interactivity&g_runid=31229823255&g_rundate=2026-08-08)。** 该点位于红色历史前沿上。浏览器使用无登录 Chromium，依据可见坐标轴定位并点击点，面板读到单节点、8 芯片、TP8、并发 2、x=20.713、y=778.462。详情链接含 `/agentic/439301`，来源指向 [31229823255](https://github.com/SemiAnalysisAI/InferenceX/actions/runs/31229823255)。数字均与原始图表 API 舍入至三位小数一致。

[查看主点截图原文件](visibility/browser/chart-439301.png)

**[打开 #439242 的历史图表](https://inferencex.semianalysis.com/zh/infx/inference/glm-5-3?i_gpus=b200_sglang&i_seq=agentic-traces&i_prec=fp4&i_metric=y_tpPerGpu&i_best=0&i_optimal=0&i_xmode=interactivity&g_runid=31141585420&g_rundate=2026-08-08)。** 该点位于绿色前沿之外，关闭筛选后可以点击。面板读到单节点、8 芯片、TP8、并发 16、x=10.155、y=2602.395。详情链接含 `/agentic/439242`，来源指向 [31141585420](https://github.com/SemiAnalysisAI/InferenceX/actions/runs/31141585420)。页面标题将 GLM-5.2 与 GLM-5.3 合并展示，身份由具体点 ID 和运行号确认。截图没有嵌入工件字段，`false` 的证据需从同 ID 对应的原始摘要读取。

![关闭最优点筛选后，选中历史曲线之外的 #439242](visibility/browser/chart-439242.png)

**证据边界。** 这是今天的生产站对历史快照的重放，不能复原 2026 年 8 月当日网页逐像素外观。无效标记来自工件，图表只提供发布可见性。单凭点在前沿不能确定曾被哪些用户看到，也不能据此计算对实际采购决策的影响。

### 3. 复算入口

```bash
## 在案例目录执行，校验归档响应哈希并按 ID 重建四种视图
python3 visibility/capture.py visibility/api --offline

## 另建目录重新在线采集，并实际点选两个案例
out=$(mktemp -d)
python3 visibility/capture.py "$out/api"
python3 visibility/browser.py "$out/browser" --api-dir "$out/api"
```

浏览器取证使用 Playwright 1.60.0 与 Chromium，脚本验证详情链接、来源运行与面板坐标。七点端点核验和两点浏览器核验均已实际执行。若未来界面调整，优先检查定位器以及点 ID 是否仍在指定快照，再比较可见性。


---

## 六个覆盖率反例的独立复算与发布追踪

### 逐请求复算检验的是测量时窗的末端

【已证实事实】六份原始摘要都记录 `insufficient_profile_metric_coverage`。逐作业查看 `utils/aiperf` 的 checkout SHA，找到了四个历史 harness 版本。五个点要求两项覆盖率均 ≥98%，#440062 对应的版本已经改为 ≥95%。六点的请求错误率全是 0%。这解释了为什么只核查请求错误率会接受它们。

从[原始逐请求记录](audit/requests/)只取 profiling 阶段。TTFT 的最后观测时刻为所有含 TTFT 的请求中最大的 `request_start_ns + TTFT_ms × 10⁶`。ITL 取存在 `inter_token_latency` 的请求中最大的 `request_end_ns`。每项覆盖率为 `clip((最后观测时刻 − profiling 起点) / 配置时长, 0, 1)`。本例配置时长均为 3,600 秒，起点取摘要中的 UTC `start_time`。它衡量观测信号延伸到窗口何处，无法衡量中间是否连续有样本。来源见[当时的算法](https://github.com/SemiAnalysisAI/agentx-harness/blob/b7b16cf851885567988a643282266bce74e34437/src/aiperf/metrics/accumulator.py#L353-L397)。

|点 ID|TTFT 覆盖率|ITL 覆盖率|历史阈值|未达标项|
|---|---:|---:|---:|---|
|439242|73.77%|74.13%|98%|两项|
|439301|93.03%|100.00%|98%|TTFT|
|439555|96.85%|97.50%|98%|两项|
|439560|97.42%|97.47%|98%|两项|
|439567|97.19%|97.23%|98%|两项|
|440062|65.49%|66.70%|95%|两项|

[复算脚本](audit/recompute.py)从原始时间戳算出 12 个比值，再与记录值比较。最大绝对差为 1.531×10⁻¹⁰ 以内，摘要起点只精确到微秒。每项的样本数、末次纳秒时间戳、算得值与记录值见[明细](audit/recomputed.json)。复算确认六次判断均符合各自版本的规则。时窗提前失去信号的更深层原因，例如轨迹耗尽或服务行为，需要更细的运行证据。

### 作业失败如何与正式发布同时发生

[源作业与派发原日志](audit/inputs/)及[带行号的摘录](audit/trace.json)支持三条具体路径。每个原始 ZIP 和配套聚合 ZIP 的数字 ID 均可在同一作业找到。表中的作业链接在 GitHub 上可能只剩元数据，存档原日志可离线读取。

- **#439242 与 #440062** 的工件在 attempt 1 生成。源作业失败后 `always()` 上传，生产看板分别链接 attempt 3 和 2。摘要与聚合数值都对应较早的失败尝试。按看板 URL 的 attempt 过滤会漏掉这两项。
- **#439301** 的作业和源运行 attempt 1 都是 `failure`。合并作业仍向生产目标派发这个源运行 ID，官方历史点保留其配套聚合数值。这个反例无需借助重试来解释。
- **#439555、#439560、#439567** 的内层回放与 Slurm 命令均报退出码 1。MI355X 启动脚本继续执行清理，未把 `srun` 的失败状态传回，外层错误率检查通过，三个源作业均记为 `success`。日志的命令顺序、启动脚本尾部及作业结论互相印证。仅要求源作业成功也会漏掉这三项。

### 与历史代码和生产回执逐项对应

|点 ID|源作业结果|代码与生产派发|时间匹配的接收端|
|---|---|---|---|
|[439242](https://github.com/SemiAnalysisAI/InferenceX/actions/runs/31141585420/job/92752700218)|failure，attempt 1|[时长阈值](https://github.com/SemiAnalysisAI/agentx-harness/blob/b7b16cf851885567988a643282266bce74e34437/src/aiperf/common/scenario/inferencex_agentx_mvp.py#L35-L40) · [无效原因](https://github.com/SemiAnalysisAI/agentx-harness/blob/b7b16cf851885567988a643282266bce74e34437/src/aiperf/records/records_manager.py#L2126-L2142) · [请求错误率](https://github.com/SemiAnalysisAI/InferenceX/blob/7667f21ba20b0b6ea0fa1cf8d950540d68f023d8/utils/agentic/validation/validate_agentic_result.py#L58-L86) · [上传](https://github.com/SemiAnalysisAI/InferenceX/blob/7667f21ba20b0b6ea0fa1cf8d950540d68f023d8/.github/workflows/benchmark-tmpl.yml#L330-L346) · [派发 31232842323](https://github.com/SemiAnalysisAI/InferenceX/actions/runs/31232842323)|[App 31232878647](https://github.com/SemiAnalysisAI/InferenceX-app/actions/runs/31232878647) · [入库代码](https://github.com/SemiAnalysisAI/InferenceX-app/blob/4097c8c8cc39eee541da2aaeed59434d9638f05a/packages/db/src/ingest-ci-run.ts#L507-L520)|
|[439301](https://github.com/SemiAnalysisAI/InferenceX/actions/runs/31229823255/job/93031505836)|failure，attempt 1|[时长阈值](https://github.com/SemiAnalysisAI/agentx-harness/blob/bcfc235c552a17de6d1a7a5d2345cf012401588d/src/aiperf/common/scenario/inferencex_agentx_mvp.py#L35-L40) · [无效原因](https://github.com/SemiAnalysisAI/agentx-harness/blob/bcfc235c552a17de6d1a7a5d2345cf012401588d/src/aiperf/records/records_manager.py#L2126-L2142) · [请求错误率](https://github.com/SemiAnalysisAI/InferenceX/blob/64b3ca76f8065119e27dbbaac2e9bfa6946c879c/utils/agentic/validation/validate_agentic_result.py#L58-L86) · [上传](https://github.com/SemiAnalysisAI/InferenceX/blob/64b3ca76f8065119e27dbbaac2e9bfa6946c879c/.github/workflows/benchmark-tmpl.yml#L330-L346) · [派发 31283264306](https://github.com/SemiAnalysisAI/InferenceX/actions/runs/31283264306)|[App 31283288612](https://github.com/SemiAnalysisAI/InferenceX-app/actions/runs/31283288612) · [入库代码](https://github.com/SemiAnalysisAI/InferenceX-app/blob/25e1464c64b223222d52f26c8ea1cc447e62d801/packages/db/src/ingest-ci-run.ts#L507-L520)|
|[439555](https://github.com/SemiAnalysisAI/InferenceX/actions/runs/31558297538/job/93995347716)、[439560](https://github.com/SemiAnalysisAI/InferenceX/actions/runs/31558297538/job/93995347676)、[439567](https://github.com/SemiAnalysisAI/InferenceX/actions/runs/31558297538/job/93995347699)|success，attempt 1|[时长阈值](https://github.com/SemiAnalysisAI/agentx-harness/blob/49634d1c6c2e6dcc18979d704a65e7c7064efc49/src/aiperf/common/scenario/inferencex_agentx_mvp.py#L35-L40) · [无效原因](https://github.com/SemiAnalysisAI/agentx-harness/blob/49634d1c6c2e6dcc18979d704a65e7c7064efc49/src/aiperf/records/records_manager.py#L2126-L2142) · [请求错误率](https://github.com/SemiAnalysisAI/InferenceX/blob/691b8f79c5c0dfd840f4fbf766354668b8aa85fe/utils/agentic/validation/validate_agentic_result.py#L58-L86) · [上传](https://github.com/SemiAnalysisAI/InferenceX/blob/691b8f79c5c0dfd840f4fbf766354668b8aa85fe/.github/workflows/benchmark-tmpl.yml#L330-L346) · [Slurm 启动](https://github.com/SemiAnalysisAI/InferenceX/blob/691b8f79c5c0dfd840f4fbf766354668b8aa85fe/runners/launch_mi355x-amds.sh#L316-L332) · [派发 31605973416](https://github.com/SemiAnalysisAI/InferenceX/actions/runs/31605973416)|[App 31606058849](https://github.com/SemiAnalysisAI/InferenceX-app/actions/runs/31606058849) · [入库代码](https://github.com/SemiAnalysisAI/InferenceX-app/blob/f3c582d3e70d1a6514a6720cf82abf19603ac6da/packages/db/src/ingest-ci-run.ts#L507-L520)|
|[440062](https://github.com/SemiAnalysisAI/InferenceX/actions/runs/31765309673/job/94660184400)|failure，attempt 1|[时长阈值](https://github.com/SemiAnalysisAI/agentx-harness/blob/754356e9a39acc6cc6afb242d123bb57c3fb6f75/src/aiperf/common/scenario/inferencex_agentx_mvp.py#L35-L40) · [无效原因](https://github.com/SemiAnalysisAI/agentx-harness/blob/754356e9a39acc6cc6afb242d123bb57c3fb6f75/src/aiperf/records/records_manager.py#L2126-L2142) · [请求错误率](https://github.com/SemiAnalysisAI/InferenceX/blob/d4f825b1101604b5126b18b3ff024207b27c803e/utils/agentic/validation/validate_agentic_result.py#L58-L86) · [上传](https://github.com/SemiAnalysisAI/InferenceX/blob/d4f825b1101604b5126b18b3ff024207b27c803e/.github/workflows/benchmark-tmpl.yml#L330-L346) · [派发 32208849279](https://github.com/SemiAnalysisAI/InferenceX/actions/runs/32208849279)|[App 32208902847](https://github.com/SemiAnalysisAI/InferenceX-app/actions/runs/32208902847) · [入库代码](https://github.com/SemiAnalysisAI/InferenceX-app/blob/28e8173332944b4b77869390ee883c4764eb6bf8/packages/db/src/ingest-ci-run.ts#L549-L562)|

[代码清单](audit/code.json)含路径、提交、Git blob ID、行号和摘录。harness 的提交直接取自源作业子模块 checkout。InferenceX 的四个临时 PR merge 提交在本次按 SHA 获取时已不可得。日志仍记录了实际 checkout 与双亲提交，我们用双亲执行 `git merge-tree --write-tree`，并核对重建树的子模块 SHA 与作业一致。对引用的 InferenceX 文件，表中链接指向与重建树 blob 完全相同的父提交。重建结果不能证明整个临时树逐字节等于当年的 checkout。

**回执边界。** 四份合并日志都写明 `source-run-id`、`merge-run-id`、`database-target=production`。在派发命令日志时间前 1 秒至后 60 秒内，按 `repository_dispatch` 和 App 工作流名各查到一个成功运行。四个接收作业日志均返回 HTTP 410，接收运行各有零个现存工件。按创建日期和 App 运行 ID 在同一 GCS 备份桶补查，四次均未找到日志 ZIP。其对应关系是基于时间和流程名称的推断。六个点的生产状态有官方历史视图、逐点详情、原始及聚合数值支持，无法从接收日志核验具体写入语句或排除后来的重放。直接打印点 ID 的接收端回执见 [#445010 案例](publication.md)。

从案例目录运行 `python3 audit/trace.py`、`python3 audit/code.py`、`python3 audit/recompute.py` 可分别重建作业链、历史源码摘录与覆盖率。前者与后者加 `--online` 会补下载缺失的缓存，前者使用已登录的 gh 和 httpx，后者使用 requests。三仓保留在项目根目录，若在新克隆中缺少 PR head，可给 `audit/code.py` 加 `--fetch`。


---

## 两个真实反例的发布溯源

核验日为 2026-12-05（北京时间），下述运行时间以 UTC 记。这里的“公开”指正式历史 API 能返回点 ID 和测值，图中是否画点、能否进入前沿、能否读取 GPU 遥测各有独立条件。本章的两点取自[全量看板记录](population/points.jsonl)。[逐点匹配结果](matching/false.jsonl.gz)和[批量发布链核验](audit/trace.json)另行保留。

### 核心结论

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

### 一、#445010 为什么能在重试成功后保留失败数值

#### 1. 从首次失败到成功重试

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

#### 2. 校验拦住了当次作业，失败副本仍在工件中

[当时 harness](https://github.com/SemiAnalysisAI/agentx-harness/blob/0f885254c30522e58b601848ca70d5bed1662694/src/aiperf/exporters/aggregate/aggregate_base_exporter.py#L132-L150)在取消时设置 false 并附 `run_cancelled`。[InferenceX 评分](https://github.com/SemiAnalysisAI/InferenceX/blob/542351007aacb4ed44d611eb15fe2c1f0a7fa01b/inferencex-e2e/infx/bench/agentic/run.py#L179-L200)先构建聚合，再检查回放、聚合、请求错误率与功耗等状态。[请求校验器](https://github.com/SemiAnalysisAI/InferenceX/blob/542351007aacb4ed44d611eb15fe2c1f0a7fa01b/inferencex-e2e/infx/results/agentic/validate_agentic_result.py#L48-L87)的错误率独立于布尔字段，23/24 已超过[10% 阈值](https://github.com/SemiAnalysisAI/InferenceX/blob/542351007aacb4ed44d611eb15fe2c1f0a7fa01b/inferencex-e2e/infx/bench/agentic/run.py#L31-L35)。不能只凭最终退出码判断哪个检查先导致取消，原始原因代码能确认取消，但无法单凭该字串断定是人工中止。

[聚合构建](https://github.com/SemiAnalysisAI/InferenceX/blob/542351007aacb4ed44d611eb15fe2c1f0a7fa01b/inferencex-e2e/infx/results/agentic/__init__.py#L197-L225)只取指定 metadata，[工作流](https://github.com/SemiAnalysisAI/InferenceX/blob/542351007aacb4ed44d611eb15fe2c1f0a7fa01b/.github/workflows/benchmark-tmpl.yml#L359-L375)以 `always()` 保存 AgentX 产物。故单次失败可以同时留下可读取的原始 ZIP 和 bmk ZIP。本例的发布单位是随后成功的**整个 run**。API 返回的 attempt 3 标示发布源运行的最后尝试，无法代表每一个工件都由第三次尝试生成。

#### 3. 生产日志与真实 SQL 的顺序相符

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

### 二、#439242 为什么有正吞吐仍然无效

[源运行 31141585420](https://github.com/SemiAnalysisAI/InferenceX/actions/runs/31141585420)的[第一次 C16 作业](https://github.com/SemiAnalysisAI/InferenceX/actions/runs/31141585420/job/92752700218)在 2026-08-07 04:45:25–05:46:05 产生结果。实际测试合并提交为 `eceb9d7de3d8bb8a438b823617378e5573b725ba`，使用子模块 harness 提交 `b7b16cf851885567988a643282266bce74e34437`。原始导出自报 AIPerf 0.12.0，此时尚不能按较晚的 AgentX wheel 版本求对应实现。

[原始 GCS ZIP](publication/439242/8983565236.zip)中的 `aiperf_artifacts/logs/aiperf.log` 记录一小时目标时长和 **TTFT 73.8%、ITL 74.1%** 的覆盖率，门槛为 **98.0%**。这里的百分比描述时间覆盖，与请求成功比例不同。[当时的覆盖校验](https://github.com/SemiAnalysisAI/agentx-harness/blob/b7b16cf851885567988a643282266bce74e34437/src/aiperf/records/records_manager.py#L1816-L1836)生成致命错误并[设置无效原因](https://github.com/SemiAnalysisAI/agentx-harness/blob/b7b16cf851885567988a643282266bce74e34437/src/aiperf/records/records_manager.py#L2128-L2144)，[控制器](https://github.com/SemiAnalysisAI/agentx-harness/blob/b7b16cf851885567988a643282266bce74e34437/src/aiperf/controller/system_controller.py#L675-L690)消费致命错误。请求存在且可计算统计量，不能据此推断测满了规定时长。原始结果未取消，归档的 456 个成功请求与[同后缀 bmk](publication/439242/8983562945.zip)一致。[当时基线提交的独立请求校验器](https://github.com/SemiAnalysisAI/InferenceX/blob/7667f21ba20b0b6ea0fa1cf8d950540d68f023d8/utils/agentic/validation/validate_agentic_result.py#L49-L91)看错误计数与阈值，场景时间覆盖由 harness 检查。正式 bmk 不携带 `submission_valid`。本次对旧测试合并 SHA 的原始校验文件请求返回 404，所链接的是作业日志记录的基线版本，更多交叉核验见[历史代码审计](audit/links.md)。

[三次 C16 作业](publication/439242/jobs.json)依次失败、失败、成功，第三次原始包 9012457399 记录 true、655 成功。公开点链接的是 attempt 3，**中位 TTFT 64.23350 秒和总吞吐 2,602.39471 token/s/GPU 对应第一次的失败副本**。在[公开点记录](publication/439242/point.json)与 GCS 原始汇总、同名聚合之间，TTFT 和 E2EL 的 8 个分位数均对上。全量匹配器还比较输入与输出长度。成功重试的数据无法解释此点的完整数值。

[PR #2448](https://github.com/SemiAnalysisAI/InferenceX/pull/2448)经 `/stage-results 31141585420` 与 `/reuse-sweep-run` 后于 2026-08-08 01:31:21 合并。[合并作业](https://github.com/SemiAnalysisAI/InferenceX/actions/runs/31232842323)备份日志记录 `source-run-id=31141585420`、`merge-run-id=31232842323`、`database-target=production`，见[批量核验的原始日志节选](audit/trace.json)。01:32:17 的 [App 作业 31232878647](https://github.com/SemiAnalysisAI/InferenceX-app/actions/runs/31232878647)为成功，提交为 `4097c8c8cc39eee541da2aaeed59434d9638f05a`，[映射器](https://github.com/SemiAnalysisAI/InferenceX-app/blob/4097c8c8cc39eee541da2aaeed59434d9638f05a/packages/db/src/etl/benchmark-mapper.ts#L203-L220)和[冲突更新](https://github.com/SemiAnalysisAI/InferenceX-app/blob/4097c8c8cc39eee541da2aaeed59434d9638f05a/packages/db/src/etl/benchmark-ingest.ts#L31-L42)允许有成功请求的副本入库。

**证据缺口。** GitHub 原始 artifact 查询返回 404，GCS 备份仍可下载，已核验完整 ZIP 的 MD5 与 GCS 对象元数据相同。App [作业日志](https://github.com/SemiAnalysisAI/InferenceX-app/actions/runs/31232878647/job/93040000897)读取返回 HTTP 410，未找到可下载的逐点生产回执。公开归档能确认目标生产分发、时间上对应的成功 App 作业和当前正式点来源，无法证明 #439242 在该次写入的确切顺序，也不能排除后续重导入。没有把 #445010 的覆盖顺序直接套到该点。详见[身份、版本和读取错误记录](publication/439242/chain.json)。

### 三、复现方式与建议

在案例目录运行前两条命令即可离线核查。第一条使用 Python 标准库重算 ZIP 校验和、比较 8 个分位数并关联作业时间、点身份、回执和整批双行。第二条使用 Bun 1.3.14、PGlite 0.5.16、postgres.js 3.4.9 和历史 App 的真实 SQL，在临时目录把结果逐字对比[保存的实验输出](publication/445010/order.json)。测试驱动使用较新 App 的 PGlite socket 适配器，业务代码与迁移均取自历史提交。依赖没有本地缓存时去掉 `OFFLINE=1`。两条命令已实际执行。

```bash
python3 publication/verify_cases.py
OFFLINE=1 bash publication/replay_order.sh
```

如需重新获取在线证据，在案例副本运行 [collect_cases.py](publication/collect_cases.py) 和 [collect_retry.py](publication/collect_retry.py)，需要 requests、可用的 GCS 公共对象和 GitHub Actions 读取权限。GitHub 工件和日志会过期，保留本地副本用于离线复核。下载没有触发工作流或写入生产环境。[校验结果](publication/verified.json)包含原始成员 SHA-256。

**务实建议。** 判断历史榜单时同时记录 run ID、原始 artifact ID、实际生成 attempt、点 ID 和配方指纹。保留发布时的三态合规字段与原因，在最终写入处明确筛选规则。对同键多副本增加“一次失败、随后成功、整批逆序”的回归测试。修复选择规则后，还需要单独核查此前已入库的点，优先处理能与成功副本明确区分的反例。


---

## 统计分母如何确定

[返回总报告](README.md) · [总体统计](population/summary.json) · [6,448 个点的原始历史行](population/points.jsonl) · [来源运行映射](population/runs.jsonl) · [请求与响应哈希](population/responses/http.json)

**【已证实事实】截至 2026-12-05，公开历史接口覆盖 6,448 个独立 AgentX 测点、648 个内部运行，物理测量日期字段从 2026-07-29 到 2026-12-05。** 同时查询的最新接口只返回其中 1,880 个点，单查最新会遗漏 4,568 个（70.84%）。这里的“正式发布”以生产域名上无需指定非官方运行就能读取的历史记录为总体。具体反例另核对历史视图、运行与摄取证据。[详见图表验证](visibility.md)。

### 1. 从模型注册表到物理测点

| 步骤 | 数量 | 方法 |
|---|---:|---|
| 查询模型键 | 24 | 固定版本的 [注册表](https://github.com/SemiAnalysisAI/InferenceX-app/blob/3aa13aded9b8636c8c1ef3594f8a75303415ee7f/packages/constants/src/models.ts) 所有 `dbKeys` 与[生产可用性](https://inferencex.semianalysis.com/api/v1/availability)全部模型键求并集，包含隐藏、旧版本和无 AgentX 数据的键 |
| 历史响应行 | 7,291 | 逐键调用 [benchmarks/history](https://inferencex.semianalysis.com/api/v1/benchmarks/history?model=dsv4&benchmarkType=agentic_traces)，设置 `benchmarkType=agentic_traces`，无日期、并发、精度、硬件和前沿筛选，不传 `unofficialrun`。24 次均成功 |
| 唯一点与快照的组合 | 6,740 | 对 `(id, curve_workflow_run_id, curve_date)` 去重，去掉因模型别名返回的 551 行 |
| 唯一物理测点 | **6,448** | 仅按 `benchmark_results.id` 去重，去掉旧点被追加曲线继承的 292 次额外出现。相同 ID 的非快照字段逐个相等，每个点都能选到自己的原始快照 |
| 实际模型 / 内部运行 | **13 / 648** | 点行的 `model` 按存储键计数，运行按 `workflow_run_id`，不用 `curve_workflow_run_id` 当工件来源 |
| 最新视图交叉核对 | 1,880 | 逐键调用 [benchmarks](https://inferencex.semianalysis.com/api/v1/benchmarks?model=dsv4) 后只取 AgentX 并按 ID 去重。全部在历史总体中 |
| 可用性交叉核对 | 637 / 637 | 按模型、日期、硬件、框架和精度投影，历史接口包含可用性端点的全部 637 个组合，另有 1 个可用性未列出的历史组合，即 `kimik3/2026-08-18/gb200/dynamo-vllm/fp4`，含 13 个原始工件不可得的点 |

**为何可以取旧曲线。** [路由](https://github.com/SemiAnalysisAI/InferenceX-app/blob/3aa13aded9b8636c8c1ef3594f8a75303415ee7f/packages/app/src/app/api/v1/benchmarks/history/route.ts#L48-L87)接入 AgentX 历史查询，跨数据库读取后合并。查询按曲线分组生成 `ranked_runs`，历史分支用所有已排名运行作为种子，每个种子可追溯兼容的追加旧点。返回两套日期与运行，即原点所属运行和曲线快照运行。历史分支有意删去 10 个均值/标准差字段以缩减载荷，其余指标保留。没有任何历史行直接返回 `submission_valid`，状态只能从原始测量摘要核实。见 [benchmark-query-cache.server.ts L66-74](https://github.com/SemiAnalysisAI/InferenceX-app/blob/3aa13aded9b8636c8c1ef3594f8a75303415ee7f/packages/app/src/lib/benchmarks/benchmark-query-cache.server.ts#L66-L74)、[benchmarks.ts L143-164](https://github.com/SemiAnalysisAI/InferenceX-app/blob/3aa13aded9b8636c8c1ef3594f8a75303415ee7f/packages/db/src/queries/benchmarks.ts#L143-L164)、[benchmarks.ts L231-245](https://github.com/SemiAnalysisAI/InferenceX-app/blob/3aa13aded9b8636c8c1ef3594f8a75303415ee7f/packages/db/src/queries/benchmarks.ts#L231-L245)、[benchmarks.ts L327-355](https://github.com/SemiAnalysisAI/InferenceX-app/blob/3aa13aded9b8636c8c1ef3594f8a75303415ee7f/packages/db/src/queries/benchmarks.ts#L327-L355)。

### 2. 来源分层

| API 返回的来源 | 运行 | 测点 |
|---|---:|---:|
| SemiAnalysisAI/InferenceX | 613 | 6,177 |
| NVIDIA/nv-perf-sa-review | 3 | 39 |
| SemiAnalysisAI/InferenceX-Private-TPU | 2 | 11 |
| 来源仓为空，`reproduce` 返回正 GitHub 运行号 | 29 | 213 |
| 来源仓为空，`reproduce` 返回 `github_run_id=-4`、attempt=0 | 1 | 8 |
| **合计** | **648** | **6,448** |

针对 30 个无 `run_url` 的内部运行，选择代表点 ID 请求 [reproduce](https://inferencex.semianalysis.com/api/v1/reproduce?id=442048)，只保存 `id/run` 元数据，复查所属运行号、尝试与 SHA。负号只是数据库记录的标识，不能作为 GitHub Actions 运行号使用。项目文档说明允许清空非公开仓来源地址，也会给 CI 外部快照分配负号。对单个空 URL，无法据此反推出原仓或认定原始摘要缺字段。见 [reproduce.ts L173-200](https://github.com/SemiAnalysisAI/InferenceX-app/blob/3aa13aded9b8636c8c1ef3594f8a75303415ee7f/packages/db/src/queries/reproduce.ts#L173-L200)、[data-pipeline.md L121-132](https://github.com/SemiAnalysisAI/InferenceX-app/blob/3aa13aded9b8636c8c1ef3594f8a75303415ee7f/docs/data-pipeline.md#L121-L132)、[data-pipeline.md L708-714](https://github.com/SemiAnalysisAI/InferenceX-app/blob/3aa13aded9b8636c8c1ef3594f8a75303415ee7f/docs/data-pipeline.md#L708-L714)。逐模型/月数量见[统计 JSON](population/summary.json)。

### 3. 证据边界与复现

**总体是采集时仍在生产历史接口中的点。** SQL 的曲线行只汇集无 `br.error` 的记录，`latest_workflow_runs` 按 GitHub 运行号选择最高尝试。已删除、已被新尝试替代、只在预览或非官方覆盖层出现的点不可由本次接口恢复。以历史查询做统计能覆盖已被新运行替换的旧曲线，但不能穷尽数据库所有曾写入或曾短暂展示的行。不同请求经过 CDN，无法保证严格同一事务时刻。首次枚举与正式存档两轮结果逐字节相同，当前视图、可用性也作了独立交叉核验。见 [023_benchmark_curve_run_lines.sql L35-50](https://github.com/SemiAnalysisAI/InferenceX-app/blob/3aa13aded9b8636c8c1ef3594f8a75303415ee7f/packages/db/migrations/023_benchmark_curve_run_lines.sql#L35-L50)、[011_append_only_curves.sql L19-23](https://github.com/SemiAnalysisAI/InferenceX-app/blob/3aa13aded9b8636c8c1ef3594f8a75303415ee7f/packages/db/migrations/011_append_only_curves.sql#L19-L23)。

```bash
## 在案例目录离线重算，校验响应哈希、分母和运行映射
python3 population/census.py population --offline

## 重新采集，使用新目录。需要 Python 3.9+ 与 curl
out=$(mktemp -d)
python3 population/census.py "$out"
```

`responses/http.json` 将 URL 对应到请求时间与 SHA-256，逐个归档已解码响应，重复载荷只保存一份。`reproduce` 只保留允许公开的来源字段及完整响应摘要。查询模型键见 [models.txt](population/models.txt)。更新注册表时同步从目标版本 `Object.values(MODEL_REGISTRY).flatMap(m => m.dbKeys)` 提取，脚本也会合并在线可用性里的新键。输出中的 `points.jsonl` 保留历史 API 返回的原始行，最终 true/false 等判定见[逐点匹配结果](matching/points.jsonl.gz)。


---

## 原始工件检索与复现

### 两处下载源覆盖了哪些工件

2026 年 12 月 5 日查询两处公开存储。第一处是 InferenceX-app [内置的 GCS 备份桶](https://github.com/SemiAnalysisAI/InferenceX-app/blob/3aa13aded9b8636c8c1ef3594f8a75303415ee7f/packages/db/src/lib/gcs-artifacts.ts#L1-L19)，可匿名读取，按 7 月 1 日至 12 月 5 日共 158 个日期前缀分页列举 `agentic_*` 和 `bmk_agentic_*` ZIP，实际对象日期为 7 月 28 日至 11 月 11 日。[目录](backup/artifacts.jsonl.gz)含 12,037 条，下载地址固定到对象的 generation。第二处是 [GitHub Actions 工件接口](https://docs.github.com/en/rest/actions/artifacts#list-workflow-run-artifacts)，按来源运行分页列出，下载使用具有公开仓库读取权限的 gh。[613 份目录](acquisition/runs/)对应总体中全部明确指向公开 InferenceX 的运行。不同来源的可用期互补。

|枚举或读取步骤|数量|单位|
|---|---:|---|
|GCS 原始 `agentic_*`|6,323|ZIP|
|GitHub 可用原始 `agentic_*`|5,472|ZIP|
|两个目录的交集|4,605|工件 ID|
|GitHub 额外补充|867|ZIP|
|合并去重，全部已检查|7,190|ZIP|
|含有可读 `profile_export_aiperf.json`|6,483|ZIP，本批各含 1 份|
|可读 ZIP 内无此成员|707|ZIP|
|未完成读取或下载出错|0|ZIP|

[检索覆盖校验](acquisition/check.json)逐 ID 对比应读取和实读的集合。GCS 目录包括没有正式点的源运行，可以用于反向查找失败工件。GitHub 的范围限于正式点指向的公开仓库运行。707 个无摘要的 ZIP 是工件数，其中包括未生成结果的尝试，不能当作看板缺字段点。另见[同源辅助日志补查](supplemental.md)。两处都读过的 5 个工件按 ID、成员路径和摘要 SHA-256 核对后合并。

**对来源不明确或其他仓库的补查。** 对两个外部仓库的 5 个运行，按看板给出的仓库和运行号请求 GitHub 工件接口。另有 29 个运行仅有正数 ID，没有仓库名，额外按公开 InferenceX 仓库检索。34 次请求均返回 HTTP 404，见[逐次请求和时间](acquisition/other-runs.json)与[补查脚本](acquisition/other_runs.py)。这 34 个运行覆盖 263 点。404 限定于给定仓库、路径和读取权限，无法判断工件是否曾存在。另 8 个点没有可用于 Actions 查询的正数运行号。

**字节级验证范围。** 大批量检查使用 HTTP Range 读取 ZIP 末尾目录与所需成员，验证范围、成员长度、CRC32，记录解压后成员的 SHA-256。使用原件解析布尔值，GCS 批量快照保留匹配所需字段，GitHub 批量快照保留解析后的摘要。未对 7,190 个大包逐一下载全包或验证全包 SHA-256。七个反例额外保留[原始摘要字节和配套的完整聚合 ZIP](matching/siblings/)，两个深查案例保留[完整原始 ZIP 和接收端证据](publication/)。六个覆盖率反例的原始请求成员也已保留。压缩 JSONL 每行一条，使用支持串联 gzip 的读取器（如 Python gzip 或 gzip -dc）。

### 在已有快照上离线复查

从案例目录执行以下命令。基本验证使用 Python 3.11+ 标准库、Bash 与常见命令行工具。完整验证还需要项目中的三仓 Git 历史、支持 `merge-tree --write-tree` 的 Git、Bun 与本机已缓存的锁定 npm 依赖、Playwright 及浏览器。报告渲染依赖 markdown-it-py 和 beautifulsoup4，见[版本表](../../reports/tools/reader-requirements.txt)。无需 GPU、云凭据或生产数据库。

```bash
bash verify.sh
bash verify.sh --full
```

[证据校验和](SHA256SUMS)固定交付快照。基本验证从已归档的 API 和原始工件提取物重建总体、7 对证据、四类数量和排除清单，复算时间覆盖率，再检查派发、接收回执、历史与当前图表。完整验证另重建代码摘录，用历史 SQL 和本地 PGlite 重放真实重试记录，检查报告及逐点清单的离线可读性。若首次使用 Bun 且本机无依赖缓存，可先运行 `bash publication/replay_order.sh` 获取锁定依赖。看板在线访问无需认证，GitHub 重新拉取需正常登录的 gh。依赖网络的步骤与离线核验分开。

### 重新采集一轮

从案例目录执行 `bash acquire.sh`。脚本会在新建的临时工作目录保存数据，结束时打印目录名，原快照不变。需 curl、gh、Python 的 requests 与 httpx，本次版本分别为 2.34.2 和 0.28.1。默认 GCS 枚举终点为本次采证日期，可设 `END_DATE` 更新。看板返回的是重采时的历史集合，日期上界只用于 GCS 列举。采集脚本优先读取 GCS，另从 GitHub 补充，接口限额、过期或网络错误可能改变实际可得性。执行各子命令可在中断后复用已有目录。新增其他仓库、命名约定或稀疏点时，需要先审阅新候选，脚本对无法充分核验的身份保留未知或报错。

|阶段|脚本及输出|
|---|---|
|历史总体|[census.py](population/census.py) → [归档响应](population/responses/http.json)、[唯一点](population/points.jsonl)、[来源](population/runs.jsonl)|
|GCS|[列举](backup/list_gcs.py) → [合并目录](backup/catalog.py) → [读取成员](backup/downloader.py) → [摘要](backup/summaries.jsonl.gz)|
|GitHub|[目录和下载](acquisition/github.py) + [差集](acquisition/plan_missing.py) → [摘要](acquisition/summaries.jsonl.gz)|
|身份匹配|[核对反例配套工件](matching/counterexamples.py) → [逐点匹配](matching/match.py) → [逐点清单](matching/points.csv)|
|发布与原因|[生产派发](audit/trace.py)、[历史源码](audit/code.py)、[覆盖率](audit/recompute.py)、[生产回执](publication/collect_cases.py)、[真实重试记录](publication/collect_retry.py)|
|可见性|[图表响应](visibility/capture.py)与[浏览器](visibility/browser.py)，具体命令见[图表复核](visibility.md)|

在线脚本 `acquire.sh` 聚焦总体重建及四类计数，回执、浏览器与代码复查按独立章节执行。七份反例的配套工件在本次均来自 GCS，配套核对脚本的联网下载按该来源实现。若新发现只有 GitHub 来源的反例，需额外获取配套 ZIP 并校验，不能仅靠同名工件归属。


---

## 历史 AgentX 测点与原始工件的匹配

2026-12-05，北京时间。统计单位为生产看板的唯一测点 ID。总体为 2026-07-29 至 2026-12-05 查得的 [6,448 个历史点](population/points.jsonl)。同一测量在不同曲线快照上重复出现时按 ID 只计一次。这里核查原始摘要中的字段及其点归属，生产回执与历史校验逻辑见[主报告](README.md)。

[打开本地交互清单](ledger.html)，可筛选全部状态，搜索运行、测点或工件 ID，并且展开 7 个反例的原始证据。

### 结论与分母

**【已证实事实】有 7 个生产看板历史点能唯一追溯到明确写有 `metadata.submission_valid=false` 的原始摘要。** 这些点来自 5 个源运行。6 个标记为测量阶段的时延信号覆盖不足，另 1 个标记为运行取消。7 个点均有原始摘要逐字节归档、同名后缀聚合 ZIP 和生产 API 行的三方比对，未给真实工件注入字段或修改取值。对照见[逐项校验记录](matching/siblings/manifest.json)。

| 原始摘要状态 | 看板点数 | 计数含义 |
|---|---:|---|
| true | 6,157 | 匹配到唯一摘要，字段为 JSON 布尔 true |
| false | 7 | 匹配到唯一摘要，字段为 JSON 布尔 false，且经同后缀聚合工件独立确认 |
| 字段缺失 | 0 | 已取得并唯一匹配摘要，但 metadata 无 submission_valid 键 |
| 工件不可得 | 284 | 在本次源目录和检索路径中，未取得能归属此点的摘要，因此无法判其布尔值 |
| 总计 | 6,448 | 已确认 6,164 个，占 95.60% |

在来源明确指向公开 SemiAnalysisAI/InferenceX 仓库的 6,177 个点中，确认 6,164 个，占 **99.79%**。其中 5,389 个优先使用 GCS 副本、775 个使用 GitHub。按整个可核查集合计算，false 占 7/6,164 = **0.114%**。这是这次可查集合的描述性比例，不能当作一切历史运行的故障概率。不可得项不参与这一分母。

### 七个反例的逐点归属

表中的 attempt 来自看板源运行链接，复用既有产物时生成工件的作业可以处在该运行较早的尝试。TTFT/ITL 列为原始摘要实际记录的末次信号覆盖率，判断时使用同时期的阈值。

| 看板 ID | 日期 | 模型 / GPU / 并发 | 源运行 / attempt | 原始摘要 | 聚合包 | 成功数 | 阈值 | TTFT / ITL 覆盖 |
|---|---|---|---|---|---|---:|---:|---:|
| 439242 | 2026-08-08 | glm5.2 / b200 / 16 | [31141585420 / 3](https://github.com/SemiAnalysisAI/InferenceX/actions/runs/31141585420/attempts/3) | [8983565236](matching/siblings/8983565236.profile_export_aiperf.json) | [8983562945](matching/siblings/8983562945.zip) | 456 | 98% | 73.77% / 74.13% |
| 439301 | 2026-08-08 | glm5.2 / mi325x / 2 | [31229823255 / 1](https://github.com/SemiAnalysisAI/InferenceX/actions/runs/31229823255/attempts/1) | [9014449911](matching/siblings/9014449911.profile_export_aiperf.json) | [9014448604](matching/siblings/9014448604.zip) | 130 | 98% | 93.03% / 100.00% |
| 439555 | 2026-08-12 | minimaxm3 / mi355x / 4 | [31558297538 / 1](https://github.com/SemiAnalysisAI/InferenceX/actions/runs/31558297538/attempts/1) | [9142069279](matching/siblings/9142069279.profile_export_aiperf.json) | [9142068017](matching/siblings/9142068017.zip) | 309 | 98% | 96.85% / 97.50% |
| 439560 | 2026-08-12 | minimaxm3 / mi355x / 1 | [31558297538 / 1](https://github.com/SemiAnalysisAI/InferenceX/actions/runs/31558297538/attempts/1) | [9139381918](matching/siblings/9139381918.profile_export_aiperf.json) | [9139381002](matching/siblings/9139381002.zip) | 167 | 98% | 97.42% / 97.47% |
| 439567 | 2026-08-12 | minimaxm3 / mi355x / 1 | [31558297538 / 1](https://github.com/SemiAnalysisAI/InferenceX/actions/runs/31558297538/attempts/1) | [9139393996](matching/siblings/9139393996.profile_export_aiperf.json) | [9139393084](matching/siblings/9139393084.zip) | 167 | 98% | 97.19% / 97.23% |
| 440062 | 2026-08-19 | glm5.2 / mi355x / 8 | [31765309673 / 2](https://github.com/SemiAnalysisAI/InferenceX/actions/runs/31765309673/attempts/2) | [9210205845](matching/siblings/9210205845.profile_export_aiperf.json) | [9210205002](matching/siblings/9210205002.zip) | 842 | 95% | 65.49% / 66.70% |
| 445010 | 2026-10-15 | kimik3 / mi355x / 24 | [38451594384 / 3](https://github.com/SemiAnalysisAI/InferenceX/actions/runs/38451594384/attempts/3) | [11868038479](matching/siblings/11868038479.profile_export_aiperf.json) | [11868197219](matching/siblings/11868197219.zip) | 1 | 无 | 无 |

前 6 行的原始原因都是 `insufficient_profile_metric_coverage`。#439301 的 ITL 比例达到 100%，TTFT 覆盖 93.03%，低于当时的 98%。#439555、#439560、#439567 的数据若使用 95% 阈值会通过此项，用历史 98% 则均未通过。#440062 的摘要已记录 95% 阈值。#445010 为 `run_cancelled`，没有给出覆盖率。本章不根据今天的阈值重写历史标记。

### 匹配方法

1. **锁定源运行。** 从 [点清单](population/points.jsonl)的 `run_url` 提取 GitHub 数字 ID 和尝试，缺少 URL 的点使用[运行映射](population/runs.jsonl)核查。内部 `workflow_run_id` 用于关联这张映射表。候选按源运行数字 ID 分组，避免将某个看板快照的曲线运行当成源运行。仅按运行、模型、硬件、框架、精度、是否分离和并发这样的组合，在最初快照中仍有大量同组候选，不能保证唯一归属。
2. **保留全部尝试的候选。** 对每个 `agentic_*` 包查找全路径中名为 `profile_export_aiperf.json` 的成员，多并发包内的 `conc_N/` 保留独立身份。不同下载位置中同 SHA-256 的摘要按同一份字节处理。作业复用、文件名截短和重跑可能造成相似名称。我们没有依据“时间最新”或“名称最相似”直接接纳一个点。[生产端命名](https://github.com/SemiAnalysisAI/InferenceX/blob/86b4838bee9107d22b839914aee3bf01a3b823d7/inferencex-e2e/infx/results/result_filename.py#L10-L30)和[多节点工件目录发现](https://github.com/SemiAnalysisAI/InferenceX-app/blob/3aa13aded9b8636c8c1ef3594f8a75303415ee7f/packages/db/src/etl/trace-artifact-discovery.ts#L55-L76)解释了为什么名称难以直接对应。
3. **比较 18 项请求统计。** 从摘要取 `time_to_first_token` 和 `request_latency` 各自 P50/P75/P90/P95，毫秒换秒，分别对应 API 的 ttft、e2el。另取 `input_sequence_length`、`output_sequence_length` 各自均值和上述 4 个分位数，对应 input_tokens、output_tokens_actual。history 查询[移除了若干时延均值](https://github.com/SemiAnalysisAI/InferenceX-app/blob/3aa13aded9b8636c8c1ef3594f8a75303415ee7f/packages/db/src/queries/benchmarks.ts#L340-L352)，本方案仅采用共有字段。匹配容差按各字段单位取 0.000005001，涵盖[五位小数舍入](https://github.com/SemiAnalysisAI/InferenceX/blob/86b4838bee9107d22b839914aee3bf01a3b823d7/inferencex-e2e/infx/results/agentic/common.py#L78-L93)的半步长和浮点计算余量。普通点要求唯一候选的 **18/18** 全部吻合，候选并列时不归属。决定归属所用的统计字段不包含待检验的布尔值。
4. **检查并发、计数和重复归属。** 6,163 个点达到 18/18，另 1 个有原始工件证实的稀疏统计。对所有 6,164 个点，原始请求数量均与 API 的完成数相等，包名或成员路径里的并发均与看板相等。没有计数冲突、并发冲突、摘要重复归属或最佳候选打平。有第二候选时，它们最多能匹配 7/18 项。每项来源、候选数、最佳和次佳字段吻合数、配置、尝试、摘要路径和 SHA-256 见[逐点 CSV](matching/points.csv)及[等价 JSONL](matching/points.jsonl.gz)。
5. **对 false 增加独立验证。** 七例均在同一源运行中取得与 `agentic_<suffix>` 对应的 `bmk_agentic_<suffix>`。核对原始摘要内容的 SHA-256、聚合 ZIP 的长度和 GCS 目录 MD5、包内 JSON 的 SHA-256，并检查配置、镜像、成功数、3 种吞吐、吞吐窗口与对应 API 行。所有存在的 18 项聚合统计和 API 逐项精确相等，原始摘要按上述舍入精度匹配。[实测字段明细](matching/siblings/manifest.json)保留逐项数值。七份聚合 JSON 均未保留摘要的 submission_valid 字段。
6. **稀疏点 #445010 的归属。** 原始摘要、同后缀聚合和看板均保留一个成功请求，均缺失 10 项输入输出 token 长度统计，8 项时延分位数全部对应同一次 866.842473 ms 观测。8 项统计不能作为 8 个独立样本。另核对同一镜像、同一 64 字符配方指纹、24 条通道、13.81349 秒窗口、输入/输出/总吞吐均为 0，才计入。相同运行的第二候选在 8 项中一项也未匹配。取消状态来自摘要内字段，无法凭一个 GitHub workflow 的状态替代。该点能被生产查询读到，是否进入特定图表还取决于横、纵坐标数据是否有效。

### 为什么原始 false 数不等于已发布 false 数

[原始成员统计](matching/inventory-counts.json)与[全部 false 成员处置清单](matching/false-artifacts.jsonl)可单独复查。两路下载合并、按工件 ID、成员路径与成员散列去重后，共读取 6,483 个有效 JSON 摘要，26 个标记 false。另有 707 个 ZIP 没有目标成员。缺少成员不会计为“字段缺失”。26 份 false 中 7 份归属历史点，15 份所在源运行有公开点但其统计与这些点不符，4 份的源运行在本次总体中没有点。后两组表明本次快照里未匹配，仅凭这些记录无法认定发布程序拦截了它们。例如工件 9001277215 有 `run_cancelled`，与其运行的实际公开点都不吻合。若仅凭同 run 和近似文件名，就会把未采用的尝试误判为反例。

**不可得项的边界。** 13 点来自[公开运行 32180077157](https://github.com/SemiAnalysisAI/InferenceX/actions/runs/32180077157)，[GitHub 工件清单](acquisition/runs/32180077157.json.gz)为空，本次 GCS 清单没有对应的原始包。另有 50 点明确来自其他仓库，221 点的源仓库 URL 缺失，其中 8 点未取得正的 GitHub 运行 ID。它们的看板可见性与源工件可得性需要分别记录。[不可得清单](matching/unavailable.jsonl.gz)给出逐点理由。不可得原始工件不代表机器没有完成测量，也不意味着字段缺失。版本回填、再次摄取或其他未来公开备份可能改变可查范围。

### 离线复查

在本案例根目录执行 `bash matching/verify.sh`。只需 Python 3.10+、bash、gzip 和 cmp，脚本不会访问网络。它先验证 7 个原始摘要和兄弟聚合，重建逐点清单、统计与排除表，然后和归档逐项比较，再运行 12 项边界测试。验证用的临时目录运行后清理。若要自行改匹配规则，在新目录执行 `python3 -B matching/match.py --out /path/to/output`。下载目录保留在 [GCS 清单](backup/artifacts.jsonl.gz)、[GCS 摘要投影](backup/summaries.jsonl.gz)和 [GitHub 摘要](acquisition/summaries.jsonl.gz)。七例原始摘要的完整字节单独保存在上表链接中。需要重新获取缺失的反例字节时，可执行 `python3 -B matching/counterexamples.py --download`，该网络步骤依赖 requests 与 GCS 工件仍可下载。

交互清单内嵌全部测点，直接在浏览器打开即可，无需搭建服务。默认只展示 false，按状态按钮切换，搜索词可组合。执行 `python3 -B matching/ledger.py` 可以重建页面，离线复查脚本也会核对页面内容。可选浏览器测试 `python3 -B matching/check_ledger.py` 需要额外安装 Playwright 及其 Chromium，本次在禁用网络的浏览器中通过了筛选、搜索、分页、证据展开及移动端宽度检查。


---

## 辅助服务日志能否补齐原始摘要

[返回总报告](README.md) · [补查统计和邻近运行逐点对照](supplemental/summary.json) · [GCS 辅助包目录](supplemental/gcs.jsonl.gz) · [逐日数量](supplemental/daily-counts.txt)

**【已证实事实】284 个未匹配点中，0 个能在已核查的同源运行找到可下载的 `multinode_server_logs_` 或 `server_logs_` 备份。** 因此没有可针对缺失点下载并展开的同运行 TAR。作为原始佐证的主摘要由独立匹配流程读取，此处只查辅助日志包目录与点身份。工件不可得不能计入“字段缺失”。

| 入口 | 检索范围 | 发现量 |
|---|---|---:|
| [公开 GCS 桶](https://storage.googleapis.com/storage/v1/b/inferencemax-gha-backup/o) | 2026-07-25 至 12-05 共 134 个日期前缀，按天分页枚举 `**/artifacts/{multinode_server_logs_,server_logs_}*.zip`。匹配到对象的日期范围为 07-26 至 11-11 | 8,383 个 ZIP，642 个运行 |
| [GitHub 公开仓](https://github.com/SemiAnalysisAI/InferenceX/actions) | 从 613 个来源运行的[存档清单](acquisition/runs/)中选取同前缀未过期项 | 6,682 个 ZIP |
| 两边合并 | 按 GitHub artifact ID 去重，再与[未匹配点](matching/unavailable.jsonl.gz)的来源运行 ID 对齐 | 9,775 个不同 ZIP，未匹配点无同运行候选 |

**最易误配的 13 个点。** [来源运行 32180077157](https://github.com/SemiAnalysisAI/InferenceX/actions/runs/32180077157) 的 GitHub 工件列表为空，GCS 主摘要与辅助日志目录没有同运行记录。这 13 个公开点的两个配方指纹前 16 位在主工件目录中也出现在 [运行 32424103771](https://github.com/SemiAnalysisAI/InferenceX/actions/runs/32424103771)。后者也有 13 个 Kimi K3 GB200 点，日期晚两天。8 对点的完整配方指纹与并发相同，但全部 8 对的 P90 TTFT 不同，另外 5 个点没有同指纹同并发的配对。例如 #440101 的 P90 TTFT 为 88.26077 s，另一运行的 #440180 为 94.54635 s。第二次运行的布尔值不能用于填补第一次运行。GitHub 运行结论也不能还原 `metadata.submission_valid`。

**边界。** 其余 271 点的来源仓缺失、为其他仓或属于负号快照，未能从上述两处公开目录追到同源工件。此结论仅说明查询时的公开可获取性。无法判断历史存在但已到期、未公开或从未上传的情况。若日后拿到补充归档，应先校验原运行、尝试及统计指纹，再读取原字段。

```bash
## 在案例目录重算，纯 Python 3.9+ 标准库
python3 supplemental/verify.py | diff -u supplemental/summary.json -

## 重新拉取 GCS 目录另存，需 requests
out=$(mktemp -d)
python3 supplemental/list_logs.py --start 2026-07-25 --end 2026-12-05 --out "$out/catalog" > "$out/daily-counts.txt"
python3 backup/catalog.py "$out/catalog" "$out/gcs.jsonl.gz"
```
