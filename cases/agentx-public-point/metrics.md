# 从 294 条请求复算公开测点 #448824

2026-12-05，北京时间。主点为 GLM-5.3、SGLang、8 张 B300、FP4、TP8、MTP、非分离部署、会话树并发 1。辅助点 #448827 使用同批并发 25，专用于辨别两种 ITL。数据来自 [运行 47192298516](https://github.com/SemiAnalysisAI/InferenceX/actions/runs/47192298516) 的[逐请求工件](evidence/archives/15774731626.zip)、[聚合工件](evidence/archives/15776675691.zip)和[公开 API 行](evidence/point.json)。本章数字由[独立脚本](metrics/recompute.py)直接从工件重算，只使用 Python 标准库，未调用三个仓库的统计函数。永久源码链接按实际使用的版本固定。

## 核心结论

**【已证实事实】AgentX 的交互速度轴采用完整响应 ITL，取其 P90 的倒数。** 本点 P90 TTFT 为 **765.2370346 ms**，内容 ITL 的 P90 为 **3.133675615 ms/token**，完整响应 ITL 的 P90 为 **3.133819949 ms/token**。两者换成秒、保留五位小数均为 0.00313，单看图上横坐标无法区分。借助主点交互速度标准差、同批辅助点的 P90 和实际入库代码，可以确定字段来源。分母为 8 张卡，每 GPU 总吞吐 **2,805.97654 token/s**，其中输入 **2,786.73673**，输出 **19.23981**。

**【已证实事实】生产聚合与 API 对本点的数值变换可完整复算。** 55 个聚合字段和 61 个 API 数值字段逐个精确相等，辅助点也各有 55 和 61 个精确匹配。范围是 TTFT、E2EL、两种 ITL、交互速度、输入输出长度和客户端吞吐相关字段，API 另包含 6 个 TPOT 统计值。该对照只涵盖脚本列明的值。计数、身份、逐请求公式、harness 汇总与服务端计数有各自断言。两点的 `metadata.submission_valid` 均为 true。它是否被发布流程读取，应沿发布代码单独判断，不能从这两个正例推出。

## 1. 先确定哪些请求进入分母

| 本点阶段 | 无错误 | 有错误 | 纳入生产时延与吞吐 |
|---|---:|---:|---:|
| warmup | 10 | 1 | 0 |
| profiling | 282 | 1 | 282 |
| 合计 | 292 | 2 | 282 |

[生产过滤规则](https://github.com/SemiAnalysisAI/InferenceX/blob/1ab14727142865d5b1315fc278fdbed1f7d5dae6/inferencex-e2e/infx/results/agentic/artifacts.py#L38-L78)按集合排除非 profiling 与存在错误的记录，历史缺失 phase 的行可以纳入。本点剔除 11 + 2 − 1 = 12 行。分母中有 43 条子代理请求、4 个不同 source trace ID，没有缺失阶段、缺失 ISL/OSL、时间倒置、重复请求 ID 或取消标记。282 条均有正 TTFT、内容 ITL 和完整响应 ITL。配置的 393 个条目是可取用的语料上限，实际测量只触及其中的子集。错误率若用于描述测量阶段，应写 1/283，不能把 2/294 当作 profiling 错误率。

## 2. 三个不同的结束时刻

设 S 为请求开始，F 为首个内容块，C 为最后内容块，R 为最后原始响应块，H 为显式 HTTP 请求结束，O 为输出 token 数，b 为首内容块 token 数。回放日志提供的是请求级指标及部分时间戳。ACK 可能早于 F。

| 指标 | 源码计算 | 从公开 JSONL 怎样交叉核对 |
|---|---|---|
| TTFT | F−S。[harness 实现](https://github.com/SemiAnalysisAI/agentx-harness/blob/18015a2d77a6077bee9750c6929a889d52c7df54/src/aiperf/metrics/types/ttft_metric.py#L41-L56) | 取 `request_latency − Σ inter_chunk_latency`。逐块间隔从 F 到 C 累加，可消去 C。对 282 条逐一核对，最大绝对差 4.50×10⁻¹⁵ s。也可取 `request_latency − decode_duration`。[逐块间隔](https://github.com/SemiAnalysisAI/agentx-harness/blob/18015a2d77a6077bee9750c6929a889d52c7df54/src/aiperf/metrics/types/inter_chunk_latency_metric.py#L56-L74) |
| 内容 ITL | (C−F)/(O−b)。首块数缺失或不一致时用 b=1，O<2 无值。[harness 实现](https://github.com/SemiAnalysisAI/agentx-harness/blob/18015a2d77a6077bee9750c6929a889d52c7df54/src/aiperf/metrics/types/inter_token_latency_metric.py#L21-L104) | 本点全部满足 `(request_latency−TTFT)/(OSL−1)`，最大差 3.47×10⁻¹⁸ s。只能确认此处数值等价，无法从 JSONL 分辨首块真实有 1 个 token 与计数回退。 |
| 完整响应 ITL | (H−F)/(O−1)，H 取 `record.request.end_perf_ns`。[时长](https://github.com/SemiAnalysisAI/agentx-harness/blob/18015a2d77a6077bee9750c6929a889d52c7df54/src/aiperf/metrics/types/decode_duration_metric.py#L44-L77)、[分母](https://github.com/SemiAnalysisAI/agentx-harness/blob/18015a2d77a6077bee9750c6929a889d52c7df54/src/aiperf/metrics/types/inter_token_latency_metric.py#L105-L134) | `full_decode_duration/(OSL−1)` 精确重建到浮点误差，282 条最大差 8.68×10⁻¹⁹ s。完整 ITL 比内容 ITL 平均长 1.1713 µs/token。 |
| metadata 近似 ITL | (R−S−TTFT)/(O−1)。[原始末块时间](https://github.com/SemiAnalysisAI/agentx-harness/blob/18015a2d77a6077bee9750c6929a889d52c7df54/src/aiperf/records/record_processor_service.py#L303-L308)传给[元数据构造](https://github.com/SemiAnalysisAI/agentx-harness/blob/18015a2d77a6077bee9750c6929a889d52c7df54/src/aiperf/records/record_processor_service.py#L234-L258)，优先于显式请求结束。 | 逐条与完整 ITL 比较，282/282 差异均超过 1 ns/token，最大 43.58 µs/token。App 的[历史回填](https://github.com/SemiAnalysisAI/InferenceX-app/blob/6537736218358ea9a08d83cf951d5e4d5896fbf2/packages/db/src/etl/full-response-interactivity.ts#L61-L103)依次尝试显式 full ITL、full decode、metadata 时间差和 HTTP 时长。主点 282 条都有显式 full ITL，不需要回填。 |

**手算一条。** `profile_export.jsonl` 第 12 行，ID `0aa9df5f-9128-493f-b3f5-f403bfd50b50`，OSL 1,366。TTFT 11.746432315 s，最后内容到达用时 15.702108040 s，完整解码用时 3.956103645 s。内容 ITL 为 (15.702108040−11.746432315)/1,365 = **2.897930934 ms**，完整 ITL 为 3.956103645/1,365 = **2.898244429 ms**。用 metadata 时间戳重建得到 **2.897970754 ms**。三者数值各异。这是同源遥测字段间的代数复核，工件不含可重新解析的网络抓包或完整原始 SSE 事件，无法独立验证时钟采集本身。

## 3. 逐请求分布如何变成图上横坐标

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

### 如何判断实际采用了哪一组

| 证据 | 内容口径预测 | 完整响应口径预测 | API 实际 |
|---|---:|---:|---:|
| #448824 P90 ITL，s | 0.00313 | 0.00313 | 0.00313，无法单独区分 |
| #448824 交互速度标准差 | 31.77434 | **31.76917** | **31.76917** |
| #448827 P90 ITL，s | 0.01139 | **0.01140** | **0.01140** |
| #448827 交互速度轴，token/s/user | 87.796312555 | **87.719298246** | **87.719298246** |
| #448827 P90 TPOT，s | **0.01139** | 0.01140 | **0.01139**，该字段保留内容口径 |

辅助点来自[原始工件](evidence/archives/15776674279.zip)、[聚合工件](evidence/archives/15775578673.zip)和[API 行](evidence/contrast-point.json)。3,957 条总记录，276 条非 profiling、64 条错误、63 条两者重叠，有效 3,680 条。内容 P90 为 11.394675036 ms，完整 P90 为 11.403605217 ms。第 1,646 行 OSL=1，两种 ITL 都无值。第 2,933 行 OSL=2 且 TTFT 等于最后内容时延，内容 ITL 为 0，完整 ITL 为 0.03287 ms。harness 汇总保留 0，生产端仅保留正值，导致生产内容分布 n=3,678、完整分布 n=3,679。将完整分布限制在共同的 3,678 条正值请求后，P90 为 11.404208105 ms，仍舍入为 0.01140 s。因而辅助点的判别不依赖这一条零值。其他看板字段如 TPOT 或请求时间轴的 tpotMs 可能继续展示内容口径，引用“看板 ITL”时应说明具体字段和图轴。

## 4. 每 GPU 吞吐的分子、分母与边界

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

## 5. 服务端 token 为何多出 380,809 个输入和 1 个输出

**【已证实事实】** 原始 `aiperf_artifacts/server_metrics_export.json` 中 profiling 的两组 `sglang:prompt_tokens` 合计 80,584,574，`sglang:generation_tokens` 合计 553,733。与客户端有效行相比，分别多 **380,809** 和 **1**。API 的 `total_prompt_tokens`、`total_generation_tokens` 对应这两个服务器计数，和上述每卡吞吐分子来自不同来源。服务端聚合的 `requests_completed=282` 取自有效请求数，字段位于同一块不保证它们对应同一个样本集合。[SGLang 计数器读取](https://github.com/SemiAnalysisAI/InferenceX/blob/1ab14727142865d5b1315fc278fdbed1f7d5dae6/inferencex-e2e/infx/results/agentic/backends/sglang.py#L42-L54)、[回退与请求计数](https://github.com/SemiAnalysisAI/InferenceX/blob/1ab14727142865d5b1315fc278fdbed1f7d5dae6/inferencex-e2e/infx/results/agentic/server_metrics.py#L76-L83)、[客户端计数](https://github.com/SemiAnalysisAI/InferenceX/blob/1ab14727142865d5b1315fc278fdbed1f7d5dae6/inferencex-e2e/infx/results/agentic/backends/base.py#L104-L119)、[API 映射](https://github.com/SemiAnalysisAI/InferenceX-app/blob/6537736218358ea9a08d83cf951d5e4d5896fbf2/packages/db/src/etl/agentic-v3-flatten.ts#L34-L55)。

**【推测性观点，高置信度】** 差额可归因于第 39 行客户端未收到有效内容的请求。该行是唯一 profiling 错误，`error_isl=380809`，客户端请求跨度 148.629 ms。上一条请求已在 10.005 s 前完成，下一条请求在错误结束 10.005 s 后才开始，没有其他客户端请求重叠。以其开始为基准，服务端 +0.085127710 s 开始的 1 s 切片恰增加 **380,809 个输入、1 个输出**，相邻两侧切片为 0。数量和时段均吻合。服务器计数器未提供逐 token 的 request ID，无法据此证明具体的 token 内容或客户端为何未收到内容。预热也有一个错误，但不在 profiling 窗内。

## 6. 复跑与局限

在案例目录执行 `bash metrics/verify.sh`，使用 Python 3.10+，无需安装依赖或网络。脚本读取四个 ZIP 和两行公开点 JSON，重算并比对[主点结果](metrics/results.json)与[辅助点结果](metrics/contrast-results.json)。主点读取服务器采样，辅助点只核对请求和聚合，未重复检查服务器采样。结果含输入文件 SHA-256、逐项对照、有效请求诊断、逐条公式最大偏差和错误邻域。默认使用 8 卡，再与聚合 `num_gpus` 对照。生产端和 API 对照在按流程换算与舍入后使用精确相等，harness 时延统计和逐请求公式使用 10⁻¹² s 的浮点计算容差。与保存结果进行字节比较时，不同 Python 版本的浮点末位格式可能有差异，优先检查 `checks` 和 `ok`。

两点为同批不同并发，不能作为独立重复实验估计性能稳定性。主点的 282 次请求仅来自 4 个源轨迹，包含父子依赖，逐请求独立同分布假设不成立。本章 P90 是经验分位数，没有额外假设或报告置信区间。性能复现还需真实部署、外部语料、服务侧时序和独立重复。本次完成的是既有公开测量结果的独立数值复核。
