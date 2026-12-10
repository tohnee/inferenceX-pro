# agentx-harness 源码研究报告

研究日期 2026-12-05（北京时间） · [SemiAnalysisAI/agentx-harness](https://github.com/SemiAnalysisAI/agentx-harness) · [提交 18015a2d77a6077bee9750c6929a889d52c7df54](https://github.com/SemiAnalysisAI/agentx-harness/commit/18015a2d77a6077bee9750c6929a889d52c7df54)，本地标签 `agentx-v1.0.14`，提交时间 2026-11-13 15:22:11 −05:00。结论限于该树。正文链接指向本地源码，行号对应这个提交。

## 1. 核心结论

**【已证实事实】AgentX 衡量一个推理服务在多轮编码代理轨迹下的性能。** 它从 Weka 记录重建输入长度、输出预算、块级公共前缀、请求间隔和父子依赖，然后向指定服务发送合成消息。主要研究问题是大规模共享前缀、多会话竞争和并行分支下，服务能以怎样的延迟处理多少工作。这里的“代理”指负载来源和调度结构。工具结果可以合成为消息，代码修复成功率、工具真正执行后的环境变化、模型回答质量均不在此场景的评分范围内。独立的 AIPerf accuracy 功能有另一条评测链。见 [weka_trace.py L1401–1457](../agentx-harness/src/aiperf/dataset/loader/weka_trace.py#L1401-L1457)、[weka_synth_buf.py L80–150](../agentx-harness/src/aiperf/dataset/loader/weka_synth_buf.py#L80-L150)、[inferencex_agentx_mvp.py L7–40](../agentx-harness/src/aiperf/common/scenario/inferencex_agentx_mvp.py#L7-L40)。

**【已证实事实】`--concurrency N` 控制的是 N 条可复用的根轨迹通道（lane）。** 每条通道容纳一棵会话树，其中有思考期、等待子任务的父会话，以及可同时发请求的子会话。因此同一个 N 可以产生很低或很高的瞬时 HTTP 并发。若比较调度器，至少同时看在途请求数随时间的曲线、请求长度分布、有效吞吐和延迟分位数。[agentic_replay.py L37–54](../agentx-harness/src/aiperf/timing/strategies/agentic_replay.py#L37-L54)、[trajectory_source.py L479–569](../agentx-harness/src/aiperf/timing/trajectory_source.py#L479-L569)。

**【已证实事实】“提交有效”是有明确边界的判定。** 场景校验、运行取消、上下文溢出、尾部延迟信号覆盖分别检查不同问题。即使标记为真，仍可能存在普通请求错误、输出长度失配、长时间无流量区间或负载发生器饱和。第 6 节给出分母和数值例子。两个均有效的结果也可能用了不同语料、采样区间、预热和路由策略。[aggregate_base_exporter.py L122–149](../agentx-harness/src/aiperf/exporters/aggregate/aggregate_base_exporter.py#L122-L149)、[metrics/accumulator.py L360–403](../agentx-harness/src/aiperf/metrics/accumulator.py#L360-L403)。

**【推测性观点，高置信度】** 此工具最适合研究 KV 缓存、长上下文调度、路由亲和性和预填充/解码资源分配。要外推到生产，应先比较生产流量与合成回放的前缀共享、分支数、间隔和长度分布。尤其对依赖真实文本分布的推测解码接受率、MoE 专家分布，结构相似不足以保证相同结果。仓库 README 对轨迹采集成本的介绍没有配套财务证据，本报告不采用它作为代表性权重。

## 2. 源码范围与产品边界

该提交有 2,408 个跟踪文件，`src/` 855、`tests/` 1,294、`docs/` 160、`tools/` 31、`fern/` 14、`.github/` 17、`notebooks/` 3，其余 34。全文以运行链为主线，另有完整目录导航。文件数量体现研究范围，不能替代分支覆盖率。

| 身份 | 具体实现 | 对复现的影响 |
|---|---|---|
| 源码项目 | [pyproject.toml L11–23](../agentx-harness/pyproject.toml#L11-L23) 声明 `aiperf 0.13.0`、Python 3.11–3.13、Apache-2.0。源码入口为 `aiperf.cli:app`。 | 直接安装项目源树后，使用 `aiperf profile --scenario agentx`。不要假定源树已安装 `agentx` 命令。 |
| 发行包 | [build_agentx_release.py L20–101](../agentx-harness/tools/build_agentx_release.py#L20-L101) 从 `agentx-v…` 标签提取版本，把跟踪文件复制进临时目录，改名 `agentx-harness`，增加 `agentx` 入口、提高 datasets 版本下限到 4.7.0，写入 `_build_info.py` 的提交 SHA。 | 两个发行包共享 `aiperf` Python 包名，应隔离安装。README 示例的 1.0.7 是文档值，本报告按 SHA 分析，未把示例版本当作当前发布版本。 |
| 命令包装 | [agentx_cli.py L23–56](../agentx-harness/src/agentx_cli.py#L23-L56) 复制 AIPerf 命令集，只在第一个参数为 `profile` 且未显式指定场景或 YAML 时插入 `--scenario agentx`。 | `agentx profile -f conf.yaml` 以文件配置为准。归档解析后的配置，不能仅记录命令品牌。 |
| 通用引擎 | [cli_commands/profile.py L15](../agentx-harness/src/aiperf/cli_commands/profile.py#L15)、[_single_run.py L33](../agentx-harness/src/aiperf/cli_runner/_single_run.py#L33)、[system_controller.py L229–369](../agentx-harness/src/aiperf/controller/system_controller.py#L229-L369) 负责配置、控制器、服务注册、配置屏障和启动。 | AgentX 特化分散在场景、数据加载、调度、记录和导出层。只阅读包装入口会遗漏大部分语义。 |

### 两套场景及实际默认值

| 项目 | `inferencex-agentx-mvp` | `agentx` 参数式运行 |
|---|---|---|
| 共用规则 | agentic_replay，流式，ignore_eos，允许名单中的轨迹加载器，保留轨迹延迟，禁止输入截断和逐轮延迟上限，首轮前缀标记，全局空闲上限 10 s，时长下限 900 s，信号覆盖下限 0.95 | 通过 `model_copy(update=…)` 继承 |
| 测量时长，起点比例 | 1,800 s，0–1 | 3,600 s，0.25–0.75 |
| 负载设置 | 看解析结果 | chat、seed 42、393 个 dataset entries、每通道额外预热 10 次、预热宽限 1,800 s、单棵树空闲上限 300 s、运行错误阈值 0.10 |
| 记录与运行环境 | 看解析结果 | 服务器 token 数、关闭 GPU 遥测、30 s 状态间隔、1 s 切片。数据与服务配置各 1,800 s 超时、实时指标开启、TCP user timeout 900,000 ms，特定 X-Session-Affinity 头默认关闭，进度停滞超时为 0 |

证据为 [inferencex_agentx_mvp.py L7–77](../agentx-harness/src/aiperf/common/scenario/inferencex_agentx_mvp.py#L7-L77)。注意区分可以覆盖的默认值和强约束。[common/scenario/validator.py L60–132](../agentx-harness/src/aiperf/common/scenario/validator.py#L60-L132) 对冲突报错，使用 `unsafe_override` 绕过可降级冲突时标记无效，缺少所需真实轨迹的数据配置仍可直接失败。名单里出现 `weka_trace` 并不赋予任意本地 JSON 有效身份，后续还检查语料来源 [common/scenario/validator.py L462–490](../agentx-harness/src/aiperf/common/scenario/validator.py#L462-L490)。900 s 以下的本地调试有助于验证接线，不能当作正式提交。

## 3. 从 Weka 轨迹到请求内容

```mermaid
flowchart TD
 A["HF 语料 / 本地轨迹"] --> B["校验、上下文过滤、条目上限"]
 B --> C["还原父子链、合成块与角色增量"]
 C --> D["会话数据与元数据"]
 D --> E["TrajectorySource 采样每条通道的 t*"]
 E --> F["调度器发 credit，依赖满足后放行"]
 D --> G["Worker 准备完整消息"]
 F --> G
 G --> H["端点格式化 → HTTP/SSE → 推理服务"]
 H --> I["返回 credit，更新依赖和定时器"]
 I --> F
 H --> J["解析响应 → 指标列存储 → 有效性与导出"]
```

1. **先决定哪些轨迹入样。** [semianalysis_cc_traces_weka.py L101–226](../agentx-harness/src/aiperf/dataset/loader/semianalysis_cc_traces_weka.py#L101-L226) 从 HF 行构建校验后的 WekaTrace，传给通用转换器。[weka_trace.py L192–241](../agentx-harness/src/aiperf/dataset/loader/weka_trace.py#L192-L241)、[weka_trace.py L968–1029](../agentx-harness/src/aiperf/dataset/loader/weka_trace.py#L968-L1029) 计算轨迹峰值上下文，先按上下文过滤，再按条目数截取。选取前 K 条合格轨迹与随机抽 K 条含义不同。预处理的 `_256k` 语料可以预先移除超限请求，运行时 `max_context_length` 会淘汰整条超限轨迹，两组负载会有不同的长度尾部和分支分布。滚动别名可能变更，日期别名仍应记录下载 revision/内容哈希。[docs/tutorials/agentx-mvp.md L133–150](../agentx-harness/docs/tutorials/agentx-mvp.md#L133-L150)。
2. **识别会话树。** 显式子代理可以映射到前一父轮的 SPAWN 和后续父轮的 JOIN。末尾无父轮继续时可作为后台分支。对展平记录，[weka_agent_chains.py L390–506](../agentx-harness/src/aiperf/dataset/loader/weka_agent_chains.py#L390-L506) 依据哈希前缀扩展链或建立分叉，[weka_agent_chains.py L128–213](../agentx-harness/src/aiperf/dataset/loader/weka_agent_chains.py#L128-L213)、[weka_agent_chains.py L247–315](../agentx-harness/src/aiperf/dataset/loader/weka_agent_chains.py#L247-L315)、[weka_agent_chains.py L571–660](../agentx-harness/src/aiperf/dataset/loader/weka_agent_chains.py#L571-L660) 进一步区分辅助调用、压缩类调用、重叠工作组和链续接。[weka_trace.py L1043–1116](../agentx-harness/src/aiperf/dataset/loader/weka_trace.py#L1043-L1116) 汇总计划并检查重复标识，[weka_trace.py L1401–1538](../agentx-harness/src/aiperf/dataset/loader/weka_trace.py#L1401-L1538) 把串行或并行重建的结果安装回放依赖，再校验元数据。这些推断受阈值影响，不能从分支数直接反推原代理的真实组织结构。
3. **按块合成内容。** [weka_trace.py L825–853](../agentx-harness/src/aiperf/dataset/loader/weka_trace.py#L825-L853)、[weka_trace.py L1362–1399](../agentx-harness/src/aiperf/dataset/loader/weka_trace.py#L1362-L1399) 使用配置或轨迹声明的块长，在当前作用域按 hash ID 重置伪随机数，从已分词语料截取一段 token，末尾不足时回绕，重复 ID 复用已生成块。[weka_prompt_compose.py L10–45](../agentx-harness/src/aiperf/dataset/loader/weka_prompt_compose.py#L10-L45) 根据目标输入长度截断或以位置键控的尾部补齐。[weka_synth_buf.py L540–567](../agentx-harness/src/aiperf/dataset/loader/weka_synth_buf.py#L540-L567) 给出块几何关系。令目标输入长 L，块长 B，当前哈希数 m，前后序列公共前缀块数 p，则覆盖完整块数 c=min(m,⌊L/B⌋)，新完整块数 max(0,c−p)，补齐 token 数为 (L mod B)+B·max(0,⌊L/B⌋−m)。例如 L=250、B=64、仅有两个哈希且 p=1，则覆盖 128 个 token，新增完整块 1 个，补齐 122 个 token。补齐部分能维持长度，无法恢复被缺省的共享关系。
4. **恢复消息增量。** [weka_synth_buf.py L80–155](../agentx-harness/src/aiperf/dataset/loader/weka_synth_buf.py#L80-L155) 管理带角色的 segment，维护用户/助手历史和压缩时的回退，可启用工具调用形状。退化输入可能以非 user 消息结尾。默认上下文模式为 DELTAS_WITH_RESPONSES，保留合成的助手历史。使用服务端 token 数是计量选择。模板、特殊 token、重新分词与前缀标记都会影响服务器实际看到的序列，重建时的长度等式并非线上 token 数的证明。应检查 usage 差异和实际缓存命中率。
5. **区分两套缓存。** [mmap_cache.py L1](../agentx-harness/src/aiperf/dataset/mmap_cache.py#L1)、[mmap_cache_lock.py L1](../agentx-harness/src/aiperf/dataset/mmap_cache_lock.py#L1) 管理客户端重建产物的磁盘复用，减少重复准备语料的成本。服务端 KV 缓存则受预热、路由、容量和淘汰影响。前者命中不会自动使后者变热，冷启动墙钟也不能和纯 profiling 窗口混算。

## 4. 调度状态机与回放时序

| 阶段 | 状态与转移 | 易误读的行为 |
|---|---|---|
| 采样 | [trajectory_source.py L635–686](../agentx-harness/src/aiperf/timing/trajectory_source.py#L635-L686) 收集根与后代请求的时间边界 `[s,e]`，基于种子与轨迹/通道派生随机数，在 `[s+a(e−s), s+b(e−s)]` 均匀采样 t*。[trajectory_source.py L728–840](../agentx-harness/src/aiperf/timing/trajectory_source.py#L728-L840) 为各流记录下一轮和等待状态。 | 按时间采样会提高长间隙被选中的概率。采样比例 50% 不等于选中第 50% 的请求。数据集不足以填满通道时还需检查 [trajectory_source.py L183–222](../agentx-harness/src/aiperf/timing/trajectory_source.py#L183-L222) 的重复使用规则。 |
| 原始预热 | [agentic_replay.py L637–781](../agentx-harness/src/aiperf/timing/strategies/agentic_replay.py#L637-L781) 对 t* 时已活跃的流回放上一轮以恢复前缀，第一次请求尚未发生的流无须预热。[worker.py L172–215](../agentx-harness/src/aiperf/workers/worker.py#L172-L215) 使同一个标记在消息边缘的插入具有幂等性。 | 一个根带有活跃子流时可能需要多次初始预热。[callback_handler.py L267–308](../agentx-harness/src/aiperf/credit/callback_handler.py#L267-L308) 判断根请求遇到错误或取消便记录失败并可发起中止，没有要求该轮必须为最终轮。 |
| 施加缓存压力 | [agentic_replay.py L459–499](../agentx-harness/src/aiperf/timing/strategies/agentic_replay.py#L459-L499)、[agentic_replay.py L791–843](../agentx-harness/src/aiperf/timing/strategies/agentic_replay.py#L791-L843) 先完成必需预热，再额外回放每通道指定请求数，或按时长停止。期间压缩空闲延迟，输出上限 1 token。配额满后暂存下一轮。[agentic_replay.py L963–1005](../agentx-harness/src/aiperf/timing/strategies/agentic_replay.py#L963-L1005)、[agentic_replay.py L1269–1329](../agentx-harness/src/aiperf/timing/strategies/agentic_replay.py#L1269-L1329) 生成交接状态。 | 默认 10 次是**每通道额外预算**。交接会把流推进到新的位置。改变预热配额会同时改变测量起点和 KV 状态，不能只当作多等几秒。 |
| 正式测量 | [agentic_replay.py L1329–1450](../agentx-harness/src/aiperf/timing/strategies/agentic_replay.py#L1329-L1450) 对齐起始时刻，[weka_trace.py L114–160](../agentx-harness/src/aiperf/dataset/loader/weka_trace.py#L114-L160) 根据上一请求结束与下一请求开始构造等待时间。[replay_dependencies.py L69–115](../agentx-harness/src/aiperf/timing/replay_dependencies.py#L69-L115) 为每个请求寻找其他流上在它开始前已完成的最近前驱，重叠区间不建边，同起点无序，缺失时间有回退规则。 | 生产服务响应变慢，会延后后续依赖节点。回放保留部分顺序和空闲间隔，墙钟时间由被测服务参与决定，不能把结果当作固定到达率下的容量。 |
| 分叉/汇合 | [branch_orchestrator.py L3–55](../agentx-harness/src/aiperf/timing/branch_orchestrator.py#L3-L55) 管理 FORK、SPAWN、延迟汇合和按记录时间推迟的子节点发送。FORK 可粘在同一 worker 并克隆历史，SPAWN 有独立会话。[replay_dependencies.py L243–330](../agentx-harness/src/aiperf/timing/replay_dependencies.py#L243-L330) 的 barrier 维护待发与已完成状态。 | 父流可以先执行不依赖子流的轮次。共享客户端 worker 不保证两个请求被外部路由器派给同一 GPU。 |
| 空闲压缩与回收 | [agentic_replay.py L523–575](../agentx-harness/src/aiperf/timing/strategies/agentic_replay.py#L523-L575) 仅当全系统无在途请求时计算剩余 10 s 预算，提前移动待触发定时器，跳跃量单独累计。[replay_dependencies.py L295–330](../agentx-harness/src/aiperf/timing/replay_dependencies.py#L295-L330) 处理每棵树的局部空闲。[agentic_replay.py L1618–1715](../agentx-harness/src/aiperf/timing/strategies/agentic_replay.py#L1618-L1715) 在树耗尽后为通道派新轨迹。 | 同样的入口参数在不同服务上可能触发不同次数的快进和通道回收。首次采样从 t* 开始，回收时可以从第 0 轮开始，因此不同速度可能改变测量窗口内工作组成。 |

**具体例子。** 原轨迹 A 从 0 s 到 2 s，B 从 3 s 到 5 s，间隔 1 s。若 A 实际执行 5 s，在无其他门控、空闲上限未触发时，B 约在 6 s 发出。另设 C 在 1 s 开始、4 s 结束，它与 A 和 B 都重叠，跨流前驱算法不会因 C 横跨 A、B 就把 A、B 同时发出。算法保留 A→B，C 可并行。这解释了为什么相同轨迹可以在不同引擎上形成不同瞬时吞吐。

**隔离重复与保留树内共享。** [agentic_replay.py L1960–1990](../agentx-harness/src/aiperf/timing/strategies/agentic_replay.py#L1960-L1990) 用根 correlation ID 为一棵树维持一个标记，预热到 profiling 复用账本，回收时生成新标记。目的在于减少同一小语料反复播放时的跨副本缓存命中，同时保留同树共享。标记位置、模板公共前缀和服务端缓存块边界共同决定实际命中。若生产存在跨用户共享系统提示，隔离后的命中率未必代表生产。

## 5. 记录链、指标与性能实现

控制器先启动进程和通信代理，等待各服务配置完成后开始阶段。credit 是发出一轮请求的调度凭据。worker 将会话历史转换成端点载荷并经 transport 发送，记录处理进程解析内容块与 usage，再把结果交给 records manager 聚合。credit 返回驱动调度推进，统计结果另行汇合，阶段发完请求与结果全到齐是两个状态。[system_controller.py L251–353](../agentx-harness/src/aiperf/controller/system_controller.py#L251-L353)、[system_controller.py L651–877](../agentx-harness/src/aiperf/controller/system_controller.py#L651-L877)、[inference_results_wire.py L81–111](../agentx-harness/src/aiperf/zmq/inference_results_wire.py#L81-L111)、[records_manager.py L1880–1903](../agentx-harness/src/aiperf/records/records_manager.py#L1880-L1903)。

| 指标 | 本提交的定义 | 解读 |
|---|---|---|
| TTFT，request latency | 首个内容响应时间减请求开始，最后内容响应时间减请求开始。[ttft_metric.py L10–42](../agentx-harness/src/aiperf/metrics/types/ttft_metric.py#L10-L42)、[request_latency_metric.py L10–40](../agentx-harness/src/aiperf/metrics/types/request_latency_metric.py#L10-L40) | “内容”不等同 HTTP 建连或角色头。最后内容之后可能还有 usage 和结束帧。 |
| ITL | `(request_latency−TTFT)/(OSL−first_chunk_tokens)`。OSL<2 时无值，首块 token 数缺失或不一致时回退到 1。另有 full-response ITL。[inter_token_latency_metric.py L21–104](../agentx-harness/src/aiperf/metrics/types/inter_token_latency_metric.py#L21-L104) | 这是按请求得到的平均每 token 间隔，无法据此恢复单次解码停顿。例如，解码窗口 90 ms、OSL 10、首块 4 token，ITL 为 15 ms，回退口径得到 10 ms。比较流式打包策略要记录 per-chunk usage。 |
| 吞吐 | 有效请求数除以观测时长。[metric_dicts.py L217–238](../agentx-harness/src/aiperf/metrics/metric_dicts.py#L217-L238) 优先使用显式窗口边界，缺失时用最晚响应减最早请求。输出 token 吞吐另有总体和按用户口径。[request_throughput_metric.py L11–35](../agentx-harness/src/aiperf/metrics/types/request_throughput_metric.py#L11-L35)、[benchmark_duration_metric.py L14–46](../agentx-harness/src/aiperf/metrics/types/benchmark_duration_metric.py#L14-L46)、[output_token_throughput_metrics.py L1](../agentx-harness/src/aiperf/metrics/types/output_token_throughput_metrics.py#L1) | 配置的测量时长、发生请求的时间跨度、活跃时间是三种分母。尾部排空、空闲和预热可使它们不同。 |
| 客户端等待 | `credit_to_start = start−issued`，`effective_latency = end−issued`。缺少时间戳会跳过。[derived_latency.py L92–153](../agentx-harness/src/aiperf/metrics/derived_latency.py#L92-L153) | 如果有效延迟恶化且发出 credit 到真正开始的间隔变大，应先排查客户端排队。该指标仍无法涵盖 credit 发出前的所有调度等待。 |
| 缓存 | [theoretical_prefix_cache.py L23–40](../agentx-harness/src/aiperf/metrics/theoretical_prefix_cache.py#L23-L40)、[theoretical_prefix_cache.py L107–129](../agentx-harness/src/aiperf/metrics/theoretical_prefix_cache.py#L107-L129) 将预计算的理想命中块和总块按阶段累加。[usage_cache_metrics.py L1](../agentx-harness/src/aiperf/metrics/types/usage_cache_metrics.py#L1) 消费服务器 usage。 | 理想值基于无限缓存假设。实际值还受路由、容量和计数单位影响。比较前先核对块与 token 的分母和缺失值。 |
| 时间切片与分位数 | [metrics/accumulator.py L410–443](../agentx-harness/src/aiperf/metrics/accumulator.py#L410-L443) 先选列/数组，再求派生值，区分全局和切片，部分指标另有纳入失败的调整口径。[accumulator_sweeps.py L95–173](../agentx-harness/src/aiperf/metrics/accumulator_sweeps.py#L95-L173) 生成并发与吞吐曲线。 | 不能平均每秒的 p99 以代表全程 p99。优先保留逐请求记录、每秒样本数及阶段边界，汇报成功样本尾延迟和错误率。 |

**两种时间加权口径。** [SweepLineCurves](../agentx-harness/src/aiperf/analysis/sweepline.py#L162-L195) 将时间拆成事件间的区段。设第 i 段解码速率为 rᵢ、时长为 Δtᵢ，effective 在整个观察窗口内计算 ΣrᵢΔtᵢ/ΣΔtᵢ，active 限定解码并发大于 0 的区段。假设 10 秒中仅 2 秒有解码且速率为 100 token/s，effective 为 20 token/s，active 为 100 token/s。前者适合负载组合下的容量估计，后者刻画活跃时强度。两者都需要与逐请求 effective_latency 区分。详见[指标口径说明](../agentx-harness/docs/reference/effective-vs-active-metrics.md#L45-L65)。

**发生器也可能成为瓶颈。** 当前 HEAD 的具体改动可以在源码定位。[trajectory_source.py L439–479](../agentx-harness/src/aiperf/timing/trajectory_source.py#L439-L479) 缓存各通道预热计数，避免在每次返回时重复扫描所有通道。[branch_orchestrator.py L246–295](../agentx-harness/src/aiperf/timing/branch_orchestrator.py#L246-L295) 维护父节点的子任务计数索引。[worker.py L383–423](../agentx-harness/src/aiperf/workers/worker.py#L383-L423)、[worker.py L1687–1712](../agentx-harness/src/aiperf/workers/worker.py#L1687-L1712) 按 worker 缓存解码后的会话并克隆可变部分，[string_dedup.py L1](../agentx-harness/src/aiperf/dataset/string_dedup.py#L1) 折叠重复字符串。[inference_results_wire.py L142–201](../agentx-harness/src/aiperf/zmq/inference_results_wire.py#L142-L201) 将 worker 到 record processor 的响应通道编码为带类型的 MessagePack。节省 CPU/内存的同时增加状态一致性、克隆隔离和序列化往返正确性的要求。提交说明给出的 50,000 通道性能数是作者在特定环境的测量，本机未复核，不能直接套用于普通服务器。即使有这些优化，[replay_dependencies.py L94–115](../agentx-harness/src/aiperf/timing/replay_dependencies.py#L94-L115) 在构造跨流前驱时对每个目标检查其他流的候选区间，多流极端情况下比较次数可达二次量级，这是数据准备阶段的成本。

## 6. 有效性与反例

| 检查点 | 判定规则 | 能漏掉什么 |
|---|---|---|
| 配置 | 场景验证后生成 outcome，单次 JSON 在 scenario 和 outcome 均存在时写元数据。[metrics_json_exporter.py L144–160](../agentx-harness/src/aiperf/exporters/metrics_json_exporter.py#L144-L160) | 字段缺失表示此处未提供判定，不能默认通过。日期别名无法证明下载内容完全一致。 |
| 运行中失败 | [records_manager.py L730–761](../agentx-harness/src/aiperf/records/records_manager.py#L730-L761) 只在 profiling 达到最小样本数之后检查 `错误记录数/全部记录数 > 阈值` 并取消，agentx 默认 10%。 | 小样本、低于阈值的普通错误均可能存在。严格相等不会触发。MVP 和 YAML 需要看实际解析配置。 |
| 上下文溢出 | [metrics_json_exporter.py L162–190](../agentx-harness/src/aiperf/exporters/metrics_json_exporter.py#L162-L190) 分母为成功数 + 错误数 + 跳过路径溢出数，分子含两条路径的溢出。[aggregate_base_exporter.py L122–149](../agentx-harness/src/aiperf/exporters/aggregate/aggregate_base_exporter.py#L122-L149) 仅在分母为正且比率严格大于阈值时判无效。默认 0.01，[common/environment.py L145–166](../agentx-harness/src/aiperf/common/environment.py#L145-L166)。 | 错误文本分类受后端措辞影响。例如，100 次中 1 次被识别为溢出，该项通过。2 次则失败。普通错误可增大分母，与溢出率应分别报告。 |
| 测量尾部 | [metrics/accumulator.py L360–403](../agentx-harness/src/aiperf/metrics/accumulator.py#L360-L403) 对 TTFT 取最后一个有限首内容时间，对 ITL 取具备 ITL 的记录的最后结束时间。分别计算 `clip((t_last−phase_start)/configured_duration,0,1)`，无样本为 0。[records_manager.py L1903–1970](../agentx-harness/src/aiperf/records/records_manager.py#L1903-L1970) 按阶段验证，取消或低于最短时长等有跳过逻辑。 | 3,600 s 窗口的 95% 是 3,420 s。即使中间空了 30 分钟，只要两类最后观测都在 3,420 s 后，该项仍可能通过。它检验尾端延伸，不衡量每秒密度或统计精度。 |
| 导出 | [records_manager.py L2297–2310](../agentx-harness/src/aiperf/records/records_manager.py#L2297-L2310) 传播覆盖不足原因，[aggregate_base_exporter.py L122–149](../agentx-harness/src/aiperf/exporters/aggregate/aggregate_base_exporter.py#L122-L149) 合并静态结果、取消、溢出与运行时无效原因。聚合路径见 [aggregate_confidence_json_exporter.py L78–119](../agentx-harness/src/aiperf/exporters/aggregate/aggregate_confidence_json_exporter.py#L78-L119)、[cli_runner/_aggregate.py L131–200](../agentx-harness/src/aiperf/cli_runner/_aggregate.py#L131-L200)。 | 只看输出目录存在、进程退出或总吞吐会丢失判定语义。逐次查看原因，再看重复运行的汇总。 |

**建议的最小可比条件。** 同一语料 revision、过滤规则和条目数，同一 tokenizer 与模板，同一场景、种子、通道数、预热、时长、空闲上限、亲和性和 token 计数方式。固定模型权重、精度、服务版本、并行方式、KV 容量和 GPU 拓扑。对每个配置独立重复，记录原始样本、失败分布、逐秒请求数与负载机资源。优先比较满足同一尾延迟约束下的吞吐。单一峰值不足以判断生产成本。

## 7. 通用 AIPerf 全模块设计导航

统计范围是 `src/aiperf` 下的全部 28 个一级子包，以及包内顶层入口文件和 `src/agentx_cli.py`。`src` 总计 801 个 Python 文件。表中按职责聚合，每一行给出进入实现的起点。用[可检索的全仓目录](index/index.html)或[逐文件 JSONL](index/agentx-harness.jsonl)可定位其余类、函数及资产。全量索引与模块级阅读、关键路径精读共同构成本报告，未对每行代码作正确性审计。

| 子包 | 分工和主要实现 | 阅读时的界限 |
|---|---|---|
| 顶层、cli_commands、cli_runner | [src/aiperf/cli.py L1](../agentx-harness/src/aiperf/cli.py#L1) 注册 profile、chat、analyze、plot、配置与插件等命令。[cli_runner/_strategy.py L1](../agentx-harness/src/aiperf/cli_runner/_strategy.py#L1) 选择执行策略，[_single_run.py L33](../agentx-harness/src/aiperf/cli_runner/_single_run.py#L33) 和 [_multi_run.py L1](../agentx-harness/src/aiperf/cli_runner/_multi_run.py#L1) 分离单次与重复运行，另有预检和后处理。 | CLI 参数被进一步转换为计划，输出中的解析值优先。 |
| common、config、plugin | [config/resolution/plan.py L74](../agentx-harness/src/aiperf/config/resolution/plan.py#L74)、[config/resolution/plan.py L304](../agentx-harness/src/aiperf/config/resolution/plan.py#L304)、[config/resolution/plan.py L403](../agentx-harness/src/aiperf/config/resolution/plan.py#L403) 将跨运行计划、解析结果与单次执行分开。common 提供服务/消息/数据模型、环境设置、生命周期和计时。[plugin/plugins.py L69](../agentx-harness/src/aiperf/plugin/plugins.py#L69)、[plugin/plugins.py L245](../agentx-harness/src/aiperf/plugin/plugins.py#L245) 通过类别和名称注册，按需加载类，声明见 [plugin/plugins.yaml L1](../agentx-harness/src/aiperf/plugin/plugins.yaml#L1)。 | 静态 import 不足以确定执行了哪些插件。修改 loader、endpoint 或指标时看注册表以及解析后的具体类。 |
| controller、api、zmq | [system_controller.py L369–451](../agentx-harness/src/aiperf/controller/system_controller.py#L369-L451) 管理注册与心跳。服务管理可选多进程或 Kubernetes，[api/api_service.py L1](../agentx-harness/src/aiperf/api/api_service.py#L1) 提供 FastAPI 入口，[zmq_comms.py L1](../agentx-harness/src/aiperf/zmq/zmq_comms.py#L1) 管理通信客户端，含发布订阅、推拉、路由请求和流式通道。 | 控制消息和大载荷数据的生命周期不同，发完请求不能替代所有进程的结果汇合。 |
| dataset | [dataset_manager.py L1](../agentx-harness/src/aiperf/dataset/dataset_manager.py#L1) 编排加载、组合、生成、采样与 mmap。另有 [dataset/agentic_code_gen/session_synthesizer.py L33](../agentx-harness/src/aiperf/dataset/agentic_code_gen/session_synthesizer.py#L33) 的合成会话生成器、分布与前缀模型、缓存模拟和报告。多模态生成、其他公共/文件加载器与 Weka 并列。 | 分析 Weka 回放时避免把独立生成器的假设当作采集数据规律。 |
| timing、credit | [timing/manager.py L1](../agentx-harness/src/aiperf/timing/manager.py#L1)、[credit/issuer.py L1](../agentx-harness/src/aiperf/credit/issuer.py#L1) 组合阶段、到达策略、停止条件、并发许可、路由与回调。除 agentic_replay 还支持速率序列、自适应和固定计划。 | AgentX 的场景规则会排除部分通用配置。 |
| workers、endpoints、transports | [session_manager.py L1](../agentx-harness/src/aiperf/workers/session_manager.py#L1) 保持多轮历史，[workers/inference_client.py L1](../agentx-harness/src/aiperf/workers/inference_client.py#L1) 执行推理调用，[openai_chat.py L1](../agentx-harness/src/aiperf/endpoints/openai_chat.py#L1) 和其他 endpoint 处理聊天、嵌入、排序、图像、音视频等协议，[aiohttp_transport.py L1](../agentx-harness/src/aiperf/transports/aiohttp_transport.py#L1) 处理 HTTP 和流式响应。 | 端点格式、结束事件和 token usage 不统一，相同标签未必有同等可观测性。 |
| records、post_processors、metrics、exporters | [record_processor_service.py L52](../agentx-harness/src/aiperf/records/record_processor_service.py#L52) 分流原始响应，[metric_record_processor.py L1](../agentx-harness/src/aiperf/post_processors/metric_record_processor.py#L1) 产出逐记录指标，[column_store.py L59](../agentx-harness/src/aiperf/metrics/column_store.py#L59) 维护数值与变长数据列，[exporter_manager.py L1](../agentx-harness/src/aiperf/exporters/exporter_manager.py#L1) 管理控制台、JSON、CSV 与可选外部导出。 | 记录、阶段、运行和多次聚合为不同粒度。保留阶段窗口与失败样本。 |
| gpu_telemetry、server_metrics、network_latency、spec_decode | [gpu_telemetry/manager.py L1](../agentx-harness/src/aiperf/gpu_telemetry/manager.py#L1) 管理 DCGM、pynvml 与 AMD SMI 路径。[server_metrics/storage.py L1](../agentx-harness/src/aiperf/server_metrics/storage.py#L1) 保存服务端层次时间序列并支持直方图与分位数处理。[network_latency/probe.py L1](../agentx-harness/src/aiperf/network_latency/probe.py#L1) 探测网络延迟。[spec_decode/vllm_adapter.py L1](../agentx-harness/src/aiperf/spec_decode/vllm_adapter.py#L1)、[spec_decode/trtllm_adapter.py L1](../agentx-harness/src/aiperf/spec_decode/trtllm_adapter.py#L1) 适配推测解码指标。 | 遥测要求服务器暴露指标或驱动可用。AgentX 默认关闭 GPU 遥测，缺失值不能当作零功耗或零缓存命中。 |
| accuracy | [accuracy_record_processor.py L28](../agentx-harness/src/aiperf/accuracy/accuracy_record_processor.py#L28) 将输出、数据标签和 grader 对接，包含选择题、精确匹配、数学等评分及单独导出。 | 性能轨迹通常没有对应标准答案，准确率需要独立数据与评分器。 |
| orchestrator、search_recipes | [orchestrator/orchestrator.py L282–343](../agentx-harness/src/aiperf/orchestrator/orchestrator.py#L282-L343) 执行单元、重复和搜索，包含收敛判断、置信区间聚合、单调/贝叶斯/Optuna 规划。[_max_goodput_under_slo.py L1](../agentx-harness/src/aiperf/search_recipes/_max_goodput_under_slo.py#L1)、[_pareto_sweep.py L1](../agentx-harness/src/aiperf/search_recipes/_pareto_sweep.py#L1) 把优化目标写成可复用配方。 | 搜索使用同一组数据选最优点，最终候选应在独立重复运行中确认，避免选择偏差。 |
| analysis、plot、ui | [analysis/sweepline.py L1](../agentx-harness/src/aiperf/analysis/sweepline.py#L1) 将请求时段转为时间曲线，[analysis/swim_lane.py L1](../agentx-harness/src/aiperf/analysis/swim_lane.py#L1) 展示并行会话，另有消息查看和 KV 估计。[plot_controller.py L1](../agentx-harness/src/aiperf/plot/plot_controller.py#L1) 管理图形和仪表板，[ui/base_ui.py L1](../agentx-harness/src/aiperf/ui/base_ui.py#L1) 支持运行中显示。 | 图中插值、聚合窗口、是否包含空闲都会改变直观印象。原始记录始终是复算依据。 |

**代码以外的工程资产。** `tests` 区分单元、组件集成、端到端集成、ZMQ、模拟服务和夹具。[.github/workflows/run-unit-tests.yml L8–38](../agentx-harness/.github/workflows/run-unit-tests.yml#L8-L38) 配置 Linux、macOS、Windows、Windows ARM 与 Python 3.11/3.12/3.13 的矩阵，触发条件列出 main、特定 PR 分支与 release 分支，而本次实际分支为 master。不能凭文件存在认定本提交已通过矩阵。[.github/workflows/publish-pypi.yml L1](../agentx-harness/.github/workflows/publish-pypi.yml#L1) 对应发布流程，[smoke_agentx_package.py L1](../agentx-harness/tools/smoke_agentx_package.py#L1) 校验包。tools 另含 schema、插件、文档和依赖归属生成器，Dockerfile、Makefile、dev 与 devcontainer 用于构建和开发，fern 与 docs 用于文档站，notebooks 中的 TCO 计算器属于成本建模资产。文档示例可能落后于源码，尤其是默认时长、发布版本与头部设置。

## 8. 本机验证与未覆盖事项

验证时间 2026-12-05，北京时间。平台为 macOS arm64，CPython 3.11.15。单测环境使用源码发行元数据 `aiperf 0.13.0`、pytest 9.2.0、datasets 5.2.0、transformers 5.24.1。依赖通过包索引安装至临时虚拟环境，单测启用 Hugging Face 离线模式。两个 mock 目录单独映射进导入路径，避免把 `tests/zmq` 错当作 pyzmq。源码树没有补丁。

| 本次检查 | 观察结果 |
|---|---|
| 第一批 71 个文件 | 主要覆盖 Weka 模型、分支识别、串并行重建、重放依赖、预热/交接、轨迹采样、标记、消息编解码、参数和 ITL。1,086 通过，1 失败，7 跳过，1 预期失败，182.63 s。 |
| 失败项单独复跑 | [全局空闲计时测试 L2647–2685](../agentx-harness/tests/unit/timing/strategies/test_agentic_replay.py#L2647-L2685) 预期唤醒耗时 50±30 ms，首轮为 116.47 ms，独立复跑通过。它使用实际单调时钟与异步调度，机器负载是可能原因，单次复跑不足以证明根因或稳定性。 |
| 第二批 3 个文件 | 记录管理、指标累积和提交字段，113 通过，11.18 s。重点包括[溢出率分母与边界](../agentx-harness/tests/unit/exporters/test_submission_valid_field.py#L109)、[尾部覆盖失败及临界值](../agentx-harness/tests/unit/records/test_records_manager_process_results.py#L284-L345)。 |
| 样本范围 | 74 个不同测试文件，合计 1,208 个用例，首次运行 **1,199 通过、1 失败、7 跳过、1 预期失败**。逐项复查跳过原因，6 项缺少外部轨迹语料，1 项因 schema 已强制要求块大小而显式跳过。预期失败来自 [max_osl=0 的旧行为](../agentx-harness/tests/unit/dataset/loader/test_weka_trace_filters_adversarial.py#L204-L222)，当前模型要求下限为 1。未运行整仓全部单测或完整集成矩阵。 |
| 发行包构建 | 在临时目录调用 `prepare_source` 生成 1.0.14 的打包源树，`uv build --no-build-isolation --offline` 成功生成 sdist 与 wheel，再在独立环境安装该 wheel。`agentx --version` 输出 1.0.14。此次 wheel SHA-256 为 `43707f5377ef8095d9afec60aab1ecc8782aa878d022e528332a0b793d56ceaf`。 |
| 发行包端到端 | [官方冒烟脚本](../agentx-harness/tools/smoke_agentx_package.py#L225-L255) 创建私有临时目录、本地 tokenizer、合成轨迹和环回 HTTP/SSE 服务。首次默认 30 s 注册超时。预编译包、允许字节码缓存并将注册超时放宽到 120 s 后通过，未单独隔离每项调整的影响。实测 4 次 HTTP、1 条预热记录、3 条 profiling 记录、0 个请求错误。导出 `metadata.scenario=agentx`、`metadata.submission_valid=false`、`submission_invalid_reasons=["unsafe_override"]`，符合 3 秒本地轨迹调试的预期。 |

[验证结果摘录](index/agentx-verification.json)包括两批单测、失败项与跳过原因、包版本、模拟请求阶段和提交元数据。[复跑脚本](tools/verify_agentx.sh)包含[74 个测试文件清单](tools/agentx-tests.txt)、[单测依赖版本](tools/agentx-environment.txt)与[发行包测试依赖版本](tools/agentx-release-environment.txt)。在研究目录执行 `bash reports/tools/verify_agentx.sh`，需要 uv、Python 3.11 和安装依赖的网络或包缓存。脚本保留临时输出路径。本次实际分批执行了相应命令，汇编后的脚本已做 shell 语法检查。

**验证上限。** 未下载完整 HF 轨迹语料或真实模型权重，未用真实推理引擎、GPU、生产路由或 50,000 通道做性能复测。3 秒冒烟验证从打包命令到本地载荷和导出文件的链路，无法验证 900 s 以上的尾部覆盖要求、生产缓存命中或硬件性能。测试的网络服务仅限本机模拟端点。若进行硬件对比，建议第一步先用一小组已知长度的真实轨迹核对服务器 usage 和会话树，第二步跑完整时长并画出吞吐、等待与失败的时间曲线，最后再改变并行方式和缓存配置。各步都保留解析后的配置、版本和原始记录。
