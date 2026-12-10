# InferenceX 源码研究报告

研究日期 2026-12-05（北京时间）　|　[上游快照 86b4838](https://github.com/SemiAnalysisAI/InferenceX/tree/86b4838bee9107d22b839914aee3bf01a3b823d7)　|　提交时间 2026-12-05 17:20:41（北京时间）

## 一、核心结论

1. **【已证实事实】本仓最关键的设计是把一次性能实验表示为可追踪的数据。** 主配置描述候选部署，矩阵生成器选择要测的点，配方落实到具体引擎参数，运行器输出原始请求、窗口和作业事件，合并流程把证据交给 InferenceX-app。离线展开两份主配置、包含三类场景并关闭质量评测，得到 **1,547 行部署任务**，其中固定序列 389、AgentX 1,095、视频 63，跨 11 个 model-prefix、12 种 framework 标识、18 个 runner 标签。它们是计划，不能据此声称实测覆盖率。按并发列表展开后为 **1,695 个计划测量点**。
2. **【已证实事实】固定序列、AgentX 和视频的指标含义不同。** 固定序列发送随机文本，强制持续生成，测受控负载下的时延与吞吐。AgentX 按多轮轨迹驱动外部服务，结果依赖缓存、会话路由和实际输出长度。视频测固定生成计划并检查媒体。跨图比较前需要核对负载、计时起止、百分位、设备分母、功耗来源和质量证据。
3. **【已证实事实】这是多项目仓库。** CollectiveX 研究通信，OperatorX 研究推理层，UBenchX 研究设备原语，power_model 建模设施功耗。各项目有独立的输入、统计单位和验证方法。根许可为 Apache-2.0，power_model 声明 GPL-3.0-only。两个 gitlink 指向外部项目。
4. **【推测性观点，高置信度】工程价值最高的用途是追溯曲线和缩小瓶颈范围。** 一条前沿只能回答已测配置中谁领先。先定位同口径的端到端点，再用算子与通信实验解释变化，最后在目标集群进行重复实验，才能把结论用于容量规划。本文没有在本机重跑 GPU 性能数据。

## 二、研究范围与模块地图

统计口径为该提交 `git ls-tree -r` 下的 **1,617 个路径**，包括文档、数据、符号链接和两个子模块引用。[逐文件索引](index/InferenceX.jsonl)随研究目录提供。本文按组件追踪调用关系与数据定义，对重复配方、历史结果、图片和测试夹具按族归纳。第三方子模块按本仓所用接口讨论。除明确标为推测和建议的段落，下文实现描述均属【已证实事实】，置信度指对当前源码行为的判断。仓库里的代理提示词与操作手册只作为研究材料。

| 路径 | 跟踪路径数 | 回答的问题与主要产物 |
|---|---:|---|
| inferencex-e2e | 699 | 从主配置、变更日志到作业、请求、评测、功耗及可发布 JSON。含 329 项 benchmarks、334 项 infx、10 项 configs |
| collectivex | 60 | 专家并行通信与缓存块传输，产出延时、带宽和覆盖清单 |
| operatorx | 94 | GEMM、MoE、注意力层的性能与实现选择，输出分片结果 |
| ubenchX | 369 | GPU/Trainium 微基准、原始结果、图像和实验脚本 |
| power_model | 80 | 从 GPU 等遥测推算每 GPU 的设施用电，可输出部件明细 |
| video-generation | 38 | 冻结的视频工作负载、媒体检查、参考输出和质量对照 |
| experimental | 200 | 特定假设的实验与历史数据，包括按输出位置研究解码 SLO |
| pretraining、shared | 1、2 | 前者只有 torchtitan gitlink，后者只有双语说明 |
| .github、.agents、.claude、根文件 | 45、8、13、8 | 工作流、公共 action、审查材料、贡献和许可说明 |

### 主调用链

```mermaid
flowchart TD
    A["主配置 + runner 清单 + perf-changelog"] --> B["matrix 选点和配方指纹"]
    B --> C["GitHub 工作流分组"]
    C --> D["launch 按集群选驱动"]
    D --> E["srt-slurm 或脚本启动服务"]
    E --> F["固定序列客户端"]
    E --> G["外部 agentx profile"]
    E --> H["视频客户端"]
    E --> Q["独立质量评测"]
    F --> J["results 归一化并关联测量窗口"]
    G --> J
    H --> J
    Q --> K["作业产物、评审和复用"]
    J --> K
    K --> L["InferenceX-app 摄取与回调"]
```

## 三、端到端系统的实现

### 3.1 配置如何变成实验

- **输入和规划。** [configs/nvidia-master.yaml](../InferenceX/inferencex-e2e/configs/nvidia-master.yaml)、[configs/amd-master.yaml](../InferenceX/inferencex-e2e/configs/amd-master.yaml) 声明模型、精度、镜像、框架、拓扑和扫描参数。[configs/runners.yaml](../InferenceX/inferencex-e2e/configs/runners.yaml) 声明实际集群。[matrix/generate.py L179–334](../InferenceX/inferencex-e2e/infx/matrix/generate.py#L179-L334) 单独计算用于调度的节点资源，检查 fabric 引用并处理预填充（prefill）与解码（decode）worker 的并行默认值。调度节点数可能含辅助节点，不能直接用作模型吞吐分母。
- **展开和抽样。** [matrix/generate.py L785–1050](../InferenceX/inferencex-e2e/infx/matrix/generate.py#L785-L1050) 分开生成固定序列、AgentX 和视频行。固定序列可从并发区间或显式列表取点，范围约束会裁剪或压到上限。[matrix/generate.py L425–665](../InferenceX/inferencex-e2e/infx/matrix/generate.py#L425-L665) 按 app 侧评测身份去重，再选代表部署做 eval。默认测评覆盖与吞吐扫描并不一一对应。[matrix/generate.py L1475–1553](../InferenceX/inferencex-e2e/infx/matrix/generate.py#L1475-L1553) 区分全部、子集、无评测与 smoke 模式，绑定失败时普通行可以带警告继续生成，视频会抛错。**矩阵生成成功不能替代配方可运行性验证。**
- **增量与身份。** [matrix/plan.py L187–299](../InferenceX/inferencex-e2e/infx/matrix/plan.py#L187-L299) 校验追加并发点时的曲线范围，[matrix/changed.py L129–205](../InferenceX/inferencex-e2e/infx/matrix/changed.py#L129-L205) 比较基准版本与当前版本的点。[matrix/fingerprint.py L16–82](../InferenceX/inferencex-e2e/infx/matrix/fingerprint.py#L16-L82) 对规范化 JSON 取 SHA-256，包含行及绑定后的配方，排除并发、实验名、导出器端口等指定字段。此指纹有意允许同一配方多个并发共享。**标识实验实例还需要并发、提交、run 和 attempt**。镜像标签、上游模型权重和数据集可能独立变化，配方指纹无法覆盖远端内容漂移。
- **配方编译。** [srt_slurm/generate.py L51–140](../InferenceX/inferencex-e2e/infx/srt_slurm/generate.py#L51-L140) 将点转换为环境变量，[srt_slurm/generate.py L149–286](../InferenceX/inferencex-e2e/infx/srt_slurm/generate.py#L149-L286) 绑定集群位置、变体并校验推测解码设置。[srt_slurm/variants.py](../InferenceX/inferencex-e2e/infx/srt_slurm/variants.py)、[srt_slurm/workload.py](../InferenceX/inferencex-e2e/infx/srt_slurm/workload.py)、[srt_slurm/memory.py](../InferenceX/inferencex-e2e/infx/srt_slurm/memory.py) 处理变体、负载与内存设置。[configs/srt-recipes/agentic.yaml](../InferenceX/inferencex-e2e/configs/srt-recipes/agentic.yaml) 等公共模板与每模型单机/多机 YAML 共同决定有效参数。复现时应保留渲染后的配方，单看主配置会漏掉模板和集群覆盖项。

### 3.2 从计划到集群进程

[launch/request.py L62–200](../InferenceX/inferencex-e2e/infx/launch/request.py#L62-L200) 将工作流环境解析为 Pydantic 请求，区分单机、多机、视频和脚本请求。[launch/policy.py L52–99](../InferenceX/inferencex-e2e/infx/launch/policy.py#L52-L99) 的选择有明确优先级。视频仅可单机且排除 agentic，多机优先匹配指定集群的 native 路径，其余走 multi。部分单机任务需 batch 包装，通过重入标识避免重复封装。随后处理脚本覆盖，最后落到 srt-single。比如 `b300-dsxe` 上指定 DeepSeek-V4.1 Flash、SGLang、agentic、单机的组合有专门策略。相同 SKU 并不保证走同一启动路径。

| 层 | 关键实现 | 故障边界 |
|---|---|---|
| 集群与资源 | [clusters/slurm.py](../InferenceX/inferencex-e2e/infx/clusters/slurm.py)、[launch/resources.py](../InferenceX/inferencex-e2e/infx/launch/resources.py)、[launch/backends/slurm/cli.py](../InferenceX/inferencex-e2e/infx/launch/backends/slurm/cli.py) | 资源描述、提交与作业状态依赖集群安装和分区 |
| 镜像与驱动 | [launch/backends/slurm/squash.py](../InferenceX/inferencex-e2e/infx/launch/backends/slurm/squash.py)、[launch/drivers/srt/submit.py](../InferenceX/inferencex-e2e/infx/launch/drivers/srt/submit.py)、[launch/drivers/script.py](../InferenceX/inferencex-e2e/infx/launch/drivers/script.py) | 镜像转换、配方和挂载可在请求发送前失败 |
| 生命周期 | [launch/__main__.py L1–40](../InferenceX/inferencex-e2e/infx/launch/__main__.py#L1-L40)、[launch/lifecycle.py L15–129](../InferenceX/inferencex-e2e/infx/launch/lifecycle.py#L15-L129)、[launch/event.py](../InferenceX/inferencex-e2e/infx/launch/event.py) | 记录退出码与 job_event.json，处理 SIGINT/SIGTERM/SIGHUP，信号退出约定为 128+信号编号 |
| 收集与清理 | [launch/drivers/srt/collect.py](../InferenceX/inferencex-e2e/infx/launch/drivers/srt/collect.py)、[launch/artifacts.py](../InferenceX/inferencex-e2e/infx/launch/artifacts.py)、[results/collect_events.py](../InferenceX/inferencex-e2e/infx/results/collect_events.py) | 留存调度/运行证据。排障要区分未分配资源、服务未就绪、客户端失败与产物收集失败 |

[.gitmodules](../InferenceX/.gitmodules) 固定外部 srt-slurm 源码所在路径，当前 gitlink 为 `26d75be98faec44ada73833ea96d5c49e67996b9`。[launch/drivers/srt/checkout.py](../InferenceX/inferencex-e2e/infx/launch/drivers/srt/checkout.py) 与 [launch/drivers/srt/config.py](../InferenceX/inferencex-e2e/infx/launch/drivers/srt/config.py) 处理实际运行时选择。根包 [pyproject.toml L1–40](../InferenceX/inferencex-e2e/pyproject.toml#L1-L40) 需要 Python ≥3.12，基础依赖很少，配方、工作流和结果工具按 extra 分组。下载源代码足够做规划和静态研究，正式作业还依赖 Slurm、容器、模型、存储以及站点环境。

### 3.3 固定序列的负载和指标口径

[bench/fixed_seq.py L34–61](../InferenceX/inferencex-e2e/infx/bench/fixed_seq.py#L34-L61) 构造随机负载，发送速率 `inf`，忽略 EOS，预热请求数为并发 C 的 2 倍。单机和多机标准路径各发送 10C 个测量请求。多机先查 `/v1/models`，遍历并发列表，并为每点记录结果及可选功率窗口，首个失败即停止后续点，见 [bench/fixed_seq.py L81–166](../InferenceX/inferencex-e2e/infx/bench/fixed_seq.py#L81-L166)。例如 C=8 对应 16 次预热、80 次正式请求，这是代码推导的请求数量。

[bench_serving/benchmark_serving.py L379–469](../InferenceX/inferencex-e2e/infx/bench_serving/benchmark_serving.py#L379-L469) 支持有限速率时用 Gamma 分布模拟到达，形状参数为 1 时是泊松到达过程。标准固定序列使用无限速率，[bench_serving/benchmark_serving.py L610–658](../InferenceX/inferencex-e2e/infx/bench_serving/benchmark_serving.py#L610-L658) 用信号量限制在途数，整体计时从创建任务前开始，到全部任务完成结束。[bench_serving/backend_request_func.py L226–420](../InferenceX/inferencex-e2e/infx/bench_serving/backend_request_func.py#L226-L420) 在实际进入请求函数后测流式响应，因此客户端等待信号量的时间计入整体吞吐的时间窗，单请求延时从发起网络请求处起算。该差别在模拟用户排队时很重要。

| 指标 | 源码计算方式 | 解读限制 |
|---|---|---|
| TTFT、E2EL | 每个成功请求的首响应和端到端时延 | 流式适配器对首块内容的判断须和服务端对齐 |
| TPOT | 输出数 N>1 时为 (E2EL−TTFT)/(N−1)，每请求一个值 | N≤1 不进入 TPOT 分布，goodput 检查中给 TPOT 置零 |
| ITL | 合并成功请求记录的流式间隔 | 每段一个样本，长响应权重高，打包多个 token 的块会影响解释 |
| 吞吐与 goodput | 成功请求数或其 token 总量除以墙钟时间。goodput 只计同时满足已选 TTFT、TPOT、E2EL 阈值的成功请求 | 缺 usage 时重分词估算输出长度。无阈值时 goodput 无法用于生产 SLO 判断 |
| 交互速度 | 由对应 TPOT 毫秒统计量取 1000/TPOT。发布时延由毫秒转秒 | “p90 交互速度”是 p90 延时的倒数，不能当作速度分布的 p90。离散分位数与取倒数顺序有关 |
| 每 GPU 吞吐 | 单机按 GPU_COUNT。多机总吞吐除全部 GPU，输入吞吐除 prefill GPU，输出吞吐优先除 decode GPU，聚合模式回退至全部 GPU | 三项的分母可不同，直接相加不等于每 GPU 总吞吐 |

计数与分位数见 [bench_serving/benchmark_serving.py L405–515](../InferenceX/inferencex-e2e/infx/bench_serving/benchmark_serving.py#L405-L515)，结果转换见 [results/fixed_sequence.py L45–209](../InferenceX/inferencex-e2e/infx/results/fixed_sequence.py#L45-L209)。[bench_serving/benchmark_outcome.py L7–37](../InferenceX/inferencex-e2e/infx/bench_serving/benchmark_outcome.py#L7-L37) 规定失败率 **超过** 5% 才失败，恰好 5% 通过，结果处理重新核对计数。**【推测性观点，高置信度】通过状态可与非零失败共存，且延时统计排除了失败请求。** 对可用性敏感的比较应单报失败率和有效样本数，避免把幸存请求的低延时解读为更优服务。

### 3.4 AgentX 如何接入外部回放器

**安装与接口。** [bench/agentic/requirements.txt](../InferenceX/inferencex-e2e/infx/bench/agentic/requirements.txt) 锁定 `agentx-harness==1.0.14`，同时要求 `datasets>=4.7.0`。[bench/agentic/venv.py L1–55](../InferenceX/inferencex-e2e/infx/bench/agentic/venv.py#L1-L55) 为每个作业建立 Python 3.11 隔离运行时，主工具链使用 Python 3.12。[bench/agentic/run.py L113–155](../InferenceX/inferencex-e2e/infx/bench/agentic/run.py#L113-L155) 调用该环境的 `agentx profile`，交换 CLI 参数和文件。把三个仓库克隆到相邻目录不会自动把本地 harness 修改注入该环境。要验证补丁，需明确所安装 wheel 的版本和构建来源。

**轨迹与路由。** [bench/agentic/traces.py](../InferenceX/inferencex-e2e/infx/bench/agentic/traces.py) 按模型前缀选择 Weka 轨迹集，`dsr1`、`qwen3.5`、`qwen3.8next` 默认选 256k 截断版，其余选未截断版，也允许显式选择合法 loader。[bench/agentic/replay.py L23–103](../InferenceX/inferencex-e2e/infx/bench/agentic/replay.py#L23-L103) 解析时长、tokenizer、服务模型名、上下文上限与会话路由，低于 900 秒标记为覆盖标准时长，fast 模式设 1,200 秒和每路一次预热。[bench/agentic/replay.py L106–168](../InferenceX/inferencex-e2e/infx/bench/agentic/replay.py#L106-L168) 解析前端与 worker 指标地址。多轮上下文可能复用 KV，路由落点决定命中机会。比较两次测试需绑定同一数据集版本、会话并发、路由、截断策略、预热和停止策略。

**评分与失败顺序。** [bench/agentic/run.py L167–186](../InferenceX/inferencex-e2e/infx/bench/agentic/run.py#L167-L186) 先尝试聚合、功耗审计、分布分析、校验，再按回放、聚合、校验、功耗的顺序返回首个非零状态，分布分析的退出码未进入这个序列。[results/agentic/validate_agentic_result.py L48–83](../InferenceX/inferencex-e2e/infx/results/agentic/validate_agentic_result.py#L48-L83) 检查聚合文件、成功数和完成数，缺完成数则从成功加错误推导。调用点传 0.10 阈值，超过才失败。它与固定序列的 0.05 属于两套策略。故障后仍有 JSON 是保留证据的设计，判断是否可发布还需读取状态。

**统计与可观测性。** [results/agentic/request_metrics.py L71–145](../InferenceX/inferencex-e2e/infx/results/agentic/request_metrics.py#L71-L145) 对请求级 ITL、完整响应 ITL 分别汇总，均值和分位数对应的交互速度取该时延统计的倒数，标准差则对每条记录的倒数求总体标准差。端到端归一化速度对每请求先算 E2EL/OSL，再取分布与倒数，排除非有限值与非正长度。[results/agentic/request_metrics.py L284–360](../InferenceX/inferencex-e2e/infx/results/agentic/request_metrics.py#L284-L360) 处理缓存指标和轨迹输出长度。[results/agentic/server_metrics.py](../InferenceX/inferencex-e2e/infx/results/agentic/server_metrics.py) 与后端适配器解析 Atom、Dynamo-vLLM、SGLang、TokenSpeed、TRT-LLM、vLLM 指标，[results/agentic/spec_decode.py](../InferenceX/inferencex-e2e/infx/results/agentic/spec_decode.py) 处理推测解码计数。客户端体验、服务端缓存和推测统计来自不同观测点，某一项缺失不能用零代替。

### 3.5 质量、推测解码与语料准备

| 子系统 | 实现与检查对象 | 证据边界 |
|---|---|---|
| 任务质量 | [bench/eval/stage.py](../InferenceX/inferencex-e2e/infx/bench/eval/stage.py) 编排，[bench/eval/lm_eval.py](../InferenceX/inferencex-e2e/infx/bench/eval/lm_eval.py)、[bench/eval/vendor.py](../InferenceX/inferencex-e2e/infx/bench/eval/vendor.py) 分流，[evals/validate_scores.py](../InferenceX/inferencex-e2e/infx/evals/validate_scores.py) 校验。另含 BFCL 工具调用、Kimi 验证器、MiniMax 全量/提供商评测及 lm-eval 兼容补丁 | 评分依赖任务、抽样和模板，使用 [results/collect_eval_results.py](../InferenceX/inferencex-e2e/infx/results/collect_eval_results.py) 对应到实际部署。模型名相同不足以证明另一精度或拓扑的质量 |
| 推测解码接受长度（AL） | [bench/speedbench.py L1–13](../InferenceX/inferencex-e2e/infx/bench/speedbench.py#L1-L13) 对 SPEED-Bench coding prompts 核对 SHA-256，[golden_al_distribution/curves.py L54–97](../InferenceX/inferencex-e2e/infx/golden_al_distribution/curves.py#L54-L97) 选择基准曲线。[bench/al_gate.py L78–171](../InferenceX/inferencex-e2e/infx/bench/al_gate.py#L78-L171) 通过前后计数器差分估算接受长度，与基准相除，0.95–1.05 为通过区间 | 此处 `below/pass/above` 写入文档后返回 0，进程完成与测量达标是两个状态。[srt_slurm/synthetic_acceptance.py](../InferenceX/inferencex-e2e/infx/srt_slurm/synthetic_acceptance.py) 另处理合成接受率配置，合成值不能证明模型真实预测准确率 |
| 轨迹构建 | [datasets/sample_proxy_traces.py](../InferenceX/inferencex-e2e/infx/datasets/sample_proxy_traces.py) 采样，[datasets/proxy_to_weka.py](../InferenceX/inferencex-e2e/infx/datasets/proxy_to_weka.py) 转换，[datasets/build_weka_hf_dataset.py](../InferenceX/inferencex-e2e/infx/datasets/build_weka_hf_dataset.py) 构建数据集，绘图脚本分析分布 | 输入日志的人群、任务与长度分布限制外推。应对比生产工作负载的长度、轮数、工具等待和复用率 |
| 格式适配 | [bench_serving/encoding_dsv4.py](../InferenceX/inferencex-e2e/infx/bench_serving/encoding_dsv4.py)、[bench_serving/encoding_dsv41.py](../InferenceX/inferencex-e2e/infx/bench_serving/encoding_dsv41.py)，以及 benchmarks 的 chat_templates | 模板与 tokenizer 决定服务端最终输入及长度，比较时要记录二者版本 |

### 3.6 结果发布、前沿与自动化

1. [results/collect_results.py](../InferenceX/inferencex-e2e/infx/results/collect_results.py) 按路径排序并汇集 JSON。[results/identity.py](../InferenceX/inferencex-e2e/infx/results/identity.py)、[results/topology.py](../InferenceX/inferencex-e2e/infx/results/topology.py)、[results/compare_results.py](../InferenceX/inferencex-e2e/infx/results/compare_results.py) 分别负责身份、拓扑和比较。收集器能合并文件只说明产物可读，发布资格另由验证与评审判断。
2. [results/published_metrics.py L47–88](../InferenceX/inferencex-e2e/infx/results/published_metrics.py#L47-L88) 对 AgentX 优先使用完整响应 ITL 的倒数。一旦该行有完整响应字段而所需分位数缺失，返回空值。旧行无此类字段才回退到普通 ITL。默认横轴统计在 AgentX 为 p90、固定序列为 median。[results/published_metrics.py L91–110](../InferenceX/inferencex-e2e/infx/results/published_metrics.py#L91-L110) 的通用前沿函数默认用 p90 交互速度和每 GPU 吞吐，先统一指标方向，去掉缺失坐标，按横轴排序，同横轴保留较优纵轴，再用栈删除被支配点，复杂度 O(n log n)。**重现图表需核对调用者使用的轴、分位数和分组**。
3. [results/published_metrics.py L126–162](../InferenceX/inferencex-e2e/infx/results/published_metrics.py#L126-L162) 为分离部署累加两种角色 GPU，聚合部署有 TP/EP 重叠时的特定修正规则。额外给出按物理 GPU 计算的吞吐，但 `tok_per_usd` 仍使用已发布 `tput_per_gpu × 3600 / 时价`。如果设备计数口径不同，成本排序可能跟随原口径。[results/published_curve.py L112–226](../InferenceX/inferencex-e2e/infx/results/published_curve.py#L112-L226) 解析发布记录的生产者、提交与矩阵点，可回溯具体配方变体。来源无法唯一绑定时应保留未匹配项。
4. [.github/workflows/e2e-tests.yml](../InferenceX/.github/workflows/e2e-tests.yml) 支持手动选点，[.github/workflows/run-sweep.yml](../InferenceX/.github/workflows/run-sweep.yml) 分派模板，[.github/workflows/collect-results.yml](../InferenceX/.github/workflows/collect-results.yml)、[.github/workflows/collect-evals.yml](../InferenceX/.github/workflows/collect-evals.yml)、[.github/workflows/collect-job-events.yml](../InferenceX/.github/workflows/collect-job-events.yml) 分开汇总。[workflows/reuse.py](../InferenceX/inferencex-e2e/infx/workflows/reuse.py) 与 [workflows/merge_with_reuse.py](../InferenceX/inferencex-e2e/infx/workflows/merge_with_reuse.py) 处理已有 sweep 的证据复用，[.github/workflows/merge-ingest.yml](../InferenceX/.github/workflows/merge-ingest.yml) 发起摄取，[workflows/ingest_results_callback.py L1–20](../InferenceX/inferencex-e2e/infx/workflows/ingest_results_callback.py#L1-L20) 根据合并作业提交定位 PR 并更新结果。暂存有独立的 [workflows/stage_results.py](../InferenceX/inferencex-e2e/infx/workflows/stage_results.py) 和回调，失败恢复由 [workflows/recover_failed_ingest.py](../InferenceX/inferencex-e2e/infx/workflows/recover_failed_ingest.py) 处理。一个 GitHub 作业通过并不能证明前端数据库已摄取。
5. `signoff_*` 系列分别解析审查请求、界定范围、生成事实、验证并发布，[workflows/pareto_coverage.py L1–8](../InferenceX/inferencex-e2e/infx/workflows/pareto_coverage.py#L1-L8) 明示它对齐的 app 提交，当前两个仓库独立演进。[klaud/lifecycle.py L1–9](../InferenceX/inferencex-e2e/infx/klaud/lifecycle.py#L1-L9) 是另一路候选配置自动化，可暂停等待、恢复中断并限制每候选会话次数，配合 claims、validation、reporting 模块。它与 AgentX 服务压测分属不同职责。底层 [config.py](../InferenceX/inferencex-e2e/infx/config.py)、[yamlio.py](../InferenceX/inferencex-e2e/infx/yamlio.py)、[github.py](../InferenceX/inferencex-e2e/infx/github.py)、[fastcopy.py](../InferenceX/inferencex-e2e/infx/fastcopy.py) 分担配置、序列化、GitHub 与复制操作，`runners/srt-slurm` 含导出器、钩子与补丁，`utils/runner_setup` 是集群运维脚本。

## 四、功耗、通信、算子与硬件实验

### 4.1 PowerX 实测与 power_model 估算

**测量路径。** [results/power/window.py](../InferenceX/inferencex-e2e/infx/results/power/window.py) 将每个并发点的正式测量时间绑定到结果。[results/power/multinode.py L1–27](../InferenceX/inferencex-e2e/infx/results/power/multinode.py#L1-L27) 读取 manifest、samples.csv 和各窗口，独立重算有效性，与生产端的判定交叉核对，并要求生产端提交匹配 pin。[results/power/multinode.py L746–838](../InferenceX/inferencex-e2e/infx/results/power/multinode.py#L746-L838) 逐设备检查采样覆盖与最大间隔。分离部署可以区分两组设备的能量，但两组都在同一观测窗口耗电，按角色分类无法隔离每个请求的动态能量。[results/power/cpu_side.py](../InferenceX/inferencex-e2e/infx/results/power/cpu_side.py)、[results/power/audit.py](../InferenceX/inferencex-e2e/infx/results/power/audit.py) 记录 CPU 及审计证据，[results/agentic/power_adapter.py](../InferenceX/inferencex-e2e/infx/results/agentic/power_adapter.py) 适配回放产物。判断能效至少要看能量（J）、时间（s）、被计入的 token 与验证状态。

**建模路径。** [power_model/src/power_model/base.py](../InferenceX/power_model/src/power_model/base.py) 定义工作负载和功率结构，[power_model/src/power_model/models/advanced/model.py](../InferenceX/power_model/src/power_model/models/advanced/model.py) 委托 [power_model/src/power_model/models/advanced/cluster.py](../InferenceX/power_model/src/power_model/models/advanced/cluster.py) 聚合机箱或机架，systems 下分别处理 HGX 和 GB200/GB300 机架。components 建模主板、CPU、内存、NVSwitch、网卡、风扇、DC/DC 与电源，networking 处理外部交换设备，cooling 与 PUE 处理设施开销。输入是实际每 GPU 瓦数，可选 CPU 插槽或 CPU+DRAM 实测，按工作负载、系统数量和外部网络选项计算。[power_model/README.md L37–53](../InferenceX/power_model/README.md#L37-L53) 对 Grace socket 与 CPU rail 的计量边界作出明确区分，以测量值替换相应模型项以避免重复计数。

**【推测性观点，高置信度】** 仅 GPU 实测与设施估计的误差来源不同。两种部署即使 GPU 瓦数相同，机柜配套、网络、冷却与利用率也可改变设施用电。应分别列出实测部件、估算部件和 PUE，与机架电表对照后再用于电费预算。[power_model/pyproject.toml L1–15](../InferenceX/power_model/pyproject.toml#L1-L15) 声明 GPL-3.0-only，分发或嵌入时应单独核对该子目录许可。

### 4.2 CollectiveX 如何量化专家并行通信

[collectivex/sweep_matrix.py](../InferenceX/collectivex/sweep_matrix.py) 从平台注册表生成 EP 和 swap-blocks 清单，[collectivex/run.sh](../InferenceX/collectivex/run.sh) 经 launchers 与 runtime 准备后端。[collectivex/bench/routing.py](../InferenceX/collectivex/bench/routing.py) 建立 token 到专家的路由，[collectivex/bench/ep_harness.py](../InferenceX/collectivex/bench/ep_harness.py) 负责调度 dispatch/combine，[collectivex/bench/ep_oracle.py](../InferenceX/collectivex/bench/ep_oracle.py) 用预期分发和合并结果校验正确性。适配器覆盖 DeepEP、MoRI、UCCL、NCCL EP 与 FlashInfer，不同平台及模式的组合受注册表限制。[collectivex/bench/ep_timing.py](../InferenceX/collectivex/bench/ep_timing.py) 分开测 eager CUDA event 和 CUDA graph replay，并用主机探针等手段监测干扰。[collectivex/bench/run_swap_blocks.py](../InferenceX/collectivex/bench/run_swap_blocks.py) 单独测块交换。

[collectivex/bandwidth.py L1–25](../InferenceX/collectivex/bandwidth.py#L1-L25) 给出两个有实际意义的数字。某点的有效带宽为传输字节数除以组件延时，跨消息大小的拟合用 `p50 延时 ≈ α + 字节数/β` 区分启动开销和边际带宽。字节按目标 rank 去重或按专家副本计数，取决于后端布局，且包含同 rank 的本地副本。对比链路峰值需扣除本地比例，拟合 β 也不等同于某个实测点。[collectivex/README.md](../InferenceX/collectivex/README.md) 明确当前公布的路由覆盖为均匀分布，列出未测项。生产 MoE 的热点专家与负载倾斜需要另测。[collectivex/summarize.py](../InferenceX/collectivex/summarize.py) 和 [collectivex/results/cases.json](../InferenceX/collectivex/results/cases.json) 分别承担结果汇总和覆盖清单，清单存在不意味着每项有有效观测。

### 4.3 OperatorX 如何测推理层

[operatorx/ops/gemm.py](../InferenceX/operatorx/ops/gemm.py)、[operatorx/ops/moe.py](../InferenceX/operatorx/ops/moe.py)、[operatorx/ops/attention.py](../InferenceX/operatorx/ops/attention.py) 定义参数和算子类型，[operatorx/core/op_registry.py](../InferenceX/operatorx/core/op_registry.py) 注册，[operatorx/core/parallel.py](../InferenceX/operatorx/core/parallel.py) 定义 TP/DP/EP/DCP，[operatorx/ci.py](../InferenceX/operatorx/ci.py) 按设备平台、后端、world size 和测试列表分片。包含完整注意力模块和从 router 到合并输出的 MoE 层，解释延时须看被计时函数边界。testlists 分 official、dev、deprecated，只有 official 纳入正式摄取，见 [operatorx/README.md L5–15](../InferenceX/operatorx/README.md#L5-L15)。AMD 与 NVIDIA runner 使用框架层实现，Ascend 有独立复现脚本。

[operatorx/runners/common/timing.py L1–50](../InferenceX/operatorx/runners/common/timing.py#L1-L50) 默认先预热 5 次并满足最低时长，计时 10 轮，每轮刷新、rank 对齐、记录设备事件，统计每轮最慢 rank 后取排序后第 6 个值（上中位数）。host 预先排队降低调度偏移，profiling、trace、telemetry 支持诊断。冷缓存和独立层计时有助于辨别实现差异，不能直接相加预测端到端延时，实际服务存在缓存复用、调度、跨层融合与通信重叠。

### 4.4 UBenchX 与实验区

UBenchX 的各个目录有独立驱动、结果格式和环境。阅读图表前要先看计时器、字节数或 FLOP 数的定义。部分脚本把结果打印到终端再手工保存，追溯时需要额外记录命令和环境。

| 实验族 | 实现与问题 | 推断边界 |
|---|---|---|
| GPU 内存与拓扑 | [ubenchX/mem_bw/bench.py L1–26](../InferenceX/ubenchX/mem_bw/bench.py#L1-L26) 以 FP32 张量复制扫描 8 B 到 16 GiB 的二次幂，按一读一写计字节，两份张量放不下的尺寸跳过。[ubenchX/gpc_query/gpc_query.cu](../InferenceX/ubenchX/gpc_query/gpc_query.cu) 查询设备组织，[ubenchX/l2_distance/nvidia/l2_pointer_chase.cu](../InferenceX/ubenchX/l2_distance/nvidia/l2_pointer_chase.cu) 用依赖读取研究 L2 访问延时 | 大块连续复制带宽、依赖读取延时与 KV 缓存的混合访问各有不同含义 |
| 矩阵计算 | [ubenchX/gemm/bench.py](../InferenceX/ubenchX/gemm/bench.py) 和 [ubenchX/full_chip_matmul/run_point.py L39–110](../InferenceX/ubenchX/full_chip_matmul/run_point.py#L39-L110) 分别处理 GEMM 和编译为 NEFF 的全芯片实验，后者配套频率、降频与利用率分析 | 峰值依赖形状、数据类型、片上驻留与计时边界，不能作为所有算子的可达上限 |
| Trainium3 存储与通信 | [ubenchX/trn3_core_membw/README.md L1–16](../InferenceX/ubenchX/trn3_core_membw/README.md#L1-L16) 从核心、HBM 堆栈到芯片和机架开展 NKI 微基准，通过设备 profile 计时。另有 trn3_dma_bw、trn3_psum_bw、trn3_lnc_comm、trn3_intrachip_cc、trn3_internode_cc，覆盖不同存储与通信路径 | 周期换算依赖时钟假设，链路利用率依赖消息大小、拓扑与并行模式。目录中数据是上游历史测量 |
| Trainium3 计算 | [ubenchX/trn3_matmul/kernels.py](../InferenceX/ubenchX/trn3_matmul/kernels.py)、[ubenchX/trn3_quad_mx_tiling/kernels.py](../InferenceX/ubenchX/trn3_quad_mx_tiling/kernels.py) 与 double_fp8、quad_mx、exp_bw 等实验扫描精度、分块和特殊函数吞吐，trn3_docker 提供构建环境，trainium 目录只有占位文件 | 编译器与运行时版本影响可重复性，汇总前须确认有效编译与执行样本 |

[experimental/README.md](../InferenceX/experimental/README.md) 明示该区域为 WIP，排除在官方结果之外。[experimental/dsv32/bench.py](../InferenceX/experimental/dsv32/bench.py) 和 [experimental/kvcache_transfer_DtoH_HtoD/benchmark.py](../InferenceX/experimental/kvcache_transfer_DtoH_HtoD/benchmark.py) 分别研究特定模型和主机/设备间 KV 传输。multiturn、single_node_decodeonly 当前只有说明。[experimental/token_position_decode_slo/plot_sla_frontier.py L42–58](../InferenceX/experimental/token_position_decode_slo/plot_sla_frontier.py#L42-L58) 对每个输入长度，在延时**严格小于**阈值的记录中，取吞吐除 TP 的最大值。该定义适用于把 TP 当作 GPU 数的实验，推广到 PD 分离或复合并行时需改分母。

### 4.5 视频生成与质量验证

[video-generation/specs/video_spec.py](../InferenceX/video-generation/specs/video_spec.py) 加载、校验并哈希工作负载。[video-generation/specs/h3-v2.yaml](../InferenceX/video-generation/specs/h3-v2.yaml) 的 release-v2 使用 20 个提示词，5 秒视频、49 次去噪更新、期望 124 帧并使用不同的预热提示词。[video-generation/specs/wan22-v2.yaml](../InferenceX/video-generation/specs/wan22-v2.yaml) 的发布配置复用提示词与种子，分辨率为 1280×720，见 [video-generation/README.md L12–22](../InferenceX/video-generation/README.md#L12-L22)。主仓 [srt_slurm/video.py](../InferenceX/inferencex-e2e/infx/srt_slurm/video.py) 绑定配方，[bench/video.py](../InferenceX/inferencex-e2e/infx/bench/video.py) 在作业内分发服务端/客户端。当前发布路径并发为 1，若要研究排队和批处理，需要扩展工作负载。

[video-generation/evaluator/serving.py](../InferenceX/video-generation/evaluator/serving.py) 管理服务参数，[video-generation/evaluator/runner.py](../InferenceX/video-generation/evaluator/runner.py) 请求生成并记录时延，[video-generation/evaluator/media.py L397–415](../InferenceX/video-generation/evaluator/media.py#L397-L415) 解码校验可观察媒体特征。[video-generation/evaluator/srt_bundle.py](../InferenceX/video-generation/evaluator/srt_bundle.py) 关联运行标识、配方、单元结果和功耗审计，[results/video_artifacts.py](../InferenceX/inferencex-e2e/infx/results/video_artifacts.py) 负责主仓产物验证。[video-generation/evaluator/quality.py L124–161](../InferenceX/video-generation/evaluator/quality.py#L124-L161) 另行配对候选与参考媒体，记录未评分项与证据摘要。**成功解码、输出契约满足、与参考的数值相似、人的感知质量分别需要不同证据**。同种子跨引擎差异、编码器参数、参考本身的质量均会影响对照。

## 五、反面证据与限制

| 可能误读 | 本次研究支持的较窄结论 | 建议补充的证据 |
|---|---|---|
| 热门硬件的前沿意味着硬件本身更快 | 较多调优尝试、不同框架或并发采样也可改善包络线，未测配置不参与排序 | 对齐候选预算、软件栈、质量与 SLO，报告占优点和失败点 |
| 固定序列数据代表实际业务 | 无限速率与固定输出长度更接近饱和压测，窗口和排队位置影响时延 | 在业务到达分布下测有效吞吐、超时率和总等待 |
| 轨迹回放代表完整智能体任务成功 | 回放覆盖服务端的请求形态，工具与决策质量需要另评 | 从应用层记录完成率和会话级耗时，报告缓存命中与工具等待 |
| 一次测到的 p90 或前沿很稳定 | p90 是点内分布统计，最佳点可能受运行噪声和多次选优影响 | 随机化顺序，分时间块重复测，对整轮实验或会话重采样 |
| tok/$ 和 tok/J 与业务成本直接等价 | GPU 数、输入与输出权重、价格、PUE、服务质量均影响计算 | 以相同计费边界算成功请求成本，拆开设备与设施用电 |
| 全部项目可在通用开发机复现 | CPU 单测可验证大量规划、解析与约束，设备事件、互联、Slurm 和真实摄取仍需要外部环境 | 将验证分成 CPU 契约测试、单设备冒烟、集群端到端与数据库回读 |

## 六、本地复核与可执行建议

**环境和来源。** macOS arm64、CPython 3.12.1、uv 0.13.6。测试在独立临时目录中执行，逐项重算普通文件及符号链接的 Git blob SHA-1，与该提交的 1,615 个 blob 完全一致，另两个路径为 gitlink。按固定提交准备 srt-slurm 源码。以下结果验证本机软件行为，未向生产系统提交作业、发布结果或下载模型权重。

**矩阵复核。** 在 `inferencex-e2e/` 使用环境内的 Python 运行以下命令。输出 JSON 为 1,547 行，1,299 种配方指纹。固定序列行的 `scenario-type` 可缺省，统计时归入固定序列。

```bash
python -m infx.matrix.generate full-sweep \
  --config-files configs/nvidia-master.yaml configs/amd-master.yaml \
  --scenario-type fixed-seq-len agentic-coding video-generation --no-evals > /tmp/infx-matrix.json
```

[本机导出的完整计划矩阵](evidence/InferenceX/planned-matrix.json)可用于检查以下统计。每行的 `conc` 或 `conc-list` 为整数时计一个点，为列表时计列表长度。镜像列只统计标识中显式含 `@sha256:` 的任务行，无法判断标签背后的镜像是否实际改变。

| 场景 | 任务行 / 计划测量点 | 配方指纹数 | 并发最小 / 最大 | runner / framework 数 | 显式镜像摘要的行数 |
|---|---:|---:|---:|---:|---:|
| 固定序列 | 389 / 537 | 283 | 1 / 6,144 | 11 / 6 | 102 / 389 |
| AgentX | 1,095 / 1,095 | 953 | 1 / 10,288 | 9 / 10 | 964 / 1,095 |
| 视频 | 63 / 63 | 63 | 1 / 1 | 6 / 2 | 63 / 63 |

这次固定序列的 389 行全属 `dsr1`，AgentX 涵盖 8 个前缀，视频中 H3 为 36 行、Wan2.2 为 27 行。**当前主配置与历史仪表盘的模型覆盖有不同时间范围**。当前固定序列显式按摘要标识镜像的比例仅 26.2%，AgentX 为 88.0%，视频为 100%。若需要回溯旧点，应额外保存运行时实际镜像摘要。

**一个可追溯的 PD 分离样例。** 矩阵首行对应 `dsr1`、`dynamo-trt`、FP4、B200、8,192 输入 / 1,024 输出、并发 90。节点数为 2，prefill 是一个 4 GPU worker，decode 是一个 8 GPU worker，使用 NIXL 传输 KV。当前[配方变体](../InferenceX/inferencex-e2e/benchmarks/multi_node/srt-slurm-recipes/dsr1/trtllm/b200-fp4/8k1k/disagg-variants.yaml)为 `override_1p1d_dep8_b8_mtp3`，指纹前缀 `ceea080cccd5`。依标准客户端规则推导，预热 180 请求，正式 900 请求。以该部署声明的设备数计算，总吞吐除 12、输入吞吐除 4、输出吞吐除 8。这里仅演示如何从真实计划行重建分母，未产生该点的时延或吞吐实测。

| 测试 | 结果 | 命令与限定 |
|---|---|---|
| power_model | 401 通过 | `python -m pytest -q -c power_model/pyproject.toml power_model/tests` |
| video-generation | 145 通过 | `PYTHONPATH="$PWD/inferencex-e2e" python -m pytest -q -c video-generation/pyproject.toml video-generation/tests`。最初未设置 PYTHONPATH 时两个测试模块无法导入 infx，按 [.github/workflows/test-video-harness.yml](../InferenceX/.github/workflows/test-video-harness.yml) 设置路径后通过 |
| 主 CI 测试目录 | 首轮 4,022 通过、57 失败、20 跳过、1 个收集错误，另有 497 个子测试通过 | [.github/workflows/ci.yml L65–94](../InferenceX/.github/workflows/ci.yml#L65-L94) 的 infx、CollectiveX、OperatorX、UBenchX 测试目录，4 个 pytest worker |
| 首轮失败项复测 | 53 通过、4 仍失败 | 安装完整依赖、初始化临时子模块 Git 元数据后分组复测。按测试节点标识去重确认恰好覆盖首轮全部 57 个失败项 |
| 微基准目录重跑 | 378 通过、2 跳过，另有 499 个子测试通过 | 安装完整锁定依赖（含 PyTorch 2.15.0）后运行 `python -m pytest -q -c inferencex-e2e/pyproject.toml collectivex/tests/ operatorx/tests/ ubenchX/` |
| 集群与发布 | 未执行 | 无法据此验证 GPU/Trainium/NPU 实际性能、模型质量、功耗读数、Slurm 行为和 app 摄取状态 |

**首轮局限与排查。** 首轮准备环境时，PyTorch 大文件仍在下载，因此先用 `uv sync --project inferencex-e2e --locked --all-extras --group test --no-editable --no-install-package torch` 验证可运行部分。完整命令为 `python -m pytest -q -c inferencex-e2e/pyproject.toml inferencex-e2e/infx/tests/ collectivex/tests/ operatorx/tests/ ubenchX/ -n 4 --dist worksteal`。缺少 torch 导致 UBenchX 的 GEMM 测试收集错误，随后已在完整依赖环境重跑三个微基准目录。另 57 个失败中，53 个在 `test_srt_driver.py`，临时快照最初只展开子模块源码，缺少[驱动所需的 Git 元数据](../InferenceX/inferencex-e2e/infx/launch/drivers/srt/checkout.py#L83-L94)。剩余 4 个属于矩阵版本测试，其中有[清理进程组](../InferenceX/inferencex-e2e/infx/matrix/revision.py#L276-L286)时本机返回 `PermissionError`。补齐子模块的 Git 元数据和完整依赖后，53 个启动器测试全部通过，4 个矩阵版本测试仍失败。3 个直接在 `os.killpg` 报错，第 4 个因该异常覆盖原有错误信息导致断言失败。此处只捕获 `ProcessLookupError`，本机抛出的是 `PermissionError`。建议在 Linux 复核该路径，避免将清理异常覆盖原始故障。最终交付的源码目录已初始化子模块。微基准重跑与首轮有重叠，不可将通过数相加。

**复核材料。** [分轮结果和 57 个复测节点](evidence/InferenceX/test-summary.json)记录首轮、三个微基准目录重跑、失败项复测的独立口径。三个微基准目录最终跳过的两项分别要求特定 GNU/Bash 环境和 CUDA/ROCm。附带 [CPU 测试复现脚本](tools/verify_inferencex.sh)，从本地 Git 仓库复制到临时目录后按完整依赖执行，保留日志和矩阵。脚本本身已做 Bash 语法检查，本文结果来自相应命令的分轮执行。**本次没有在完整依赖下单次重跑主 CI 全集，因此没有宣称全集通过。**

### 建议按以下顺序开展研究

1. **选一个可解释的基准点。** 从目标业务的模型、精度、上下文与质量要求选一个部署，导出矩阵行和渲染后的配方，记录设备拓扑、权重 revision、镜像 digest、客户端版本与数据集 revision。先检查 GPU 分母和能力限制。
2. **做针对性的对照。** 先固定序列验证性能变化，再用同一版本的 AgentX 轨迹检查缓存与长尾。一次只改并发、并行方式、推测解码或 offload 中的一个因素，保存客户端与服务端证据。出现偏差后再用 CollectiveX/OperatorX 定位相关通信或算子。
3. **按 SLO 与质量选点。** 把失败计入请求总数，给出时延、有效吞吐与匹配部署的质量评测。对临近前沿的配置做独立重复实验，不用单轮最大值替代稳定容量。
4. **验证发布链。** 保留原始文件、功耗审计、运行 ID 和 attempt，对照 app 返回的行身份，重算一条前沿并检查是否遗漏失败或未匹配点。对能效或成本结论单独说明电力边界、设备计数和价格日期。


## 七、四个矩阵测试在 macOS 上失败的对照实验

**【已证实事实】同一环境只改变重复发送清理信号的行为，即可改变四项测试的结果。** 在独立临时副本中用锁定依赖和 Python 3.12.1 运行同一选择表达式。为 `_ForkServer.kill()` 增加实例标志，第二次调用直接返回，观察到 [4 项通过、33 项未选](evidence/InferenceX/diagtest.txt)。恢复原始文件后复测，观察到 [4 项失败、33 项未选](evidence/InferenceX/diagcontrol.txt)。两次运行均为 macOS 26.5.1 arm64，无 GPU 参与。交付的上游仓库保留原版。

异常路径在 [线程池退出前调用 kill](../InferenceX/inferencex-e2e/infx/matrix/revision.py#L209-L217)，[上下文退出时再调用 kill](../InferenceX/inferencex-e2e/infx/matrix/revision.py#L276-L288)，其中只忽略 ProcessLookupError。另起一个独立会话的本地子进程做最小实验，首次终止成功，等待 50 ms、尚未 wait 时对同一进程组再次发信号得到 PermissionError（EPERM），wait 回收后检查该组得到 ProcessLookupError（ESRCH）。**【推测性观点，高置信度】** 重复清理在回收前触发的错误掩盖了原本要传播的生成器异常。诊断没有追踪每个进程的内核状态，也未在 Linux 复现。若改进上游，应保证异常清理可重复调用，保留初始异常，并额外验证所有子进程已退出。本次标志仅用于对照，没有作为生产修复交付。

复现选择表达式，在 `inferencex-e2e` 目录运行以下命令。临时对照版本仅在 `kill()` 的 `with suppress(ProcessLookupError)` 前加三行 `if getattr(self, "_signal_sent", False):`、缩进的 `return` 和 `self._signal_sent = True`。

```sh
python -m pytest -q infx/tests/matrix/test_revision.py infx/tests/matrix/test_changed.py \
  -k 'test_a_base_with_the_same or test_batch_generation_raises or test_batch_generation_fails_like'
```
