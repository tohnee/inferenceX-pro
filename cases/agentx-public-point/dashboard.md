# 公开看板如何把 #448824 画成一个点

[返回案例](README.md) · [逐请求与聚合复算](metrics.md) · [正式发布判定](publication.md) · [打开固定运行的中文主图](https://inferencex.semianalysis.com/zh/infx/inference/glm-5-3?i_gpus=b300_sglang&i_seq=agentic-traces&i_prec=fp4&i_metric=y_tpPerGpu&i_best=0&i_optimal=0&i_xmode=interactivity&g_runid=47192298516&g_rundate=2026-12-03) · [打开点详情](https://inferencex.semianalysis.com/zh/infx/inference/agentic/448824?g_model=GLM-5.3)

## 1. 核心结论

**【已证实事实】同一个点有两种“交互性”。** 推理主图的横坐标是 **1 / 已按秒舍入的完整响应 ITL 的 P90**。点详情的“交互性随时间变化”使用请求级 `tpotMs`，本批由**内容 ITL** 提供，再按阶段和时间窗求分位数。主点 #448824 在主图为 **319.488818 token/s/user**，详情页全部有效请求的累计值为 **319.111593 token/s/user**。只看整数 319 无法识别口径。用同次运行的 #448827 可排除内容 ITL 作为主图分母。

**【已证实事实】主点来自公开发布的数据集。** #448824 的模型为 `nvidia/GLM-5.3-NVFP4`，单节点 B300 × 8、SGLang、TP8、MTP、并发 1、offload 关闭。`best=false` 时该点出现在当前原始视图，开启默认的每 SKU 最佳系列筛选后隐藏。访问时未加 `unofficialrun`。发布、被前沿算法保留、默认显示是三个独立状态。该点没有在公开响应中暴露 `submission_valid`，字段缺席本身无法判断它是否参与上游发布，见[发布章节的代码与对照实验](publication.md)。

2026-12-05 上海时间采集。保存了 [HTTP 请求、时间、缓存头与 SHA-256](dashboard/api/http.json)、[未修改的原始行响应](dashboard/api/raw.json)、[视图读数](dashboard/api/selected.json)、[浏览器实际读数、选中链接与截图哈希](dashboard/browser/observations.json)。以下截图来自无登录 Chromium，使用公开页面原生选择器及悬浮/点击操作，无数字标注或重绘。

![主点在实际中文主图中的位置，右侧显示每芯片吞吐 2805.977 和 P90 交互性 319.489](dashboard/browser/chart-448824.png)

## 2. 从聚合 JSON 到主图

[固定运行的原始 API](https://inferencex.semianalysis.com/api/v1/benchmarks?model=GLM-5.3&runId=47192298516&exactRun=true) 与 [同运行的图表投影](https://inferencex.semianalysis.com/api/v1/views/inference?model=GLM-5.3&scenario=agentic-traces&metric=y_tpPerGpu&runId=47192298516&gpus=b300&best=false&optimal=false) 均返回对应点。视图请求未传 `percentile`，现网返回 `xAxis = {mode: interactivity, statistic: p90, field: p90_intvty}`。原始 `model=glm5.3` 被界面合并到 `GLM5.2/GLM5.3 744B` 展示组，视图枚举为 `GLM-5.2`。因此对齐使用点 ID、运行、配方指纹、芯片数量、部署和并发，保留实际 checkpoint 名。

| 量与单位 | #448824 主点，c=1、offload 关 | #448827 辅助点，c=25、offload 开 |
|---|---:|---:|
| 原始请求复算内容 ITL P90，ms/token | 3.133675615 | 11.394675036 |
| 原始请求复算完整响应 ITL P90，ms/token | 3.133819949 | 11.403605217 |
| 聚合内容 ITL P90，s/token | 0.00313 | 0.01139 |
| 聚合完整响应 ITL P90 → API `p90_itl`，s/token | 0.00313 | 0.01140 |
| API 保留的 `p90_full_response_intvty`，tok/s/user | 319.09938 | 87.69157 |
| **主图 x，`p90_intvty`**，tok/s/user | **319.4888178913738** | **87.71929824561403** |
| 主图改为 TTFT 横轴，`p90_ttft`，s | 0.76524 | 1.28836 |
| **主图 y，每卡总吞吐**，tok/s/chip | **2805.97654** | **19576.45853** |
| 每卡输入吞吐，tok/s/chip | 2786.73673 | 19451.06961 |
| 改为每卡输出吞吐，tok/s/chip | 19.23981 | 125.38892 |
| 点击面板精确文本，x / y | 319.489 / 2805.977 | 87.719 / 19,576.459 |
| 点击面板 P90 TTFT，s | 0.77 | 1.29 |

**决定性的对照。** 先按完整响应的 11.403605217 ms 取倒数，再保留五位小数，得到上游速度 87.69157。先将其换算为秒并保留五位小数，再取倒数，得到 `1 / 0.01140 = 87.719298…`。若改用同精度内容 ITL，得到 `1 / 0.01139 = 87.796313…`。**图表 API 的双精度数与浏览器的 87.719 同时支持第二种运算顺序。** 两个点的配置有差异，此处只用 #448827 的同一行区分两个候选公式，未把点间性能差归因于并发。

![同次运行的辅助点 #448827，右侧显示 87.719，区分内容 ITL 与完整响应 ITL](dashboard/browser/chart-448827.png)

### 代码中的五个转换位置

1. `flattenAgenticAggRow` 将 `request_metrics.latency` 的统计字段展开成 `p90_itl`、`p90_full_response_itl` 等键，将 `throughput.per_gpu` 的输入/输出/总吞吐展开。见 [agentic-v3-flatten.ts L15-44](https://github.com/SemiAnalysisAI/InferenceX-app/blob/6537736218358ea9a08d83cf951d5e4d5896fbf2/packages/db/src/etl/agentic-v3-flatten.ts#L15-L44)、[agentic-v3-flatten.ts L67-85](https://github.com/SemiAnalysisAI/InferenceX-app/blob/6537736218358ea9a08d83cf951d5e4d5896fbf2/packages/db/src/etl/agentic-v3-flatten.ts#L67-L85)。
2. `mapBenchmarkRow` 识别 AgentX 并调用 `preferFullResponseMetrics`。一旦有任意整段 ITL 统计字段，按分位数删除普通别名，只为有效的整段延迟重建 ITL 与速度。所有整段字段缺席时，旧数据继续使用普通 ITL。随后再次确保正 ITL 的 `intvty=1/itl`。见 [benchmark-mapper.ts L152-163](https://github.com/SemiAnalysisAI/InferenceX-app/blob/6537736218358ea9a08d83cf951d5e4d5896fbf2/packages/db/src/etl/benchmark-mapper.ts#L152-L163)、[benchmark-mapper.ts L218-225](https://github.com/SemiAnalysisAI/InferenceX-app/blob/6537736218358ea9a08d83cf951d5e4d5896fbf2/packages/db/src/etl/benchmark-mapper.ts#L218-L225)、[full-response-interactivity.ts L154-170](https://github.com/SemiAnalysisAI/InferenceX-app/blob/6537736218358ea9a08d83cf951d5e4d5896fbf2/packages/db/src/etl/full-response-interactivity.ts#L154-L170)、[benchmark-mapper.ts L246-254](https://github.com/SemiAnalysisAI/InferenceX-app/blob/6537736218358ea9a08d83cf951d5e4d5896fbf2/packages/db/src/etl/benchmark-mapper.ts#L246-L254)。
3. 客户端的 `rowToAggDataEntry` 再应用同一别名规则，直接传递每卡吞吐与 TTFT。该步骤避免旧数据或其他来源的百分位速率定义漂移。`1/P90(ITL)` 描述较慢一侧请求，和 `P90(1/ITL)` 含义不同。见 [benchmark-transform.ts L83-134](https://github.com/SemiAnalysisAI/InferenceX-app/blob/3aa13aded9b8636c8c1ef3594f8a75303415ee7f/packages/app/src/lib/benchmarks/benchmark-transform.ts#L83-L134)、[benchmark-transform.ts L204-211](https://github.com/SemiAnalysisAI/InferenceX-app/blob/3aa13aded9b8636c8c1ef3594f8a75303415ee7f/packages/app/src/lib/benchmarks/benchmark-transform.ts#L204-L211)、[benchmark-transform.ts L282-292](https://github.com/SemiAnalysisAI/InferenceX-app/blob/3aa13aded9b8636c8c1ef3594f8a75303415ee7f/packages/app/src/lib/benchmarks/benchmark-transform.ts#L282-L292)。
4. 视图端点默认选 P90，返回横轴统计、字段和显示标签。`xmode=ttft` 时选择 `p90_ttft`，`metric=y_outputTputPerGpu` 时切换到每卡输出吞吐。两者均用公开端点实查，见 [TTFT 投影](dashboard/api/view-ttft.json) 和 [输出吞吐投影](dashboard/api/view-output.json)。参见 [route.ts L375-382](https://github.com/SemiAnalysisAI/InferenceX-app/blob/3aa13aded9b8636c8c1ef3594f8a75303415ee7f/packages/app/src/app/api/v1/views/inference/route.ts#L375-L382)、[series.ts L575-589](https://github.com/SemiAnalysisAI/InferenceX-app/blob/3aa13aded9b8636c8c1ef3594f8a75303415ee7f/packages/app/src/lib/views-api/series.ts#L575-L589)。
5. 浏览器从实际渲染的 SVG 刻度推算目标像素，在画布上悬浮后点击。脚本检查详情链接含 `/agentic/448824` 或 `/agentic/448827`，GitHub 链接含 `47192298516`，并核对面板的 x/y 三位小数。这样可以排除点选到邻近配置的情况。主点的悬浮文本只显示 2806 和 319，面板另有 2805.977 和 319.489。按 y 的总 token 计费或归因前，注意 2805.97654 中绝大部分是输入，输出只有 19.23981。该点的原始缓存命中率约 98.15%，逻辑输入 token 的处理速率不代表全部输入都重新执行了模型计算。

## 3. 详情时序使用另一种逐请求指标

![主点详情页，选中 TP8、并发 1、profiling 阶段](dashboard/browser/detail-448824.png)

【已证实事实】数据库构建时间线时依次读取 `time_per_output_token`、`inter_token_latency`，保存为 `tpotMs`。请求图 API 将其与 TTFT 舍入至 **0.001 毫秒**，放在 tuple 第 5、4 号下标。浏览器按阶段切片，默认 profiling，去掉取消与非正/缺失延迟，再按请求结束时间计算逐请求值、50 请求滚动分位数和累计分位数。与主图的 **0.00001 秒** 相比，详情传输的时间量化步长小 10 倍。见 [compute-request-timeline.ts L309-322](https://github.com/SemiAnalysisAI/InferenceX-app/blob/6537736218358ea9a08d83cf951d5e4d5896fbf2/packages/db/src/etl/compute-request-timeline.ts#L309-L322)、[request-chart-data.ts L142-169](https://github.com/SemiAnalysisAI/InferenceX-app/blob/6537736218358ea9a08d83cf951d5e4d5896fbf2/packages/db/src/queries/request-chart-data.ts#L142-L169)、[use-request-chart-data.ts L47-65](https://github.com/SemiAnalysisAI/InferenceX-app/blob/3aa13aded9b8636c8c1ef3594f8a75303415ee7f/packages/app/src/hooks/api/use-request-chart-data.ts#L47-L65)、[phase-slice.ts L129-143](https://github.com/SemiAnalysisAI/InferenceX-app/blob/3aa13aded9b8636c8c1ef3594f8a75303415ee7f/packages/app/src/components/inference/agentic-point/phase-slice.ts#L129-L143)、[time-series-math.ts L88-112](https://github.com/SemiAnalysisAI/InferenceX-app/blob/3aa13aded9b8636c8c1ef3594f8a75303415ee7f/packages/app/src/components/inference/agentic-point/time-series-math.ts#L88-L112)、[time-series-math.ts L175-189](https://github.com/SemiAnalysisAI/InferenceX-app/blob/3aa13aded9b8636c8c1ef3594f8a75303415ee7f/packages/app/src/components/inference/agentic-point/time-series-math.ts#L175-L189)。

比较 [公开请求图数据](https://inferencex.semianalysis.com/api/v1/request-chart-data?id=448824) 与两个 ZIP 的 `profile_export.jsonl`。在未取消 profiling 请求中，以 `(conversation_id, ISL, OSL, TTFT 毫秒保留三位)` 对齐，两批键均唯一，逐条比较 `tpotMs` 与两个候选字段。两批均未出现显式 `time_per_output_token`。对齐计数包含空值相等的记录，速度分位数只用正值。见 [对齐结果及工件哈希](dashboard/detail/selected.json)。

| 详情时序 | #448824 | #448827 |
|---|---:|---:|
| 未取消 profiling 记录 / 与内容 ITL 逐条一致 | 283 / 283 | 3,681 / 3,681 |
| 同时与整段 ITL 舍入值一致 | 177 | 2,073 |
| 进入时序的正 ITL 样本 | 282 | 3,678 |
| 全时段累计 P90 TPOT，ms | 3.1337 | 11.3943 |
| 全时段累计速度，tok/s/user | 319.111593 | 87.763180 |
| 浏览器近末端悬浮时间 / 累计速度 | 59m 52s / 319.1 | 60m 8s / 87.8 |
| 同位置 50 个请求滚动速度 | 347 | 119.6 |

浏览器捕获的最右悬浮像素比轴终点约早 6 秒，表中全时段数来自独立复算，悬浮数是页面现场显示，二者的截止时间与精度不同。两张时序图显示相应的窗口、样本数与百分位标签。

![主点时序近末端，累计 319.1，50 请求滚动 347](dashboard/browser/series-448824.png)

![辅助点时序近末端，累计 87.8，50 请求滚动 119.6](dashboard/browser/series-448827.png)

## 4. 时间与代码版本能追到哪里

| GitHub 运行 | 开始时间 UTC | 意义 |
|---|---|---|
| [Run Sweep 47192298516](https://github.com/SemiAnalysisAI/InferenceX/actions/runs/47192298516/attempts/1) | 2026-12-03 20:06:17 | 测量来源，API 的 `run_url` 指向此运行 |
| [Merge Ingest 47223955139](https://github.com/SemiAnalysisAI/InferenceX/actions/runs/47223955139) | 同日 23:05:02 | 复用上面的工件，触发正式摄取。API 的 `run_started_at` 为此时间 |
| [App Ingest 47224036656](https://github.com/SemiAnalysisAI/InferenceX-app/actions/runs/47224036656) | 同日 23:05:31 | 摄取代码 SHA `6537736218358ea9a08d83cf951d5e4d5896fbf2` |

[正式摄取日志节选](dashboard/provenance/ingest-excerpts.txt) 同时列出来源、复用元数据和触发运行。复用模式下，`workflowGhInfo` 保留来源运行信息，但以触发运行的 `createdAt` 和 `runStartedAt` 覆盖时间，随后 upsert `workflow_runs`。所以 **`run_url` 和 `run_started_at` 分别指向测量与合并触发事件**，不能把时间差算入压测分母。见 [ingest-ci-run.ts L305-317](https://github.com/SemiAnalysisAI/InferenceX-app/blob/6537736218358ea9a08d83cf951d5e4d5896fbf2/packages/db/src/ingest-ci-run.ts#L305-L317)、[workflow-run.ts L121-154](https://github.com/SemiAnalysisAI/InferenceX-app/blob/6537736218358ea9a08d83cf951d5e4d5896fbf2/packages/db/src/etl/workflow-run.ts#L121-L154)。

**【已证实事实】** 采集时 GitHub 最新的 [Production 部署 8302988420](https://api.github.com/repos/SemiAnalysisAI/InferenceX-app/deployments/8302988420) 为 `3aa13aded9b8636c8c1ef3594f8a75303415ee7f`，[部署状态](https://api.github.com/repos/SemiAnalysisAI/InferenceX-app/deployments/8302988420/statuses)在 2026-12-05 03:07:30 UTC 为成功。其与摄取版本之间，本章核对的 12 个关键源文件 Git blob 全部相同，见 [版本与文件哈希](dashboard/provenance/versions.json)。**【推测性观点】** 该部署是自定义域名当时的合理候选。公开响应没有提供绑定此次请求的 Git SHA，无法独立排除别名切换或缓存仍含旧内容。这里的线上数值结论依赖实际 HTTP 响应和浏览器，而代码引用区分已知摄取版本与候选展示版本。

## 5. 复查步骤

在案例目录执行两条离线校验，第一条校验保存的 HTTP 响应哈希、主点/辅助点身份及坐标，第二条逐条核对原始请求与详情 API。原始归档位置为 `evidence/archives`。

```bash
python3 dashboard/capture_api.py dashboard/api --offline
python3 dashboard/detail_series.py dashboard/detail --offline
```

重新取证时使用新目录保留本次证据。API 脚本依赖 Python 3 与 curl。浏览器脚本使用 Playwright 1.60.0 和对应 Chromium。GitHub 元数据脚本使用 gh 和含两个提交的本地 App 克隆。

```bash
out=$(mktemp -d)
python3 dashboard/capture_api.py "$out/api"
python3 dashboard/detail_series.py "$out/detail"
python3 dashboard/capture_browser.py "$out/browser" --api-dir "$out/api"
python3 dashboard/capture_provenance.py "$out/provenance"
```

页面变动可能使定位器失效。新旧数据不一致时先查看响应日期、点 ID、配方指纹、运行 ID 和默认筛选，再比较公式。建议引用指标时同时给出页面、阶段、窗口、分位数、单位与舍入顺序。只有“AgentX P90 交互性”这一标签无法充分说明所用数据。
