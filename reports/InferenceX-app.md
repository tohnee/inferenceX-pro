# InferenceX-app 源码研究报告

**研究问题**　图上一个点如何从 CI 工件变成可发布的测量值，又如何变成排名、部署成本或能耗结论？

**版本与范围**　2026-12-05，默认分支提交 [3aa13aded9b8636c8c1ef3594f8a75303415ee7f](https://github.com/SemiAnalysisAI/InferenceX-app/tree/3aa13aded9b8636c8c1ef3594f8a75303415ee7f)，提交时间 2026-12-05 11:05:11（上海）。以该提交的代码、SQL、工作流和测试为一手材料。下文设计与实现属于【已证实事实】，从代码推导的外推风险与改进方向单独标明。未把产品文案中的性能收益或“每日更新”当作实测事实。全量范围按 Git 树统计，逐文件索引与 [模块、端点及迁移附录](InferenceX-app-map.md) 支持继续追查。资产、翻译、测试夹具计入清点，深读集中于有行为的调用链。

## 1. 核心结论

1. **App 掌握了基准结果的发布语义。** 它在摄取时选择配置身份、修正芯片分母、重建轨迹指标，在 PostgreSQL 中决定哪批点属于当前曲线。相同的原始日志，采用不同的摄取版本、人工修订或历史快照，可以产生不同的当前榜单。复核时至少保留原始点 ID、原运行、曲线快照运行和 App 提交。
2. **“最新”以曲线为单位，榜单不保证同一天、同容器或同一次运行。** 普通运行替换同一作用域的整条线。显式追加允许在共享线镜像兼容时向前继承旧点。一个点可以同时有采集日期和所属曲线日期，这是产品设计的一部分。AgentX 的曲线作用域还会折叠部分部署参数，不能简单按并发把两个日期的点拼起来。
3. **原始行、校正值、插值、模型估计有不同证据等级。** 例子包括整段响应 ITL、P/D 分池吞吐、TCO 档位插值与机架功率模型。可用于容量初筛，单个排名缺少对目标负载分布、可达到的服务等级和现场功率的验证。最有价值的功能是逐点追溯到可解释的运行、日志与遥测。
4. **实际交付面包含五个工作区。** 四个工作区服务于数据写入、共享口径、Next.js 产品和本地只读 MCP，第五个打包对外技能及 API 合约。浏览器、服务端投影、电子表格、MCP 的输出粒度各异。中文 README 仍列四个工作区和旧工具链，复现应以锁文件、根清单和具体运行器为准。

## 2. 模块边界与数据流

| 路径 | 跟踪文件 | 责任与接口 |
|---|---:|---|
| [packages/app](../InferenceX-app/packages/app/) | 3,457 | App Router 页面、路由处理器、服务端首屏、React 状态、图表、静态产品数据、双语内容、Cypress |
| [packages/db](../InferenceX-app/packages/db/) | 424 | SQL 迁移、工件 ETL、查询与回填、独立 OperatorX 和 CollectiveX 存储、发布与校验 |
| [packages/constants](../InferenceX-app/packages/constants/) | 24 | 模型/硬件/精度注册、框架别名、工作负载、曲线与指标键、TCO 和长度摘要 |
| [packages/mcp](../InferenceX-app/packages/mcp/) | 7 | stdio 工具入口，共享 DB 与常量，直接查询只读连接 |
| [packages/skills](../InferenceX-app/packages/skills/) | 117 | API 参考、表格/图形/PR 改进分析技能、安装与合约校验、发布脚本 |
| 根与其他 | 114 | 工作流、文档、锁文件、Next 补丁、维护脚本与项目配置 |
| **合计** | **4,143** | 统计命令 `git ls-tree -r --name-only HEAD`，包含二进制 |

```mermaid
flowchart TD
  A["InferenceX CI / AgentX 结果与遥测"] --> P["准备工件与来源元数据"]
  P --> E["映射配置、校正指标、写入点与附属证据"]
  E --> D["PostgreSQL 原始行、日志块与轨迹"]
  D --> S["按作用域发布曲线与可用性"]
  S --> Q["共享查询层"]
  Q --> R["原始 API 与服务端首屏"]
  Q --> V["服务端视图、成本 feed、逐点详情"]
  Q --> M["本地只读 MCP"]
  R --> U["客户端筛选、曲线、前沿与详情"]
  V --> U
  V --> H["外部 API 消费者与技能"]
  X["CollectiveX / OperatorX 独立数据"] --> V
```

连接层根据 URL/显式选项选择 Neon HTTP 或标准 PostgreSQL，后者单客户端连接池上限 5。按驱动、连接地址与必要的 TLS 设置在进程内复用客户端。主库读写和两个独立产品各有连接入口，缺失必要配置即报错。接口返回原始行是主要约定，实际存在服务器聚合、投影和二进制传输。见 [connection.ts L52-124](../InferenceX-app/packages/db/src/connection.ts#L52-L124)、[architecture.md L6-29](../InferenceX-app/docs/architecture.md#L6-L29)。可复现性取决于采用哪一层，复核图表优先使用对应视图和同一组筛选条件。

## 3. 写路径与数据库发布算法

### 3.1 从运行 ID 到持久化点

| 阶段 | 实现与约束 | 源码依据 |
|---|---|---|
| 工作流准备 | 按目标选择生产、预发布或预览连接，先准备 CI 工件，随后执行摄取。工作流另有缓存失效、面板预热、功率发布回执和完整性校验，各步有条件 | [ingest-results.yml L184-251](../InferenceX-app/.github/workflows/ingest-results.yml#L184-L251)、[ingest-results.yml L282-346](../InferenceX-app/.github/workflows/ingest-results.yml#L282-L346) |
| 来源与配置 | 查原始运行和必要的触发运行，预载配置 ID。必需功率曲线可先做预检。配置缓存把多维部署参数序列化成键，复用已知配置，避免每点一次查库 | [ingest-ci-run.ts L288-369](../InferenceX-app/packages/db/src/ingest-ci-run.ts#L288-L369)、[ingest-ci-run.ts L431-467](../InferenceX-app/packages/db/src/ingest-ci-run.ts#L431-L467)、[config-cache.ts L26-95](../InferenceX-app/packages/db/src/etl/config-cache.ts#L26-L95) |
| 规范化与校验 | 映射模型、硬件、框架、精度与拓扑，区分固定长度和轨迹数据。功率合约有专用清理和来源提取。未映射实体单独记账，不能根据某条线缺席断言设备无法运行该模型 | [benchmark-mapper.ts L148-239](../InferenceX-app/packages/db/src/etl/benchmark-mapper.ts#L148-L239)、[benchmark-mapper.ts L312-355](../InferenceX-app/packages/db/src/etl/benchmark-mapper.ts#L312-L355)、[ingest-ci-run.ts L1187-1213](../InferenceX-app/packages/db/src/ingest-ci-run.ts#L1187-L1213) |
| 批量写入 | 批内去重，按列构造数组经 SQL `unnest` 插入。冲突键为运行、配置、类型、ISL、OSL、并发、offload、recipe 指纹。更新大部分字段，保留日志派生的 KV 容量及无替代值时的 AgentX 功率审计。返回新/重复计数与数据库 ID | [benchmark-ingest.ts L37-143](../InferenceX-app/packages/db/src/etl/benchmark-ingest.ts#L37-L143) |
| 附属证据 | 按点关联 GPU 样本、服务器日志和 trace，使用瞬态 DB 重试、并发限制与 worker pool，收尾等待异步任务并关闭池。轨迹准备与分块上传分开，另物化功率序列和可用性 | [ingest-ci-run.ts L709-764](../InferenceX-app/packages/db/src/ingest-ci-run.ts#L709-L764)、[ingest-ci-run.ts L823-969](../InferenceX-app/packages/db/src/ingest-ci-run.ts#L823-L969)、[trace-replay-ingest.ts L116-205](../InferenceX-app/packages/db/src/etl/trace-replay-ingest.ts#L116-L205) |
| 其他产物 | 分别写运行统计、评估分数、逐题样本与 changelog。输出可机器读取的报告、未映射项、数据库写入失败和功率回执。生成报告本身失败只记录警告 | [ingest-ci-run.ts L1012-1067](../InferenceX-app/packages/db/src/ingest-ci-run.ts#L1012-L1067)、[ingest-ci-run.ts L1086-1169](../InferenceX-app/packages/db/src/ingest-ci-run.ts#L1086-L1169)、[ingest-ci-run.ts L1218-1262](../InferenceX-app/packages/db/src/ingest-ci-run.ts#L1218-L1262) |

**存储设计。** 初始模式将相对稳定的配置维度放在 `configs`，一次运行/尝试放在 `workflow_runs`，度量随 `benchmark_results` 的 JSONB 扩展，评估、可用性、运行统计独立建表。这样新增指标通常不需扩列，代价是键名、单位和缺失语义主要由映射器与消费者共同约定。后续迁移逐步增加日志文件/块、压缩请求时间线、轨迹分块、遥测样本 blob、长度摘要及维护状态，避免索引查询搬运全量大对象。见 [001_initial_schema.sql L13-138](../InferenceX-app/packages/db/migrations/001_initial_schema.sql#L13-L138)、[001_initial_schema.sql L140-210](../InferenceX-app/packages/db/migrations/001_initial_schema.sql#L140-L210)，完整迁移表见附录。

### 3.2 “最新”和“历史”的准确含义

1. **先定义可替代范围。** `benchmark_curve_scope` 包含模型、硬件、框架、精度、基准类型和长度等。Agentic 特意忽略 spec、disagg 与 offload 维度，实际点仍保留配置细节。迁移 023 以运行、日期、作用域持久化点 ID 数组与分线镜像映射。见 [014_agentic_curve_snapshots.sql L5-16](../InferenceX-app/packages/db/migrations/014_agentic_curve_snapshots.sql#L5-L16)、[023_benchmark_curve_run_lines.sql L35-65](../InferenceX-app/packages/db/migrations/023_benchmark_curve_run_lines.sql#L35-L65)。
2. **按作用域选择快照头。** 迁移 028 在脏作用域内按日期、开始时间、运行 ID 降序排序，使用 `latest_workflow_runs`。递归仅在当前运行允许追加、两侧均有镜像映射且共享线没有冲突时走向紧邻的旧运行。最后按配置、类型、长度、offload、指纹、并发去重，优先较新的点。镜像字符串相等只证明标识相等，不能证明运行参数完全相同。见 [028_published_benchmark_state.sql L53-105](../InferenceX-app/packages/db/migrations/028_published_benchmark_state.sql#L53-L105)。
3. **发布采用延迟触发器。** 语句记录脏键和待发布事务，延迟约束触发器在提交前获取事务级 advisory lock，刷新最新点和可用性。可用性要求无点错误、运行已有结论且不存在更新尝试。`conclusion is not null` 仅表示已有结论。锁使发布段串行，有利于一致性，批量写入时须监测等待。见 [028_published_benchmark_state.sql L125-149](../InferenceX-app/packages/db/migrations/028_published_benchmark_state.sql#L125-L149)、[028_published_benchmark_state.sql L182-205](../InferenceX-app/packages/db/migrations/028_published_benchmark_state.sql#L182-L205)。
4. **查询保留两类来源。** 当前查询连接维护表与配置、原始运行、快照运行，返回 `date/workflow_run_id` 和 `curve_date/curve_workflow_run_id`。指定运行及历史查询走递归快照，读侧也修复旧的分池口径。见 [benchmarks.ts L373-399](../InferenceX-app/packages/db/src/queries/benchmarks.ts#L373-L399)、[benchmarks.ts L435-493](../InferenceX-app/packages/db/src/queries/benchmarks.ts#L435-L493)。例如 A 日有并发 1、8，B 日只有 16。普通 B 可能只显示 16，兼容的追加 B 可以显示 1、8、16，其中前两点的物理测量日期仍为 A。该例为逻辑演示。

**故障边界。** 单次 SQL upsert 可重复执行，数据库发布触发器有事务边界。整个跨工件流程还涉及独立写入、异步证据、缓存和验证，失败时需检查实际写入和失败阶段。应分别比较“发现、映射、写入、发布、可查询”的数量，保留回执后再补跑。人工修订、点清理、历史回填以及公共库同步也会改变可见数据，相关入口由根 [package.json](../InferenceX-app/package.json) 的 `admin:db:*` 统一暴露。

## 4. 读路径、缓存与图表状态

**沿一次请求追踪。** `/api/v1/benchmarks` 先解析查询，非法参数返回 400。基本分支取模型键、日期或指定运行的缓存数据，再按功率有效性和 drafter 过滤。计算器分支请求场景专用的紧凑行，夹具模式走独立数据。浏览器侧把 DB 行映射为 `AggDataEntry`，转换芯片与 token 口径，按硬件键查规格，创建第一套坐标后复用派生字段组织图表。`InferenceContextsProvider` 将数据、筛选、显示、操作分开供组件订阅。`/api/v1/views/*` 向图形之外的消费者提供对应投影。`overview` 将共享的大计算预制成 cube，再按档位与参考硬件切片，降低改变选择器时的重复计算。见 [benchmarks-endpoint.server.ts L20-49](../InferenceX-app/packages/app/src/lib/benchmarks/benchmarks-endpoint.server.ts#L20-L49)、[benchmark-transform.ts L571-620](../InferenceX-app/packages/app/src/lib/benchmarks/benchmark-transform.ts#L571-L620)、[InferenceContext.tsx L252-306](../InferenceX-app/packages/app/src/components/inference/InferenceContext.tsx#L252-L306)、[InferenceContext.tsx L2197-2213](../InferenceX-app/packages/app/src/components/inference/InferenceContext.tsx#L2197-L2213)、[overview-data.server.ts L102-134](../InferenceX-app/packages/app/src/lib/overview/overview-data.server.ts#L102-L134)。

| 层 | 缓存策略 | 对结果的影响 |
|---|---|---|
| 浏览器 | QueryClient 默认 `staleTime = gcTime = Infinity`，不在窗口获得焦点时重新抓取。URL 状态保存初始参数与显式选择，写入防抖 150 ms，页面可选择同步地址栏。见 [query-provider.tsx L35-46](../InferenceX-app/packages/app/src/providers/query-provider.tsx#L35-L46)、[url-state.ts L316-343](../InferenceX-app/packages/app/src/lib/routing/url-state.ts#L316-L343) | 相同 query key 可持续复用旧结果。复制浏览器地址前确认是否反映当前交互，优先用页面分享功能，并记录日期/运行 |
| Next 页面与路由 | `cachedQuery` 默认使用 `unstable_cache`，将函数源码计入键，页面与路由标签分开，可共享最近一次解码对象。大对象可选 Blob 模式，同一进程按路径合并在途请求。紧凑派生值单独缓存。见 [api-cache.ts L274-313](../InferenceX-app/packages/app/src/lib/cache/api-cache.ts#L274-L313)、[api-cache.ts L315-366](../InferenceX-app/packages/app/src/lib/cache/api-cache.ts#L315-L366) | 合并仅覆盖同实例。缓存键必须包含所有会改变结果的参数，复用已解码对象时调用方须避免原地修改 |
| HTTP/CDN | 常规响应浏览器 60 秒、共享缓存 86,400 秒，允许再用 86,400 秒陈旧内容并后台刷新，夹具为 `no-store`。失效按标签和 Blob 代际处理。立即失效与正常刷新有不同语义。见 [api-cache.ts L396-421](../InferenceX-app/packages/app/src/lib/cache/api-cache.ts#L396-L421)、[api-cache.ts L442-465](../InferenceX-app/packages/app/src/lib/cache/api-cache.ts#L442-L465) | 刷新浏览器只处理一部分缓存。可分别记录数据库、原始端点、视图、浏览器的版本标记定位陈旧层 |
| 大对象与传输 | 协商 br/gzip/identity，支持条件响应和流式发送。日志、请求轨迹和遥测采用专用读法。见 [api-cache.ts L485-514](../InferenceX-app/packages/app/src/lib/cache/api-cache.ts#L485-L514)、[api-cache.ts L655-680](../InferenceX-app/packages/app/src/lib/cache/api-cache.ts#L655-L680)、[api-cache.ts L825-836](../InferenceX-app/packages/app/src/lib/cache/api-cache.ts#L825-L836) | 较小传输体积不保证查询扫描量小。点详情和批量图表应分别测延迟、内存与冷启动 |

## 5. 核心统计口径与可手算示例

以下数值例子均为演算，不代表线上硬件的实测。

### 5.1 AgentX 全响应延迟与交互速率

`fullResponseItlSample` 跳过请求错误和显式非 profiling 阶段，优先使用正的显式整段 ITL，否则要求输出长度 ≥2。解码时长依次取显式值、请求结束减开始再减 TTFT、HTTP 时长减 TTFT，统一换算成秒。`ITL = decode_duration / (OSL − 1)`。样本量为零时返回空补丁，非法 JSON 行被跳过。正值样本排序后计算均值、median、P75/P90/P95/P99/P99.9，交互速率用对应 ITL 统计量的倒数。整段字段存在时覆盖普通 ITL/交互速率别名。见 [full-response-interactivity.ts L32-43](../InferenceX-app/packages/db/src/etl/full-response-interactivity.ts#L32-L43)、[full-response-interactivity.ts L64-102](../InferenceX-app/packages/db/src/etl/full-response-interactivity.ts#L64-L102)、[full-response-interactivity.ts L104-142](../InferenceX-app/packages/db/src/etl/full-response-interactivity.ts#L104-L142)、[full-response-interactivity.ts L154-169](../InferenceX-app/packages/db/src/etl/full-response-interactivity.ts#L154-L169)。

**解读。** 请求总时长 2.5 s、TTFT 0.5 s、OSL 101，得到 20 ms/token、50 token/s/user。两个请求分别为 10 与 30 ms/token 时，均值 ITL 的倒数为 50，各请求速率的均值约 66.7。结果中的 P90 交互速率表示较慢侧延迟分位对应的速度。该值与对逐请求速度直接取 P90 有不同定义。流式读取 JSONL 仍保存有效样本再排序，精确分位数需要 O(n) 存储和通常 O(n log n) 排序。解析错误与被排除请求会改变样本总体，应单列有效数、失败数和 OSL<2 的数量。

### 5.2 P/D 分离的吞吐分母

`perPoolThroughputPatch` 要求两个池数量为正、原始值合法、没有保存过原分母字段，且 `|(input + output)/total − 1| ≤ 0.001`。P 为 prefill 芯片数，D 为 decode 芯片数，分池值分别乘 `(P+D)/P` 和 `(P+D)/D`。总吞吐仍以全部芯片为分母，原输入/输出值保存在 `*_per_total_gpu`。只对 agentic 且拓扑满足条件的行适用。以 P=2、D=6 为例，全机每卡输入 200、输出 75、合计 275 token/s，分池后是输入每 prefill 卡 800、输出每 decode 卡 100。两个数字直接相加无法复原全机每卡吞吐，须按 2/8 和 6/8 加权。对称池且缺少 worker 数时启发式无法证明分池有效，系统保留原值。见 [disagg-throughput.ts L11-16](../InferenceX-app/packages/db/src/etl/disagg-throughput.ts#L11-L16)、[disagg-throughput.ts L41-61](../InferenceX-app/packages/db/src/etl/disagg-throughput.ts#L41-L61)、[disagg-throughput.ts L81-119](../InferenceX-app/packages/db/src/etl/disagg-throughput.ts#L81-L119)。

### 5.3 Pareto 前沿、档位插值与 TCO 排名

- `globalParetoFrontier` 过滤非有限值，通过符号统一最大化/最小化方向，按首轴和次轴排序，仅保留比已见最优次轴更严格改善的点，最后按 x 升序。通常 O(n log n)，相同坐标仅保留一个代表。若两个轴均最大化，(50,200) 支配 (40,190)，与 (70,150) 互不支配。改变筛选集合、分母或坐标方向会改变前沿。见 [pareto-frontier.ts L6-25](../InferenceX-app/packages/app/src/lib/charts/pareto-frontier.ts#L6-L25)、[pareto-api.ts L138-163](../InferenceX-app/packages/app/src/lib/api/pareto-api.ts#L138-L163)。
- `tco-feed` 按工作负载和硬件汇集不同框架、精度、spec、disagg 的前沿。固定长度优先使用存储的 median 交互速率，缺失时取 `1/median_itl`。档位低于最小 x 时使用端点，高于最大 x 时给零并标 `unreachable`。区间内采用单调斜率和 Hermite 插值，再限制在吞吐取值范围内，返回 `is_interpolated`、证据日期、前沿范围和点数。精确命中结点也可能带有 `boundary = interpolated`，应结合布尔值判读。见 [tco-feed.ts L256-319](../InferenceX-app/packages/app/src/lib/calculator/tco-feed.ts#L256-L319)、[tco-feed.ts L321-352](../InferenceX-app/packages/app/src/lib/calculator/tco-feed.ts#L321-L352)。
- 默认档位 30/50/75/100 token/s/user，权重 0.35/0.40/0.20/0.05，工作负载 1024×1024 与 8192×1024，α=0.25。对每个覆盖完整的工作负载 w，先按档位权重平均输出吞吐，再乘 `(1 + α × ISL/OSL)`，按工作负载权重混合，除以已覆盖权重和。缺失整个负载会重新归一化，同一负载中不可达的档位记零。两张卡的分数可能来自不同的负载组合。α 是输入 token 的相对价值假设。默认 α 将两组场景分别乘 1.25 和 3.0，因此权重对排名可能很敏感。见 [tco-feed.ts L99-115](../InferenceX-app/packages/app/src/lib/calculator/tco-feed.ts#L99-L115)、[tco-feed.ts L453-514](../InferenceX-app/packages/app/src/lib/calculator/tco-feed.ts#L453-L514)。
- 用户 GPU 小时价折算 `$/百万 token = $/卡时 × 10⁶ / (token/s/卡 × 3600)`。应明确是总 token 或输出 token、小时价覆盖哪些设施成本、利用率是否可持续。图表的部分路径将无效吞吐对应成本设为 0，硬件规格表也有兜底逻辑，不能直接将空值或零解释为免费。见 [utils.ts L51-73](../InferenceX-app/packages/app/src/lib/shared/utils.ts#L51-L73)、[constants.ts L36-53](../InferenceX-app/packages/app/src/lib/catalog/constants.ts#L36-L53)。

### 5.4 PowerX 的测量边界

代码区分 GPU 板卡实测、GPU TDP、设施预配、IT 建模和设施建模。IT 包括 GPU 与估计的主机/网络份额，设施再乘 PUE。预配每输出 token 能量用 `每卡预配 W × 分配卡数 / 总输出 token/s`，建模能量由板卡实测 J/token 乘 `建模 W / 板卡实测 W`。遥测、拓扑或硬件覆盖不足时部分字段省略。`GPUs/MW = 10⁶ / 每卡 IT 瓦数` 只回答 IT 电力规模，未含部署冗余、机架装载与场地制约。界面出现“整体实测”时须核对 basis 标签与估计部分。见 [power-basis.ts L18-63](../InferenceX-app/packages/app/src/lib/power/power-basis.ts#L18-L63)、[power-basis.ts L84-90](../InferenceX-app/packages/app/src/lib/power/power-basis.ts#L84-L90)、[power-basis.ts L194-225](../InferenceX-app/packages/app/src/lib/power/power-basis.ts#L194-L225)、[power-basis.ts L236-295](../InferenceX-app/packages/app/src/lib/power/power-basis.ts#L236-L295)。

## 6. 独立产品与次级调用链

| 模块 | 具体做法 | 能回答的问题与适用边界 |
|---|---|---|
| 比较、历史、排名 | 同服务水平比较按来源分组构造比较曲线。历史前沿以日期为单位构建，再计算覆盖份额、面积和软件收益。见 [equal-service-comparison.ts L182-207](../InferenceX-app/packages/app/src/components/inference/utils/equal-service-comparison.ts#L182-L207)、[frontier-history-core.ts L503-525](../InferenceX-app/packages/app/src/components/trends/frontier-history-core.ts#L503-L525)、[frontier-history-core.ts L546-611](../InferenceX-app/packages/app/src/components/trends/frontier-history-core.ts#L546-L611) | 同并发可能有不同用户速度。同服务水平更贴近 SLO。前沿由多种配置构成，面积依赖横轴域，增益不能自动归因于某个提交 |
| 经济模型、容量规划 | 利润估计检查插值范围、成本、功率和 token 配比，按卡时或 GW 年折算。`利润 = 小时收入 × 卡时 × 利用率 × (1 − 分成率) − 每卡时 TCO × 卡时`。缺少适用条件返回明确的跳过原因。首 token 限制、机群与生命周期各有专用计算。见 [profit-estimator.ts L290-342](../InferenceX-app/packages/app/src/components/calculator/profit-estimator.ts#L290-L342)、[计算器模块](../InferenceX-app/packages/app/src/components/calculator/) | 低利用率缩小收入，成本项仍计全部卡时。采购测算应自填价格与流量情景，避免把模型毛利当已实现收入 |
| 前缀缓存 | 读取服务器 GPU、CPU 与 external 命中率。优先用 CPU 作为主机份额，缺时使用 external。TRT 开启卸载时采用合并口径。份额限制在有效区间，同时保留未裁剪的总量，全部缺失返回 null。见 [cache-reuse.ts L31-66](../InferenceX-app/packages/app/src/components/calculator/cache-reuse.ts#L31-L66) | 可分析缓存落在哪一层。理论复用、实测命中与可计费折扣是三个问题，采集节点与框架不同会影响计数可比性 |
| AgentX 详情与流量浏览器 | AgentX 的轨迹明细可查请求时间线、分布、驻留长度与服务器指标。[流量浏览器](../InferenceX-app/docs/agentic-workload-explorer.md) 另读 ProxyTrace 匿名副本，冻结窗口为 **2026-06-08 20:12:49 至 2026-09-26 08:07:23 UTC**。副本冲突 40001 最多重试三次。见 [as-of.ts L1-9](../InferenceX-app/packages/db/src/proxytrace/shared/as-of.ts#L1-L9)、[api.ts L19-35](../InferenceX-app/packages/app/src/lib/agentic-workload-explorer/api.ts#L19-L35) | 前者是基准回放，后者是观察流量。最新页面可以展示数月前窗口，单一匿名样本不能代表所有编码智能体 |
| 评估、可靠性、复现 | 分数和逐题样本分开存取。可靠性读 `run_stats` 的硬件、日期、成功数和总数，只联结最新尝试。复现接口从保存的日志与启动文件分组提取配方、worker 指纹和客户端命令。见 [evaluations.ts L34-53](../InferenceX-app/packages/db/src/queries/evaluations.ts#L34-L53)、[reliability.ts L10-19](../InferenceX-app/packages/db/src/queries/reliability.ts#L10-L19)、[reproduce.ts L58-107](../InferenceX-app/packages/db/src/queries/reproduce.ts#L58-L107) | 最新尝试成功占比无法等同于首次成功率、设备寿命或在线可用性。复现材料缺失时只能追到已记录的事实，仍需要相应镜像、模型和硬件 |
| CollectiveX | 专用迁移和上传流程，读取中性数据文档，汇总 requested、terminal、measured、unsupported、failed，另分 swap 与 KV 计数。见 [reader.ts L402-425](../InferenceX-app/packages/db/src/collectivex/reader.ts#L402-L425)、[reader.ts L538-563](../InferenceX-app/packages/db/src/collectivex/reader.ts#L538-L563) | 集合通信、交换及支持矩阵需要看请求分母和状态，未支持的 case 没有性能测量值 |
| OperatorX | 规范化算子类型、硬件与参数，以 case 身份对齐不同 runner，跨来源构建比较，另有比较和时间线缓存。见 [compare.ts L1-24](../InferenceX-app/packages/db/src/operatorx/compare.ts#L1-L24)、[compare.ts L174-216](../InferenceX-app/packages/db/src/operatorx/compare.ts#L174-L216)、[算子存储](../InferenceX-app/packages/db/migrations-operatorx/) | 对齐算子参数与后端才可比较时间。单算子改进无法直接推导端到端吞吐，合并结果也可能来自多个版本 |
| µBenchX | 加载静态微基准数据，区分核心类型、启动模式和 die 分组，统计组内/组间访问数据，另有 SM–L2 与带宽可视化。见 [core-memory-profiles.ts L1-36](../InferenceX-app/packages/app/src/components/ubenchx/core-memory-profiles.ts#L1-L36) | Ascend 核心剖面中的单位是 SYS_CNT ticks，缺少计数频率时不宜换算时间。静态样本有独立采集时间和 SKU |
| VideoGenX | 遍历视频工件目录，跳过重复与过期项，结合发布批准并生成回执，未找到或全部未发布会报错，多工件异常聚合。质量证据有独立可信来源读取路径。见 [video-publication.ts L14-60](../InferenceX-app/packages/app/src/lib/video/video-publication.ts#L14-L60)、[video-quality.ts L39-82](../InferenceX-app/packages/app/src/lib/video/video-quality.ts#L39-L82) | 同一产物的性能和质量可能分别到达。缺少对应质量证据时性能结果仍需单独标注，视频运行来源也应单列 |
| 展示、内容与发现 | D3 组件划分坐标、图层、缩放、触摸、提示框与导出，提供 LTTB 降采样。目录与硬件页面共享型号映射，模型、对比和榜单有可检索页面，另有嵌入、博客、白皮书、术语、中文路由、分析事件和可选主题。见 [downsample.ts L1-25](../InferenceX-app/packages/app/src/lib/d3-chart/downsample.ts#L1-L25)、[组件目录](../InferenceX-app/packages/app/src/components/)、[路由目录](../InferenceX-app/packages/app/src/app/) | 视觉抽样用于交互，统计应回到原始点。新闻稿、静态规格与数据库实时查询具有不同时间范围 |

### 6.1 MCP、技能与 API 消费者

MCP 入口通过 stdio 连接 SDK，注册 `get_overview`、`list_hardware`、`list_models`、`list_configs`、`get_latest_benchmarks` 和 `query_sql` 六个工具。前四个解释 schema 或列举实体，列表从 `configs` 取 distinct。最新点工具可选维度、指标与排序，默认限制 200 行，上限 5,000，结果带截断信息。自定义查询有 5 秒应用侧等待上限与结果截断。调用方应在只读连接上运行，检查截断后再算统计。注意 `get_overview` 描述数据模式，与网站 overview 的经济矩阵含义不同。见 [mcp.ts L1-6](../InferenceX-app/packages/mcp/src/mcp.ts#L1-L6)、[server.ts L19-26](../InferenceX-app/packages/mcp/src/server.ts#L19-L26)、[server.ts L99-124](../InferenceX-app/packages/mcp/src/server.ts#L99-L124)、[server.ts L163-203](../InferenceX-app/packages/mcp/src/server.ts#L163-L203)、[server.ts L249-264](../InferenceX-app/packages/mcp/src/server.ts#L249-L264)、[server.ts L359-395](../InferenceX-app/packages/mcp/src/server.ts#L359-L395)。

技能包版本 1.2.0，发布 CLI 与安装器两个可执行入口，打包五类技能。API 技能负责检索与证据封装，其余面向通用问答、图表、表格和 PR 改进分析。打包前更新完整性信息，合约检查、发布与安装恢复分别有脚本和测试。与 MCP 直连库相比，CLI 的证据来自发布端点，应核查服务版本、查询参数和响应日期。见 [package.json L1-4](../InferenceX-app/packages/skills/package.json#L1-L4)、[package.json L25-43](../InferenceX-app/packages/skills/package.json#L25-L43)、[校验与发布脚本](../InferenceX-app/packages/skills/scripts/)、[公开 API 与技能工作流](../InferenceX-app/.github/workflows/check-skills-api.yml)。

### 6.2 影响面最大的共享模块

在 3,023 个 JS/TS 系列文件的语法树上，对非测试来源按直接引用文件对去重，识别到 8,981 对可解析仓内依赖。`constants/src/index.ts` 被 265 个文件直接引用，`use-locale.ts` 248、`analytics.ts` 245、`i18n.ts` 237、`shared/utils.ts` 197。共享常量与国际化是高影响面模块，变更时应覆盖 UI、服务端投影和导出端。该统计含类型引用，不能推断运行时调用频次。附录逐项列出 121 个路由处理文件、40 个迁移（主库 29、CollectiveX 7、OperatorX 4）、22 个工作流及模块依赖，便于评估改动会影响哪些产品。

## 7. 反面证据、限制与务实建议

| 优先级 | 可复核的风险 | 建议与验收标准 |
|---|---|---|
| P0 | 图上有效点是经过映射、发布、曲线替换和筛选后的子集。缺点可能源自未测、失败、未映射、整线替换、缺少功率或不可达 | 导出点时携带原始运行/尝试、快照运行、配方、镜像、芯片分母与缺失原因。从同一运行抽点，逐层对齐工件、DB、原始 API、视图与 UI，差异须能归因为预期变换 |
| P0 | 不同版本存在 ITL 别名与吞吐分母迁移，等数量分池的历史记录可能缺拓扑证据 | 保存上游原始字段，明确标注转换版本及分母。取固定长度、agentic、P/D 对称和非对称各一例，核对分池加权还原总量与 OSL 边界 |
| P1 | 不同硬件可覆盖不同工作负载，默认估值权重与跨精度前沿影响排名。有效发布点通常不附重复实验置信区间 | 先对齐可比较场景、质量阈值、软件版本和覆盖集合，再列交集排名、缺失原因、插值占比与价格/α 敏感性。针对关键配置另做跨运行重复实验，报告波动 |
| P1 | 大对象与多层缓存使 DB 已写入、页面仍显示旧数据成为可能。预热成功未必覆盖所有参数组合 | 将来源版本加入响应元数据，使用固定点 ID 比较发布前后数据库、冷/热 API 和新浏览器读取。对回填、撤回、追加分别验证 |
| P1 | 功率模型部分依赖主机、网络、PUE 和硬件覆盖，现场能耗可能不同 | 同时报告 GPU 实测、IT 建模、设施建模与 PUE，按拓扑记录验证覆盖率。现场测量与推断单列，保留空值 |
| P2 | 文档更新滞后，中文 README 要求 Node 24/Bun 1.3.14 并称使用 Vitest。实际清单要求 Node ^26.13.1/Bun ≥1.4.0，固定 Bun 1.4.4。App 运行器明确采用 bun:test 双轮 | 从 package.json 自动生成工具链表，以 CI 入口为准。证据见 [README_zh.md L36-40](../InferenceX-app/README_zh.md#L36-L40)、[README_zh.md L125-134](../InferenceX-app/README_zh.md#L125-L134)、[package.json L95-102](../InferenceX-app/package.json#L95-L102)、[test-unit.ts L1-26](../InferenceX-app/packages/app/scripts/test-unit.ts#L1-L26) |

**置信度与决策界限。** 对当前提交的 SQL 选择规则、单位换算、默认权重和本地测试结果置信度高。对生产流量覆盖、缓存命中率、发布时延与独立数据库状态缺少实测。关于排名外推、锁争用与收益偏差是【推测性观点】，其量级依赖工作负载，未将其视为已发生故障。本报告未引入依赖行业共识才能成立的定量结论。

## 8. 直接执行源码的对照实验

【已证实事实】在独立副本中直接导入提交里的 TypeScript 函数，输入为本研究构造的合成样本。脚本不会读取生产数据。每个结论有断言并保存原始输出。见 [复算脚本](tools/app_metric_probe.ts) 与 [输入及结果](index/app-metric-results.json)。下列例子刻画算法行为，与任何真实芯片的优劣无关。

| 问题 | 输入与观察 | 解释 |
|---|---|---|
| 只有两个前沿点时，中点是多少？ | (用户速度, 吞吐) 为 (40,200)、(60,100)。30、40、50、70 档依次得到 **200、200、140.625、0**。40 精确命中，50 标为插值 | 30 钳制，70 不可达。两点割线斜率为 −5，首端斜率按 `(3s−0)/2` 得 −7.5，末端使用已更新的首端按 `(3s−m₀)/2` 得 −3.75。Hermite 在 t=0.5 得 `150 + (20/8)×(−7.5+3.75) = 140.625`，比线性中点低 6.25%。见 [interpolation.ts L67-93](../InferenceX-app/packages/app/src/components/calculator/interpolation.ts#L67-L93)、[interpolation.ts L116-129](../InferenceX-app/packages/app/src/components/calculator/interpolation.ts#L116-L129) |
| 覆盖差异能反转排名吗？ | 只取 50 档。A 仅覆盖 8192×1024，输出吞吐 100。B 同时覆盖长短两种负载，各 110。负载等权、α=0.25 时 **A 300 > B 233.75**。只比较共同长负载时 **A 300 < B 330**。双负载 α=0 时 A 100 < B 110 | A 仅以长负载的 3 倍系数计分，B 得分为 `110×(3+1.25)/2`。即使 B 在共同负载上严格更好，已覆盖权重归一化仍可改变排序。发布综合排名时宜同步展示交集分数与缺失矩阵 |
| 重复校正是否翻倍？ | 2P+6D、总分母输入 200 输出 75，实得 800 与 100，带原分母字段再次调用返回 null | 与第 5.2 节演算一致，校正保留旧值作为已处理标记 |
| 交互速率的平均值口径如何？ | 输入两条显式整段 ITL 为 10、30 ms 的 profile，实际 `mean_intvty = 50` | 确认整段 ITL 的平均值取倒数，不能用逐请求速度的平均值替代 |
| 替换曲线折叠哪些键？ | 同一模型/硬件下，把 spec 从 off 改为 mtp、disagg 从 false 改为 true。agentic 作用域键保持相同，固定长度作用域键变化 | 实测 TS 共享实现与迁移的维度定义相符。见 [benchmark-curve.ts L14-28](../InferenceX-app/packages/constants/src/benchmark-curve.ts#L14-L28) |

【推测性观点】两点端点斜率的非对称性足以影响稀疏扫描的估值。是否需要更改算法取决于产品想承诺的插值定义。在修改之前，可以按真实前沿点数分层，比较两点情形的当前分数、线性分数和临近实测值，观察是否改变决策，并为确认的定义添加明确的两点回归测试。

## 9. 本地验证结果与复现

**最终结果为 15,405 个测试通过、3 个跳过、0 个失败，两个 TypeScript 检查均通过。** 这是五个工作区的单元测试结果之和，包含 PGlite 数据库和 jsdom 组件测试。未覆盖生产 PostgreSQL、Vercel CDN、真实 GPU 或完整发布流程。

环境为 macOS arm64、Bun 1.4.4、Node 26.13.1。在临时目录装锁定依赖，命令使用 `bun install --frozen-lockfile --ignore-scripts`，跳过依赖安装钩子，避免改动源码克隆。正式测试前把副本全部 4,143 个跟踪内容按 Git blob 哈希与固定提交比对，差异 0 个。运行命令、输出摘要与早期超时保留在 [测试记录](tools/app-tests.txt)。[复算脚本](tools/verify_app.sh) 使用固定提交导出临时源码，依次运行同类命令。已实跑表中命令与指标探针，并对整合后的 shell 脚本做语法检查。

| 检查 | 通过 | 跳过 | 失败 | 覆盖解释 |
|---|---:|---:|---:|---|
| constants | 87 | 0 | 0 | 7 个文件，注册表、键与曲线作用域 |
| mcp | 25 | 0 | 0 | 1 个文件，模拟查询与工具返回契约 |
| db | 1,841 | 0 | 0 | 140 个文件，含迁移、PGlite 查询、发布状态与摄取。运行器预构建迁移模板，再按 CPU 数约三分之一并行，见 [test-unit.ts L1-19](../InferenceX-app/packages/db/scripts/test-unit.ts#L1-L19) |
| skills | 399 | 0 | 0 | Node 内置 test，涵盖 API 证据、技能安装与恢复 |
| app，无 DOM | 11,609 | 3 | 0 | 540 个文件。跳过项要求外部 H3 视频原始工件，分别见 [bundle.test.ts L96-101](../InferenceX-app/packages/app/src/components/video-benchmark/bundle.test.ts#L96-L101)、[serving.test.ts L101-106](../InferenceX-app/packages/app/src/components/video-benchmark/serving.test.ts#L101-L106)、[tradeoff.test.ts L255-260](../InferenceX-app/packages/app/src/components/video-benchmark/tradeoff.test.ts#L255-L260) |
| app，jsdom | 1,444 | 0 | 0 | 191 个文件，使用 DOM 预载，验证组件行为 |
| `bun run typecheck` | 2 轮通过 | — | 0 | 根和 App 分别检查 2,933 和 2,679 个文件，集合可能重叠 |

**经过的纠正。** 首轮副本尚未补齐全部静态资源，三个资源存在性断言失败。补齐并核对哈希后，默认超时的并行工作区试跑仍有 App 3 个、DB 2 个超时。本机当时负载较高。最终对 App 和 DB 改用 `test:unit --timeout=30000`，按工作区顺序执行，保留各包内部并行，未改变断言和测试集合，其余三个包用默认阈值。因此最终通过说明功能断言满足，不保证默认 5 秒在相同负载下稳定通过。依赖原始视频工件的 3 个跳过项与早期失败项不同。

**高价值回归用例。** [published-benchmark-state.test.ts L107-146](../InferenceX-app/packages/db/src/queries/published-benchmark-state.test.ts#L107-L146) 按写入顺序检查增量状态与全量重算一致，包含普通运行转追加的场景。[tco-feed.test.ts L111-129](../InferenceX-app/packages/app/src/lib/calculator/tco-feed.test.ts#L111-L129) 和 [tco-feed.test.ts L425-434](../InferenceX-app/packages/app/src/lib/calculator/tco-feed.test.ts#L425-L434) 覆盖钳制、不可达和计分。`bun run typecheck` 检查类型边界，不检验生产数据键的真实覆盖。Cypress、生产构建和公开 API 线上一致性在本次验证范围之外。后续如需闭环，应在隔离预发布库中摄取一组保留原始工件的运行，对照冷/热视图和页面导出结果。

```bash
# 在 inferenceX-pro 目录执行，需要预先备好对应版本的 Bun 与 Node
bash reports/tools/verify_app.sh "./InferenceX-app"
```

[查看全部模块、路由、迁移与工作流](InferenceX-app-map.md) · [检索逐文件源码索引](index/index.html) · [App 文件记录](index/InferenceX-app.jsonl)
