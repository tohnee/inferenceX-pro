# 公开 AgentX 测点 #448824 的三仓复核

2026 年 12 月 5 日采证 · GLM‑5.3 NVFP4 · 8 × NVIDIA B300 · SGLang 0.5.22 · TP8 · 并发 1

[公开测点](https://inferencex.semianalysis.com/zh/infx/inference/agentic/448824) · [采集作业](https://github.com/SemiAnalysisAI/InferenceX/actions/runs/47192298516/job/144562129702) · [正式入库](https://github.com/SemiAnalysisAI/InferenceX-app/actions/runs/47224036656)

## 两个问题的答案

**【已证实事实】推理主图采用完整响应 ITL。** 本点从 282 条有效请求复算出 P90 为 **3.133819949 ms/token**。生产聚合把秒数保留五位小数，得到 **0.00313 s/token**，入库时重新取倒数，公开视图的横坐标为 **319.488817891 token/s/user**。同批 #448827 的两种 P90 舍入后仍有差别，图表精确匹配完整响应口径。**详情页的交互性时序图在这两个点上使用内容 ITL 作为逐请求 TPOT**，累计至最后一条时主点为 **319.111593 token/s/user**。详情 API 的 283 条记录按唯一键与日志逐条对齐，其中 282 条时延为正，两页也采用不同的舍入精度。不能直接把它的末点当成主图横坐标。详见 [独立复算](metrics.md) 和 [API 与浏览器实证](dashboard.md)。

**【已证实事实】本次正式发布路径没有把 `metadata.submission_valid` 这个布尔字段作为独立条件。** 原始 harness 汇总为 true，单点聚合和公开 API 均无此字段。只改成 false 或删去字段，历史版本的计分、映射与本地数据库查询结果保持一致。**产生无效判定的原因可能通过其他条件拦截运行**，例如指标时间覆盖不足会引起 harness 非零退出。调度与入库还存在错误率、作业状态、人工选择源运行等约束。本批 10 个已发布点的原始判定全部为 true，未观察到 false 在线上被发布。详见 [正式发布与反事实对照](publication.md)。

|主点指标|从有效请求复算|公开 API 或主图|
|---|---:|---:|
|TTFT 中位数 / P90|291.144422 / 765.237035 ms|API 0.29114 / 0.76524 s，图上 0.29 / 0.77 s|
|P90 内容 ITL / 完整响应 ITL|3.133675615 / 3.133819949 ms/token|两者均舍入至 0.00313 s/token，需借助对照点区分|
|P90 交互速度|未舍入完整 ITL 的倒数 319.099379|主图 319.489 token/s/user，差异来自取倒数的顺序|
|每 GPU 输入 / 输出吞吐|2,786.73673 / 19.23981 token/s/GPU|与 API 一致|
|每 GPU 总吞吐|2,805.97654 token/s/GPU|主图 2,805.977，来自输入和输出之和|

纵轴中约 **99.31%** 是输入 token，服务端报告 GPU 前缀缓存命中率约 **98.15%**。总吞吐统计逻辑输入，包含可能复用缓存的前缀。若评估生成能力，应单列每卡输出 **19.23981 token/s**。横轴描述单用户逐 token 时延的倒数，纵轴描述整段观测窗里的每卡工作量，两者分母不同。[API 原行](evidence/point.json) · [未舍入结果](metrics/results.json)

![公开主图选中测点 448824，右侧显示总吞吐 2805.977 和 P90 交互速度 319.489](dashboard/browser/chart-448824.png)

## 证据如何指向同一个点

选点标准是公开图表能显示、原始逐请求工件仍可取、作业能追溯到固定配方、入库回执能落到明确的数据库点 ID。选择 #448824 便于审计单一 GPU 池。默认“每个 SKU 最佳”筛选会隐藏它，可打开 [固定日期、运行和筛选的主图](https://inferencex.semianalysis.com/zh/infx/inference/glm-5-3?i_gpus=b300_sglang&i_seq=agentic-traces&i_prec=fp4&i_metric=y_tpPerGpu&i_best=0&i_optimal=0&i_xmode=interactivity&g_runid=47192298516&g_rundate=2026-12-03)。辅助点 #448827 只用于在同一点内部比较两种 ITL，它的并发和卸载配置与主点不同，不用于估计改变并发的效果。

|环节|具体身份与交叉核对|本地证据|
|---|---|---|
|版本|[PR #5375](https://github.com/SemiAnalysisAI/InferenceX/pull/5375) 的分支头为 `c652792a`。作业实际检出 [测试合并提交 1ab14727](https://github.com/SemiAnalysisAI/InferenceX/commit/1ab14727142865d5b1315fc278fdbed1f7d5dae6)，其第二父提交等于分支头。合入主分支的提交另为 `ebf5ad13`|[GitHub 元数据](evidence/github-commit.json) · [实际 checkout 与安装日志](evidence/job-excerpts.txt)|
|计划|[主配置](https://github.com/SemiAnalysisAI/InferenceX/blob/1ab14727142865d5b1315fc278fdbed1f7d5dae6/inferencex-e2e/configs/nvidia-master.yaml#L7696-L7710) → [基础配方和 override_c1](https://github.com/SemiAnalysisAI/InferenceX/blob/1ab14727142865d5b1315fc278fdbed1f7d5dae6/inferencex-e2e/benchmarks/single_node/srt-slurm-recipes/glm5.3/sglang/b300-fp4-mtp/agentic.yaml#L1-L71) → [矩阵生成器](https://github.com/SemiAnalysisAI/InferenceX/blob/1ab14727142865d5b1315fc278fdbed1f7d5dae6/inferencex-e2e/infx/matrix/generate.py#L1536-L1549)。按历史提交重新展开后，指纹匹配唯一一行|[矩阵行](evidence/matrix-row.json) · [原始配方](evidence/deployment/source-recipe.yaml)|
|部署|GitHub run `47192298516`，attempt 1，job `144562129702`，Slurm `16763`，srt-slurm `26d75be9`。指纹 `d3b9d9d2f3df536745229d016d0d9c400b4858be62490fe92d3b09c77ada3070` 在计划、事件、聚合、回执与 API 一致|[作业事件](evidence/deployment/job-event.json) · [渲染配置](evidence/deployment/resolved-config.yaml) · [服务器命令](evidence/deployment/server-launch.txt)|
|请求|安装日志、作业事件和输出版本均为 `agentx-harness 1.0.14`，对应 [源码标签](https://github.com/SemiAnalysisAI/agentx-harness/tree/agentx-v1.0.14)。独立 raw ZIP 与服务器 TAR 内的请求 JSONL、harness 汇总和命令逐字节相同|[原始 ZIP](evidence/archives/15774731626.zip) · [harness 汇总](evidence/deployment/harness-summary.json) · [命令](evidence/deployment/benchmark-command.txt)|
|聚合|294 行包含 11 条预热和 2 条错误，交集 1 条。282 条有效请求进入聚合。单点 JSON、服务器包内 JSON、功耗审计包内 JSON 和批量 `agg_bmk.json` 中该行，解析后完全相等|[单点 JSON](evidence/deployment/aggregate.json) · [合并工件](evidence/archives/15783052658.zip) · [逐项核验](evidence/chain.json)|
|发布|[合并后选用源运行](https://github.com/SemiAnalysisAI/InferenceX/actions/runs/47223955139) → [App 入库 47224036656](https://github.com/SemiAnalysisAI/InferenceX-app/actions/runs/47224036656)，版本 `65377362` → 正式回执点 `448824`，关联 GPU 遥测序列 `7236`。App 内部 workflow_run_id 为 `3063`，与 GitHub run ID 属不同编号|[机读回执](publication/receipt.json) · [PR 发布回调](https://github.com/SemiAnalysisAI/InferenceX/pull/5375#issuecomment-7395155899)|
|展示|固定运行的原始 API、图表视图 API 和浏览器选中点对齐。图上日期为 2026-12-03（UTC），测量发生在上海时间 12 月 4 日凌晨。API 的 run_started_at 指向复用触发运行时间|[HTTP 记录](dashboard/api/http.json) · [浏览器观测](dashboard/browser/observations.json) · [主图截图](dashboard/browser/chart-448824.png)|

## 部署条件与外推边界

1. **硬件和软件。** 运行时[硬件指纹](evidence/deployment/hardware.json)枚举了 8 张 NVIDIA B300 SXM6 AC，每卡报告 275,040 MiB，驱动 580.159.03，CUDA 工具链 13.0.88，SGLang 0.5.22。功耗审计独立记录 8 个设备 ID。实际为一个聚合 worker，TP8、EP1、PP1，未分离预填充与解码。API 的 num_prefill_gpu 和 num_decode_gpu 都是 8，指向同一资源池，相加会重复计数。模型 `nvidia/GLM-5.3-NVFP4`，运行指纹 revision `e3b8f9f2fad29727dfa95e766c5cac18ea1414bf` 与配方一致，镜像标识及 digest 见[锁定配置](evidence/deployment/resolved-config.yaml)。
2. **服务参数。** 上下文上限 1,048,576，分块预填充与最大预填充 token 数均为 8,192，静态显存比例 0.86。并发 1 对应一条根轨迹通道，主点包含 43 条子代理请求。override_c1 让服务端 max-running-requests 与 decode CUDA graph 最大批量都为 2。客户端使用公共轨迹 `semianalysisai/cc-traces-weka-062126` 的 train 分片，配置 393 个条目、seed 42、时长 3,600 s，测量样本只涉及 4 个不同源轨迹 ID。没有证据将这次取样推广至完整语料或生产流量。
3. **MTP 的接受长度受控。** 实际配置为 NEXTN，3 步、top-k 1、4 个草稿 token。作业设置 `SGLANG_SIMULATE_ACC_LEN=2.94`、`match-expected`、`real-draft-token`，见[实际启动环境](evidence/deployment/server-launch.txt)与[参数生成代码](https://github.com/SemiAnalysisAI/InferenceX/blob/1ab14727142865d5b1315fc278fdbed1f7d5dae6/inferencex-e2e/infx/srt_slurm/synthetic_acceptance.py#L365-L385)。[校准作业](https://github.com/SemiAnalysisAI/InferenceX/actions/runs/41127067850)的[原始参考表](evidence/deployment/golden-al.yaml)在第 3 档给出 2.94，与历史提交表去掉来源行后相同。**这是真实 B300 上对轨迹回放的计时，接受长度按参考值设定。** 本次作业未开启质量评测，无法从它推断真实语义输入上的自然接受率或回答质量。
4. **证据能到哪一步。** 已取得逐请求指标、逐块间隔、服务器和作业记录，未取得逐个 SSE 数据包、原始回答或完整输入。[上传规则](https://github.com/SemiAnalysisAI/InferenceX/blob/1ab14727142865d5b1315fc278fdbed1f7d5dae6/.github/workflows/benchmark-tmpl.yml#L414-L432)排除 `inputs.json` 与 `profile_export_raw.jsonl`。复算能验证导出指标的代数一致性，不能独立校准客户端时钟。未亲自重跑 GPU、读取生产 SQL 或证明浏览器每次响应的部署 SHA。对 wheel 字节、客户端 tokenizer 和轨迹下载的精确 revision 也未独立验明。从一个点无法估计跨运行波动。

## 复现顺序

在本案例目录执行 `bash verify.sh`，使用 Python 3.11+ 标准库和 Git 校验归档、部署身份、两点的逐请求复算与正式回执。运行 `bash verify.sh --full` 还会重新展开历史矩阵并执行发布对照，需 Python 3.12、uv、Bun 及相应依赖，首次安装可能需要联网。依赖已缓存时可用 `OFFLINE=1 UV_OFFLINE=1 bash verify.sh --full`，此次在离线模式完整复跑通过。浏览器操作与现网重新采集见 [看板章节](dashboard.md)。主仓工作树未修改，在 InferenceX 本地增加了 `refs/cases/agentx-448824` 指向实际测试的临时合并提交，防止其在清理不可达对象时丢失。

[归档清单](evidence/chain.json)列出下载的 11 份测量、对照及校准工件的 GitHub SHA-256、大小和到期时间，另有一份 App 发布工件在 [publication](publication/artifact.json)。主作业工件标示 2027-03-03 到期，校准工件更早，保留本地压缩包可在到期后重算。初次采集与复核使用正常的 GitHub Actions 读取权限。重新采集请运行 `python3 acquisition/collect.py /path/to/new-directory`，要求已登录的 gh，不会覆盖既有证据。当前曲线可能改变，历史运行可用 [精确运行 API](https://inferencex.semianalysis.com/api/v1/benchmarks?model=GLM-5.3&runId=47192298516&exactRun=true) 查询。[同批 10 份汇总](evidence/peer-summaries.json)通过 ZIP 范围读取，只保存其元数据和成员摘要，主点和辅助点保留完整 ZIP。

**务实建议。** 对外报告带上点 ID、源运行、尝试、配方指纹、页面和分位数。比较图表时保留完整响应与内容两套字段和精度，分别展示输入与输出吞吐。若希望 submission_valid 承担正式准入职责，应在工件、入库校验和回执显式保留判定与理由，并明确定义历史缺失值的处理。以上建议基于本次可见发布路径，不代表平台已采用。


---

## 从 294 条请求复算公开测点 #448824

2026-12-05，北京时间。主点为 GLM-5.3、SGLang、8 张 B300、FP4、TP8、MTP、非分离部署、会话树并发 1。辅助点 #448827 使用同批并发 25，专用于辨别两种 ITL。数据来自 [运行 47192298516](https://github.com/SemiAnalysisAI/InferenceX/actions/runs/47192298516) 的[逐请求工件](evidence/archives/15774731626.zip)、[聚合工件](evidence/archives/15776675691.zip)和[公开 API 行](evidence/point.json)。本章数字由[独立脚本](metrics/recompute.py)直接从工件重算，只使用 Python 标准库，未调用三个仓库的统计函数。永久源码链接按实际使用的版本固定。

### 核心结论

**【已证实事实】AgentX 的交互速度轴采用完整响应 ITL，取其 P90 的倒数。** 本点 P90 TTFT 为 **765.2370346 ms**，内容 ITL 的 P90 为 **3.133675615 ms/token**，完整响应 ITL 的 P90 为 **3.133819949 ms/token**。两者换成秒、保留五位小数均为 0.00313，单看图上横坐标无法区分。借助主点交互速度标准差、同批辅助点的 P90 和实际入库代码，可以确定字段来源。分母为 8 张卡，每 GPU 总吞吐 **2,805.97654 token/s**，其中输入 **2,786.73673**，输出 **19.23981**。

**【已证实事实】生产聚合与 API 对本点的数值变换可完整复算。** 55 个聚合字段和 61 个 API 数值字段逐个精确相等，辅助点也各有 55 和 61 个精确匹配。范围是 TTFT、E2EL、两种 ITL、交互速度、输入输出长度和客户端吞吐相关字段，API 另包含 6 个 TPOT 统计值。该对照只涵盖脚本列明的值。计数、身份、逐请求公式、harness 汇总与服务端计数有各自断言。两点的 `metadata.submission_valid` 均为 true。它是否被发布流程读取，应沿发布代码单独判断，不能从这两个正例推出。

### 1. 先确定哪些请求进入分母

| 本点阶段 | 无错误 | 有错误 | 纳入生产时延与吞吐 |
|---|---:|---:|---:|
| warmup | 10 | 1 | 0 |
| profiling | 282 | 1 | 282 |
| 合计 | 292 | 2 | 282 |

[生产过滤规则](https://github.com/SemiAnalysisAI/InferenceX/blob/1ab14727142865d5b1315fc278fdbed1f7d5dae6/inferencex-e2e/infx/results/agentic/artifacts.py#L38-L78)按集合排除非 profiling 与存在错误的记录，历史缺失 phase 的行可以纳入。本点剔除 11 + 2 − 1 = 12 行。分母中有 43 条子代理请求、4 个不同 source trace ID，没有缺失阶段、缺失 ISL/OSL、时间倒置、重复请求 ID 或取消标记。282 条均有正 TTFT、内容 ITL 和完整响应 ITL。配置的 393 个条目是可取用的语料上限，实际测量只触及其中的子集。错误率若用于描述测量阶段，应写 1/283，不能把 2/294 当作 profiling 错误率。

### 2. 三个不同的结束时刻

设 S 为请求开始，F 为首个内容块，C 为最后内容块，R 为最后原始响应块，H 为显式 HTTP 请求结束，O 为输出 token 数，b 为首内容块 token 数。回放日志提供的是请求级指标及部分时间戳。ACK 可能早于 F。

| 指标 | 源码计算 | 从公开 JSONL 怎样交叉核对 |
|---|---|---|
| TTFT | F−S。[harness 实现](https://github.com/SemiAnalysisAI/agentx-harness/blob/18015a2d77a6077bee9750c6929a889d52c7df54/src/aiperf/metrics/types/ttft_metric.py#L41-L56) | 取 `request_latency − Σ inter_chunk_latency`。逐块间隔从 F 到 C 累加，可消去 C。对 282 条逐一核对，最大绝对差 4.50×10⁻¹⁵ s。也可取 `request_latency − decode_duration`。[逐块间隔](https://github.com/SemiAnalysisAI/agentx-harness/blob/18015a2d77a6077bee9750c6929a889d52c7df54/src/aiperf/metrics/types/inter_chunk_latency_metric.py#L56-L74) |
| 内容 ITL | (C−F)/(O−b)。首块数缺失或不一致时用 b=1，O<2 无值。[harness 实现](https://github.com/SemiAnalysisAI/agentx-harness/blob/18015a2d77a6077bee9750c6929a889d52c7df54/src/aiperf/metrics/types/inter_token_latency_metric.py#L21-L104) | 本点全部满足 `(request_latency−TTFT)/(OSL−1)`，最大差 3.47×10⁻¹⁸ s。只能确认此处数值等价，无法从 JSONL 分辨首块真实有 1 个 token 与计数回退。 |
| 完整响应 ITL | (H−F)/(O−1)，H 取 `record.request.end_perf_ns`。[时长](https://github.com/SemiAnalysisAI/agentx-harness/blob/18015a2d77a6077bee9750c6929a889d52c7df54/src/aiperf/metrics/types/decode_duration_metric.py#L44-L77)、[分母](https://github.com/SemiAnalysisAI/agentx-harness/blob/18015a2d77a6077bee9750c6929a889d52c7df54/src/aiperf/metrics/types/inter_token_latency_metric.py#L105-L134) | `full_decode_duration/(OSL−1)` 精确重建到浮点误差，282 条最大差 8.68×10⁻¹⁹ s。完整 ITL 比内容 ITL 平均长 1.1713 µs/token。 |
| metadata 近似 ITL | (R−S−TTFT)/(O−1)。[原始末块时间](https://github.com/SemiAnalysisAI/agentx-harness/blob/18015a2d77a6077bee9750c6929a889d52c7df54/src/aiperf/records/record_processor_service.py#L303-L308)传给[元数据构造](https://github.com/SemiAnalysisAI/agentx-harness/blob/18015a2d77a6077bee9750c6929a889d52c7df54/src/aiperf/records/record_processor_service.py#L234-L258)，优先于显式请求结束。 | 逐条与完整 ITL 比较，282/282 差异均超过 1 ns/token，最大 43.58 µs/token。App 的[历史回填](https://github.com/SemiAnalysisAI/InferenceX-app/blob/6537736218358ea9a08d83cf951d5e4d5896fbf2/packages/db/src/etl/full-response-interactivity.ts#L61-L103)依次尝试显式 full ITL、full decode、metadata 时间差和 HTTP 时长。主点 282 条都有显式 full ITL，不需要回填。 |

**手算一条。** `profile_export.jsonl` 第 12 行，ID `0aa9df5f-9128-493f-b3f5-f403bfd50b50`，OSL 1,366。TTFT 11.746432315 s，最后内容到达用时 15.702108040 s，完整解码用时 3.956103645 s。内容 ITL 为 (15.702108040−11.746432315)/1,365 = **2.897930934 ms**，完整 ITL 为 3.956103645/1,365 = **2.898244429 ms**。用 metadata 时间戳重建得到 **2.897970754 ms**。三者数值各异。这是同源遥测字段间的代数复核，工件不含可重新解析的网络抓包或完整原始 SSE 事件，无法独立验证时钟采集本身。

### 3. 逐请求分布如何变成图上横坐标

[生产端](https://github.com/SemiAnalysisAI/InferenceX/blob/1ab14727142865d5b1315fc278fdbed1f7d5dae6/inferencex-e2e/infx/results/agentic/request_metrics.py#L117-L161)从每个成功请求读取时延，毫秒转秒，按指标分别保留有限正值。每个请求权重相等。分位数按[线性插值](https://github.com/SemiAnalysisAI/InferenceX/blob/1ab14727142865d5b1315fc278fdbed1f7d5dae6/inferencex-e2e/infx/results/agentic/common.py#L12-L37)，排序后位置 q·(n−1)，P90 在主点为 252.9（从零起算）。先逐请求计算 ITL 再取分位数，不能用 P90 时延除以 P90 输出长度。[交互速度](https://github.com/SemiAnalysisAI/InferenceX/blob/1ab14727142865d5b1315fc278fdbed1f7d5dae6/inferencex-e2e/infx/results/agentic/request_metrics.py#L68-L90)的 P90 是 1/P90(ITL)，描述慢端速度，不能按“最快 10% 用户的速度”解释。其标准差单独对每请求 ITL 的倒数取总体标准差。

| 主点统计 | 原始 TTFT ms | 原始内容 ITL ms/token | 原始完整 ITL ms/token | API TTFT s | API ITL s/token |
|---|---:|---:|---:|---:|---:|
| 均值 | 463.984577085 | 2.901019861 | 2.902191168 | 0.46398 | 0.0029 |
| P50 | 291.144422000 | 2.812113833 | 2.812933086 | 0.29114 | 0.00281 |
| P75 | 381.358175000 | 2.852607702 | 2.852875134 | 0.38136 | 0.00285 |
| P90 | 765.237034600 | 3.133675615 | 3.133819949 | 0.76524 | 0.00313 |
| P95 | 1341.658464850 | 3.232355496 | 3.232819514 | 1.34166 | 0.00323 |
| 总体标准差 | 865.639331466 | 0.466106996 | 0.466452391 | 0.86564 | 0.00047 |

[序列化](https://github.com/SemiAnalysisAI/InferenceX/blob/1ab14727142865d5b1315fc278fdbed1f7d5dae6/inferencex-e2e/infx/results/agentic/process_agentic_result.py#L49-L67)会[舍入到五位小数](https://github.com/SemiAnalysisAI/InferenceX/blob/1ab14727142865d5b1315fc278fdbed1f7d5dae6/inferencex-e2e/infx/results/agentic/common.py#L78-L93)，单位为秒时步长为 10 µs。主点完整 ITL 原始 P90 的倒数为 319.099379079，写入聚合的 `p90_full_response_intvty` 为 319.09938。App [展开嵌套指标](https://github.com/SemiAnalysisAI/InferenceX-app/blob/6537736218358ea9a08d83cf951d5e4d5896fbf2/packages/db/src/etl/agentic-v3-flatten.ts#L67-L86)，[用 full 覆盖 ITL](https://github.com/SemiAnalysisAI/InferenceX-app/blob/6537736218358ea9a08d83cf951d5e4d5896fbf2/packages/db/src/etl/full-response-interactivity.ts#L154-L177)，[再对舍入后的 ITL 求倒数](https://github.com/SemiAnalysisAI/InferenceX-app/blob/6537736218358ea9a08d83cf951d5e4d5896fbf2/packages/db/src/etl/benchmark-mapper.ts#L218-L255)，因此公开 `p90_intvty=1/0.00313=319.4888178913738`。两种交互速度的约 0.12% 差异来自运算顺序。

#### 如何判断实际采用了哪一组

| 证据 | 内容口径预测 | 完整响应口径预测 | API 实际 |
|---|---:|---:|---:|
| #448824 P90 ITL，s | 0.00313 | 0.00313 | 0.00313，无法单独区分 |
| #448824 交互速度标准差 | 31.77434 | **31.76917** | **31.76917** |
| #448827 P90 ITL，s | 0.01139 | **0.01140** | **0.01140** |
| #448827 交互速度轴，token/s/user | 87.796312555 | **87.719298246** | **87.719298246** |
| #448827 P90 TPOT，s | **0.01139** | 0.01140 | **0.01139**，该字段保留内容口径 |

辅助点来自[原始工件](evidence/archives/15776674279.zip)、[聚合工件](evidence/archives/15775578673.zip)和[API 行](evidence/contrast-point.json)。3,957 条总记录，276 条非 profiling、64 条错误、63 条两者重叠，有效 3,680 条。内容 P90 为 11.394675036 ms，完整 P90 为 11.403605217 ms。第 1,646 行 OSL=1，两种 ITL 都无值。第 2,933 行 OSL=2 且 TTFT 等于最后内容时延，内容 ITL 为 0，完整 ITL 为 0.03287 ms。harness 汇总保留 0，生产端仅保留正值，导致生产内容分布 n=3,678、完整分布 n=3,679。将完整分布限制在共同的 3,678 条正值请求后，P90 为 11.404208105 ms，仍舍入为 0.01140 s。因而辅助点的判别不依赖这一条零值。其他看板字段如 TPOT 或请求时间轴的 tpotMs 可能继续展示内容口径，引用“看板 ITL”时应说明具体字段和图轴。

### 4. 每 GPU 吞吐的分子、分母与边界

[生产吞吐实现](https://github.com/SemiAnalysisAI/InferenceX/blob/1ab14727142865d5b1315fc278fdbed1f7d5dae6/inferencex-e2e/infx/results/agentic/request_metrics.py#L222-L259)取有效行的最早 request_start_ns 和最晚 request_end_ns。两者分别为 `1796329464121965124`、`1796333061688436668`。先做整数减法再换算，时间窗为 **3597.566471544 s**。直接把这两个大整数转为双精度浮点数再做差会损失低位精度。总吞吐包含全部输入 token（包括复用的前缀）和实际输出 token。[GPU 归一化](https://github.com/SemiAnalysisAI/InferenceX/blob/1ab14727142865d5b1315fc278fdbed1f7d5dae6/inferencex-e2e/infx/results/agentic/__init__.py#L276-L281)使用部署总数 8。本点非分离部署，API 的 `num_prefill_gpu=8` 与 `num_decode_gpu=8` 对应同一组卡，二者不能相加得到 16。App [分池修正](https://github.com/SemiAnalysisAI/InferenceX-app/blob/6537736218358ea9a08d83cf951d5e4d5896fbf2/packages/db/src/etl/benchmark-mapper.ts#L222-L234)对本点不生效。

| 有效请求 token | token 总量 | 独立复算 token/s/GPU | 聚合与 API |
|---|---:|---:|---:|
| 输入 | 80,203,765 | 2786.736730037 | 2786.73673 |
| 输出 | 553,732 | 19.239811286 | 19.23981 |
| 合计 | 80,757,497 | 2805.976541322 | 2805.97654 |

例如合计 80,757,497 ÷ 3597.566471544 ÷ 8。总 token 中约 99.31% 为输入。若用总吞吐估算解码能力，结果会偏高，讨论生成能力时应引用输出吞吐。服务端 GPU 侧缓存命中率为 0.98153（聚合工件），不能把 8,020 万输入 token 全部解释为重新计算的预填充量。

| 时间窗 | 主点实测 | 具体用途 |
|---|---:|---|
| 配置时长 | 3600 s | 计划目标、harness 尾部覆盖的期望时长 |
| 真实 profiling 边界 | 3600.001237234 s | 原始 server metrics 的 `summary.phase_time_ranges.profiling`。用 553,732 除以它，得到 153.8143915821125 token/s，与 harness 摘要的 `output_token_throughput.avg` 完全相等。[观测窗优先规则](https://github.com/SemiAnalysisAI/agentx-harness/blob/18015a2d77a6077bee9750c6929a889d52c7df54/src/aiperf/metrics/metric_dicts.py#L217-L238)、[输出速率](https://github.com/SemiAnalysisAI/agentx-harness/blob/18015a2d77a6077bee9750c6929a889d52c7df54/src/aiperf/metrics/types/output_token_throughput_metrics.py#L19-L45) |
| 最后内容响应与最早请求之差 | 3597.566375317 s | 由逐请求 `start + request_latency` 得到，harness 汇总 `benchmark_duration.avg` 为 3597.566375424 s，两者差 107 ns。[内容末时刻](https://github.com/SemiAnalysisAI/agentx-harness/blob/18015a2d77a6077bee9750c6929a889d52c7df54/src/aiperf/metrics/types/max_response_metric.py#L27-L45) |
| 生产端有效请求窗 | 3597.566471544 s | 对应看板分母。输出速率为 153.918490285 token/s，舍入为 153.91849。辅助点该窗为 3614.296536164 s，可能超过配置时长，不能用固定 3600 s 替代。 |

### 5. 服务端 token 为何多出 380,809 个输入和 1 个输出

**【已证实事实】** 原始 `aiperf_artifacts/server_metrics_export.json` 中 profiling 的两组 `sglang:prompt_tokens` 合计 80,584,574，`sglang:generation_tokens` 合计 553,733。与客户端有效行相比，分别多 **380,809** 和 **1**。API 的 `total_prompt_tokens`、`total_generation_tokens` 对应这两个服务器计数，和上述每卡吞吐分子来自不同来源。服务端聚合的 `requests_completed=282` 取自有效请求数，字段位于同一块不保证它们对应同一个样本集合。[SGLang 计数器读取](https://github.com/SemiAnalysisAI/InferenceX/blob/1ab14727142865d5b1315fc278fdbed1f7d5dae6/inferencex-e2e/infx/results/agentic/backends/sglang.py#L42-L54)、[回退与请求计数](https://github.com/SemiAnalysisAI/InferenceX/blob/1ab14727142865d5b1315fc278fdbed1f7d5dae6/inferencex-e2e/infx/results/agentic/server_metrics.py#L76-L83)、[客户端计数](https://github.com/SemiAnalysisAI/InferenceX/blob/1ab14727142865d5b1315fc278fdbed1f7d5dae6/inferencex-e2e/infx/results/agentic/backends/base.py#L104-L119)、[API 映射](https://github.com/SemiAnalysisAI/InferenceX-app/blob/6537736218358ea9a08d83cf951d5e4d5896fbf2/packages/db/src/etl/agentic-v3-flatten.ts#L34-L55)。

**【推测性观点，高置信度】** 差额可归因于第 39 行客户端未收到有效内容的请求。该行是唯一 profiling 错误，`error_isl=380809`，客户端请求跨度 148.629 ms。上一条请求已在 10.005 s 前完成，下一条请求在错误结束 10.005 s 后才开始，没有其他客户端请求重叠。以其开始为基准，服务端 +0.085127710 s 开始的 1 s 切片恰增加 **380,809 个输入、1 个输出**，相邻两侧切片为 0。数量和时段均吻合。服务器计数器未提供逐 token 的 request ID，无法据此证明具体的 token 内容或客户端为何未收到内容。预热也有一个错误，但不在 profiling 窗内。

### 6. 复跑与局限

在案例目录执行 `bash metrics/verify.sh`，使用 Python 3.10+，无需安装依赖或网络。脚本读取四个 ZIP 和两行公开点 JSON，重算并比对[主点结果](metrics/results.json)与[辅助点结果](metrics/contrast-results.json)。主点读取服务器采样，辅助点只核对请求和聚合，未重复检查服务器采样。结果含输入文件 SHA-256、逐项对照、有效请求诊断、逐条公式最大偏差和错误邻域。默认使用 8 卡，再与聚合 `num_gpus` 对照。生产端和 API 对照在按流程换算与舍入后使用精确相等，harness 时延统计和逐请求公式使用 10⁻¹² s 的浮点计算容差。与保存结果进行字节比较时，不同 Python 版本的浮点末位格式可能有差异，优先检查 `checks` 和 `ok`。

两点为同批不同并发，不能作为独立重复实验估计性能稳定性。主点的 282 次请求仅来自 4 个源轨迹，包含父子依赖，逐请求独立同分布假设不成立。本章 P90 是经验分位数，没有额外假设或报告置信区间。性能复现还需真实部署、外部语料、服务侧时序和独立重复。本次完成的是既有公开测量结果的独立数值复核。


---

## 测量点 448824 的生产入库证据与 submission_valid 审计

核验日期 2026-12-05（北京时间）。下表运行时间统一使用 UTC。本章将三个问题分开验证。这个点是否正式入库，原始回放是否标为有效，正式链路是否以该字段作决策。

### 核心结论

- **【已证实事实】点 448824 已经走完生产摄取。** PR #5375 的合并作业复用测量运行 47192298516，触发 App 运行 47224036656。机器人回执写明 production。App 工件进一步把 **448824**、具体镜像与配方指纹、GPU 遥测序列 7236 和可读的 API 连在一起。这个证据强于仅观察到 PR 页面上的预览链接。
- **【已证实事实】该点原始文件中 `metadata.submission_valid=true`，正式 benchmark 聚合 JSON 未保留该字段。** 归档统计成功 282、错误 1、完成 283、上下文溢出 0，未取消。一个标为 true 的点被发布，只能证明两件事同时发生，无法单独证明该字段是发布的必要条件。
- **【已证实事实】在当时的公开实现中，改变该字段无法改变本地重演的评分、入库与查询结果。** 仅把真实工件的 `metadata.submission_valid` 改为 false、添加无效理由或删除字段，历史 InferenceX 的验证器和评分函数都通过，重建的聚合完全相同。历史 App 的映射器、实际 SQL 写入和最新/指定日期查询均返回同一个实验点。错误率超过 10%、回放进程失败、App 接收到明确失败的 benchmark outcome 或零成功请求则会影响对应阶段。
- **【推测性观点，高置信度】就这次发布路径而言，`submission_valid` 是 harness 场景合规结论，公开的下游代码没有把这个布尔值本身设为独立的发布门槛。** 部分触发无效的原因另有阻断逻辑，例如指标覆盖不足会同时产生致命错误。以下实验没有向生产库提交 false，不能据此声称所有无效点都能上榜，或所有人工审查与私有策略都忽略它。

### 一、从 PR 到生产点的证据链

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

### 二、哪个步骤消费哪个判定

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

### 三、真实工件的反事实对照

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

### 四、复现和下一步

在 inferenceX-pro 根目录执行。第一条仅依赖 Python 标准库，核对官方 ZIP 摘要、原始文件、两个作业、回调和点身份。第二条需要本地 Git 已含历史提交、Python 3.12、uv、Bun 和缓存中的锁定依赖。首次需要获取依赖时去掉 `OFFLINE=1`。本机使用 Python 3.12.1、Bun 1.3.14、PGlite 0.5.16，已在隔离环境执行两条命令，并逐字对比三份输出。运行过程中不写生产数据库。

```bash
python3 cases/agentx-public-point/publication/verify_receipt.py
OFFLINE=1 bash cases/agentx-public-point/publication/reproduce.sh
```

如果研究方希望把场景合规作为正式规则，建议在聚合中保留原始三态与原因，并在摄取决策处实现可审计的明确策略。对历史缺失记录应保留“未知”，不能默认为通过。验收测试应分别覆盖真、假、缺失、阈值边界，以及“有工件但作业失败”。如果目标是进一步证明线上是否接纳某类 false，应寻找已经正式发布、且原始 profile 为 false 的历史观测，再逐点核对同一回执与身份。无需向生产系统注入伪造数据。


---

## 公开看板如何把 #448824 画成一个点

[返回案例](README.md) · [逐请求与聚合复算](metrics.md) · [正式发布判定](publication.md) · [打开固定运行的中文主图](https://inferencex.semianalysis.com/zh/infx/inference/glm-5-3?i_gpus=b300_sglang&i_seq=agentic-traces&i_prec=fp4&i_metric=y_tpPerGpu&i_best=0&i_optimal=0&i_xmode=interactivity&g_runid=47192298516&g_rundate=2026-12-03) · [打开点详情](https://inferencex.semianalysis.com/zh/infx/inference/agentic/448824?g_model=GLM-5.3)

### 1. 核心结论

**【已证实事实】同一个点有两种“交互性”。** 推理主图的横坐标是 **1 / 已按秒舍入的完整响应 ITL 的 P90**。点详情的“交互性随时间变化”使用请求级 `tpotMs`，本批由**内容 ITL** 提供，再按阶段和时间窗求分位数。主点 #448824 在主图为 **319.488818 token/s/user**，详情页全部有效请求的累计值为 **319.111593 token/s/user**。只看整数 319 无法识别口径。用同次运行的 #448827 可排除内容 ITL 作为主图分母。

**【已证实事实】主点来自公开发布的数据集。** #448824 的模型为 `nvidia/GLM-5.3-NVFP4`，单节点 B300 × 8、SGLang、TP8、MTP、并发 1、offload 关闭。`best=false` 时该点出现在当前原始视图，开启默认的每 SKU 最佳系列筛选后隐藏。访问时未加 `unofficialrun`。发布、被前沿算法保留、默认显示是三个独立状态。该点没有在公开响应中暴露 `submission_valid`，字段缺席本身无法判断它是否参与上游发布，见[发布章节的代码与对照实验](publication.md)。

2026-12-05 上海时间采集。保存了 [HTTP 请求、时间、缓存头与 SHA-256](dashboard/api/http.json)、[未修改的原始行响应](dashboard/api/raw.json)、[视图读数](dashboard/api/selected.json)、[浏览器实际读数、选中链接与截图哈希](dashboard/browser/observations.json)。以下截图来自无登录 Chromium，使用公开页面原生选择器及悬浮/点击操作，无数字标注或重绘。

[查看主点截图原文件](dashboard/browser/chart-448824.png)

### 2. 从聚合 JSON 到主图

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

#### 代码中的五个转换位置

1. `flattenAgenticAggRow` 将 `request_metrics.latency` 的统计字段展开成 `p90_itl`、`p90_full_response_itl` 等键，将 `throughput.per_gpu` 的输入/输出/总吞吐展开。见 [agentic-v3-flatten.ts L15-44](https://github.com/SemiAnalysisAI/InferenceX-app/blob/6537736218358ea9a08d83cf951d5e4d5896fbf2/packages/db/src/etl/agentic-v3-flatten.ts#L15-L44)、[agentic-v3-flatten.ts L67-85](https://github.com/SemiAnalysisAI/InferenceX-app/blob/6537736218358ea9a08d83cf951d5e4d5896fbf2/packages/db/src/etl/agentic-v3-flatten.ts#L67-L85)。
2. `mapBenchmarkRow` 识别 AgentX 并调用 `preferFullResponseMetrics`。一旦有任意整段 ITL 统计字段，按分位数删除普通别名，只为有效的整段延迟重建 ITL 与速度。所有整段字段缺席时，旧数据继续使用普通 ITL。随后再次确保正 ITL 的 `intvty=1/itl`。见 [benchmark-mapper.ts L152-163](https://github.com/SemiAnalysisAI/InferenceX-app/blob/6537736218358ea9a08d83cf951d5e4d5896fbf2/packages/db/src/etl/benchmark-mapper.ts#L152-L163)、[benchmark-mapper.ts L218-225](https://github.com/SemiAnalysisAI/InferenceX-app/blob/6537736218358ea9a08d83cf951d5e4d5896fbf2/packages/db/src/etl/benchmark-mapper.ts#L218-L225)、[full-response-interactivity.ts L154-170](https://github.com/SemiAnalysisAI/InferenceX-app/blob/6537736218358ea9a08d83cf951d5e4d5896fbf2/packages/db/src/etl/full-response-interactivity.ts#L154-L170)、[benchmark-mapper.ts L246-254](https://github.com/SemiAnalysisAI/InferenceX-app/blob/6537736218358ea9a08d83cf951d5e4d5896fbf2/packages/db/src/etl/benchmark-mapper.ts#L246-L254)。
3. 客户端的 `rowToAggDataEntry` 再应用同一别名规则，直接传递每卡吞吐与 TTFT。该步骤避免旧数据或其他来源的百分位速率定义漂移。`1/P90(ITL)` 描述较慢一侧请求，和 `P90(1/ITL)` 含义不同。见 [benchmark-transform.ts L83-134](https://github.com/SemiAnalysisAI/InferenceX-app/blob/3aa13aded9b8636c8c1ef3594f8a75303415ee7f/packages/app/src/lib/benchmarks/benchmark-transform.ts#L83-L134)、[benchmark-transform.ts L204-211](https://github.com/SemiAnalysisAI/InferenceX-app/blob/3aa13aded9b8636c8c1ef3594f8a75303415ee7f/packages/app/src/lib/benchmarks/benchmark-transform.ts#L204-L211)、[benchmark-transform.ts L282-292](https://github.com/SemiAnalysisAI/InferenceX-app/blob/3aa13aded9b8636c8c1ef3594f8a75303415ee7f/packages/app/src/lib/benchmarks/benchmark-transform.ts#L282-L292)。
4. 视图端点默认选 P90，返回横轴统计、字段和显示标签。`xmode=ttft` 时选择 `p90_ttft`，`metric=y_outputTputPerGpu` 时切换到每卡输出吞吐。两者均用公开端点实查，见 [TTFT 投影](dashboard/api/view-ttft.json) 和 [输出吞吐投影](dashboard/api/view-output.json)。参见 [route.ts L375-382](https://github.com/SemiAnalysisAI/InferenceX-app/blob/3aa13aded9b8636c8c1ef3594f8a75303415ee7f/packages/app/src/app/api/v1/views/inference/route.ts#L375-L382)、[series.ts L575-589](https://github.com/SemiAnalysisAI/InferenceX-app/blob/3aa13aded9b8636c8c1ef3594f8a75303415ee7f/packages/app/src/lib/views-api/series.ts#L575-L589)。
5. 浏览器从实际渲染的 SVG 刻度推算目标像素，在画布上悬浮后点击。脚本检查详情链接含 `/agentic/448824` 或 `/agentic/448827`，GitHub 链接含 `47192298516`，并核对面板的 x/y 三位小数。这样可以排除点选到邻近配置的情况。主点的悬浮文本只显示 2806 和 319，面板另有 2805.977 和 319.489。按 y 的总 token 计费或归因前，注意 2805.97654 中绝大部分是输入，输出只有 19.23981。该点的原始缓存命中率约 98.15%，逻辑输入 token 的处理速率不代表全部输入都重新执行了模型计算。

### 3. 详情时序使用另一种逐请求指标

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

### 4. 时间与代码版本能追到哪里

| GitHub 运行 | 开始时间 UTC | 意义 |
|---|---|---|
| [Run Sweep 47192298516](https://github.com/SemiAnalysisAI/InferenceX/actions/runs/47192298516/attempts/1) | 2026-12-03 20:06:17 | 测量来源，API 的 `run_url` 指向此运行 |
| [Merge Ingest 47223955139](https://github.com/SemiAnalysisAI/InferenceX/actions/runs/47223955139) | 同日 23:05:02 | 复用上面的工件，触发正式摄取。API 的 `run_started_at` 为此时间 |
| [App Ingest 47224036656](https://github.com/SemiAnalysisAI/InferenceX-app/actions/runs/47224036656) | 同日 23:05:31 | 摄取代码 SHA `6537736218358ea9a08d83cf951d5e4d5896fbf2` |

[正式摄取日志节选](dashboard/provenance/ingest-excerpts.txt) 同时列出来源、复用元数据和触发运行。复用模式下，`workflowGhInfo` 保留来源运行信息，但以触发运行的 `createdAt` 和 `runStartedAt` 覆盖时间，随后 upsert `workflow_runs`。所以 **`run_url` 和 `run_started_at` 分别指向测量与合并触发事件**，不能把时间差算入压测分母。见 [ingest-ci-run.ts L305-317](https://github.com/SemiAnalysisAI/InferenceX-app/blob/6537736218358ea9a08d83cf951d5e4d5896fbf2/packages/db/src/ingest-ci-run.ts#L305-L317)、[workflow-run.ts L121-154](https://github.com/SemiAnalysisAI/InferenceX-app/blob/6537736218358ea9a08d83cf951d5e4d5896fbf2/packages/db/src/etl/workflow-run.ts#L121-L154)。

**【已证实事实】** 采集时 GitHub 最新的 [Production 部署 8302988420](https://api.github.com/repos/SemiAnalysisAI/InferenceX-app/deployments/8302988420) 为 `3aa13aded9b8636c8c1ef3594f8a75303415ee7f`，[部署状态](https://api.github.com/repos/SemiAnalysisAI/InferenceX-app/deployments/8302988420/statuses)在 2026-12-05 03:07:30 UTC 为成功。其与摄取版本之间，本章核对的 12 个关键源文件 Git blob 全部相同，见 [版本与文件哈希](dashboard/provenance/versions.json)。**【推测性观点】** 该部署是自定义域名当时的合理候选。公开响应没有提供绑定此次请求的 Git SHA，无法独立排除别名切换或缓存仍含旧内容。这里的线上数值结论依赖实际 HTTP 响应和浏览器，而代码引用区分已知摄取版本与候选展示版本。

### 5. 复查步骤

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
