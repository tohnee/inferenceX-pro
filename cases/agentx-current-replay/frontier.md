# 两个历史测点还能进入当前算法选出的图表前沿吗

[返回总报告](README.md) · [打开交互散点图](frontier/explore.html) · [逐场景结果](frontier/outcomes.json) · [全部竞争点的坐标与标记](frontier/projections.json.gz) · [公开对照的 URL、时间和摘要](frontier/public/http.json)

**【已证实事实】固定旧工件，两点都能进入前沿。重新选择完整批次，只有 #439301 仍以原测量入选，#440062 被更新的重试替换。** 用 2026-12-05 的 App 默认分支代码，将原工件重新入库后放回原日期的完整竞争集合，`#439301` 与 `#440062` 均通过 **系列内 Pareto 前沿** 和 **每 SKU 最佳系列** 两项筛选。把同一工件的 `metadata.submission_valid` 分别设为 `false`、`true`、删除字段，各次查询返回的点集、坐标和筛选标记一致。用当前代码重新聚合原工件也得到相同坐标。**保留原测量日期而查询最新曲线时，两者都未入选。** 此时两个旧 ID 都已被同系列后续运行替换。要判断布尔标记是否有效，必须固定日期与竞争集合。

## 1. 按历史日期回放，两个测点都过了两项筛选

模型组 GLM-5.2/5.3，场景 Agentic Traces，横轴 P90 用户速度，纵轴每芯片总吞吐。按 `date` 查询**截至该日**每条系列最新的完整运行，纳入更早日期仍有效的竞争系列。只选 GPU 基础型号与精度，开放全部框架、配置和并发，设置 `best=true&optimal=true`。另作精确运行、全部硬件、API 默认参数及最新曲线对照。所有查询均未使用 `unofficialrun`。

| 固定历史工件 | [#439301](https://inferencex.semianalysis.com/zh/infx/inference/agentic/439301) | [#440062](https://inferencex.semianalysis.com/zh/infx/inference/agentic/440062) |
|---|---:|---:|
| 日期 / [来源运行](frontier/public/http.json) | 2026-08-08 / [31229823255](https://github.com/SemiAnalysisAI/InferenceX/actions/runs/31229823255) | 2026-08-19 / [31765309673](https://github.com/SemiAnalysisAI/InferenceX/actions/runs/31765309673) |
| SKU、精度、框架 | MI325X FP8 SGLang | MI355X FP4 ATOM |
| 并发 / TP | 2 / 8 | 8 / 4 |
| 截至当天，模型组 AgentX 查询返回点数 | 17 | 47 |
| 限定 SKU 和精度，不限框架 | 7（SGLang） | 17（ATOM 7、SGLang 10） |
| 开启两项筛选 | 3 个，包含原测量 | 6 个，包含原测量 |
| 历史工件的 P90 ITL（秒） | 0.04828 | 0.01430 |
| 原坐标与现行 GET 坐标 x（tok/s/user） | 20.712510356255176 | 69.93006993006993 |
| 原坐标与现行 GET 坐标 y（tok/s/chip） | 778.46172 | 10015.67539 |
| 仅更改标记，按 false / true / 删除字段排列 | 保留 / 保留 / 保留 | 保留 / 保留 / 保留 |

**#439301 的取舍很直观。** `#439298` 吞吐较高但速度较低（16.787、813.031），`#439299` 速度较高但吞吐较低（27.086、688.241）。目标在这两个点之间。该 SKU 当日只有一个系列，系列天然入选，7 个并发点中 3 个进入前沿。

**#440062 经历了真实的框架竞争。** ATOM 有 6 个系列内前沿点，SGLang 有 5 个。按正式算法从大到小的 x 顺序累加 `x × 本次 y 相对之前覆盖的增量`，独立复算 ATOM 的面积为 1,168,536.659，SGLang 为 780,849.841。前者胜出，双筛后保留 `#440061/62/64/65/66/67`。面积只用于同 SKU 的曲线排序。**跨 GPU 的全局非支配集合是另一个问题。** 例如截至各自日期，B300 的 `#439192`（150.491、8131.688）在两轴都超过 `#439301`，GB300 的 `#439925`（86.505、23267.054）在两轴都超过 `#440062`。图表仍能显示这两个 AMD 测点，因为前沿按系列和 SKU 判定。

## 2. 固定工件、重新聚合与完整批次分别回答什么

| 本地输入 | 变更范围 | #439301 的历史前沿 | #440062 的历史前沿 |
|---|---|---|---|
| [固定原工件入库](pipeline/database.json) | 把重新入库的目标行替回原槽位，同 run 的其他点以及其他 run 均保留 | 三态均保留 | 三态均保留 |
| [重新聚合后入库](pipeline/regenerated.json) | 从相同原始请求与摘要再次构建聚合，只替换目标行 | 三态均保留 | 三态均保留 |
| [完整批次重新选择](pipeline/selectedRuns.json) | 移除原运行整批旧点，放入当前工件选择与入库代码从该 run 返回的全部行 | 三态均保留原测量并进入前沿 | 三态均改选重试，旧测量退出，新测量进入前沿 |

**#440062 的替换发生在工件选择阶段。** 两件不同的原始摘要在同一来源运行对应相同的 MI355X、ATOM、FP4、TP4、并发 8、offload 配置。只改旧摘要标记时，整批模式在三态下均选了较新工件。两条测量都能构成此前日期的系列内前沿。新工件的 ATOM 系列面积为 1,183,728.576，仍高于竞争 SGLang，双筛后仍有 6 个点。新值不能归给生产 ID `#440062`。该替换解释了为什么今天整批处理无法重现旧值，其中没有证据表明布尔标记发挥了拦截作用。

| 来源运行 31765309673，同槽位 | 发布记录 #440062 的原测量 | 整批回放选到的新测量 |
|---|---:|---:|
| [原始摘要工件](pipeline/inventory.json) / 聚合工件 ID | [9210205845](upstream/archives/9210205845.zip) / 9210205002 | [9211896755](pipeline/archives/9211896755.zip) / [9211895828](pipeline/archives/9211895828.zip) |
| 原始工件创建时间（UTC） | 08-14 06:37:13 | 08-14 07:51:52 |
| 工件本来的标记 | false | true |
| 完成请求 / 时长（秒） | 842 / 2401.23881 | 1046 / 3608.22158 |
| 输入 / 生成 token 总量 | 112,439,468 / 704,779 | 156,309,841 / 1,130,257 |
| x / y | 69.930070 / 10015.67539 | 74.294205 / 9651.09687 |

`#439301` 整批重新选择后，7 个点的投影与原视图一致，目标的 130 个完成请求、3675.18519 秒时长及 token 总量均吻合。它提供了**即使不单独指定旧件，当前代码仍可让标记为 false 的原测量进入正式图表前沿**的本地实例。

针对每个入库方法，先对照配置、精度、并发、offload 和 recipe 识别槽位，再用测量时长、完成请求数、输入和生成 token 总量辨认是否仍是原测量。原点 ID 只用于跨系统对照，临时数据库新分配的主键不会自动等于生产主键。整批中未能与原测量对应的行使用 9000000 起的模拟 ID，避免把重试的坐标记到历史 ID 上。没有向生产写入任何数据。

## 3. 当前代码、最新曲线与默认视图的区别

| 时间和参数 | #439301 | #440062 |
|---|---|---|
| 原日期，模型组全部 GPU、FP4+FP8、总吞吐，两项筛选 | 出现，模型组共 12 点 | 出现，模型组共 32 点 |
| 原日期，仅指定模型与 AgentX 场景，其他按视图 API 默认 | 出现，横轴 P90、纵轴每美元 token 数 | 出现，横轴 P90、纵轴每美元 token 数 |
| 无日期，固定总吞吐、SKU 与精度，关闭两项筛选 | 原 ID 不在 SQL 结果中 | 原 ID 不在 SQL 结果中 |
| **反事实**，让原批次在采集日排最新，限定原 SKU 与精度、总吞吐，两项筛选 | 保留，通过两项筛选 | 系列内前沿仍保留，SKU 最佳改由 `mi355x_mooncake-atom` 获得 |

**逐日解释。** 在模型组 49 个有新 AgentX 数据的日期中，从两个测量日开始逐个执行正式查询。按照当前代码回放，`#439301` 直到 9 月 22 日同系列被更新才退出 SQL 截面。`#440062` 在 9 月 13 日仍处于 ATOM 前沿，同日 SGLang 成为 MI355X 最佳系列，令目标不再通过双筛。9 月 19 日 ATOM 发布新曲线，旧点退出 SQL 截面。见 [transitions 明细](frontier/outcomes.json)。无日期查询返回 171 个模型组 AgentX 点，两个旧 ID 均不在其中。历史记录仍可由日期或精确运行查询读到。

**“默认”须说明入口。** `/views/inference` 只传模型时默认场景为固定 8k/1k，需显式选择 Agentic Traces。选择 AgentX 后默认 P90、两项筛选开启、纵轴 `y_tokensPerDollarH`，与此处的总吞吐视图不同。历史两日未传精度也解析为 FP4+FP8。最新 API 自动精度只选 FP4，网页的 GLM AgentX 精度预设是 FP4+FP8，故另测显式 FP4+FP8 的模型组视图。以上涉及当前代码查历史日期，不推断发布当日用户浏览器的初始选项。

**反事实单列。** 为回答“若同样的性能今天刚发布”，将历史同 run 全部点的测量日期和 run 排序时间置于 2026-12-05 23:59:59 UTC，其他运行保持不变，再执行无日期 GET。这样会替换同系列现有批次。该实验模拟排序条件，只能说明给定竞争数据时筛选如何响应，不构成新的 GPU 测量或实际发布日期。此时 `#439301` 在显式 FP8 下保留，若让 API 自动选 FP4 则不出现。`#440062` 的线内前沿和 SKU 胜者分离。将这项实验与原日期查询分开，能够隔离曲线新旧顺序的影响。

## 4. 正式代码与复现

1. **竞争集合。** [线上历史接口](https://inferencex.semianalysis.com/api/v1/benchmarks/history?model=glm5.2&benchmarkType=agentic_traces) 返回 549 个物理点、75 个工作流，覆盖 [同一展示名的两个模型键](https://github.com/SemiAnalysisAI/InferenceX-app/blob/3aa13aded9b8636c8c1ef3594f8a75303415ee7f/packages/constants/src/models.ts#L260-L270)。未观察到跨 run 携带的旧点。再取两个历史日期、精确 run 和最新截面的完整 `/benchmarks` 行，恢复 `history` 接口省略的延迟统计。仅从已有公开记录重建竞争数据，未批量重新执行其他 GPU 工作负载。还原 config、运行、公开测量行，保留原日期和运行开始时间。无法从行得知的 workflow conclusion 用非空占位值 `published` 表示公开资格，未推断真实作业成功状态。6 个未展示来源 URL 的运行，其编号来自 [公开 reproduce 元数据](frontier/public/anonymous-runs.json)。两个目标历史日期前没有这类运行。
2. **数据库查询。** 在独立 PostgreSQL 17.11 集群执行 App 的 29 个正式迁移，由 [曲线行触发器](https://github.com/SemiAnalysisAI/InferenceX-app/blob/3aa13aded9b8636c8c1ef3594f8a75303415ee7f/packages/db/migrations/023_benchmark_curve_run_lines.sql#L22-L68) 和 [事务提交时的发布触发器](https://github.com/SemiAnalysisAI/InferenceX-app/blob/3aa13aded9b8636c8c1ef3594f8a75303415ee7f/packages/db/migrations/028_published_benchmark_state.sql#L180-L205) 生成发布状态。AgentX [曲线的替换范围](https://github.com/SemiAnalysisAI/InferenceX-app/blob/3aa13aded9b8636c8c1ef3594f8a75303415ee7f/packages/db/migrations/014_agentic_curve_snapshots.sql#L1-L17) 包含模型、硬件、框架、精度和场景，合并同一曲线内的多种 offload 与拓扑。[按日期选最近运行与精确运行](https://github.com/SemiAnalysisAI/InferenceX-app/blob/3aa13aded9b8636c8c1ef3594f8a75303415ee7f/packages/db/src/queries/benchmarks.ts#L268-L325)和[无日期最新点查询](https://github.com/SemiAnalysisAI/InferenceX-app/blob/3aa13aded9b8636c8c1ef3594f8a75303415ee7f/packages/db/src/queries/benchmarks.ts#L379-L459)均实际执行。
3. **直接运行 API。** 使用 `NextRequest` 调用原版 [图表 GET](https://github.com/SemiAnalysisAI/InferenceX-app/blob/3aa13aded9b8636c8c1ef3594f8a75303415ee7f/packages/app/src/app/api/v1/views/inference/route.ts#L349-L398) 与 [数据 GET](https://github.com/SemiAnalysisAI/InferenceX-app/blob/3aa13aded9b8636c8c1ef3594f8a75303415ee7f/packages/app/src/app/api/v1/benchmarks/route.ts#L12-L25)，不替换数据库查询、精度选择、映射、Pareto 或 SKU 算法。图表路由[读取数据库并构建系列](https://github.com/SemiAnalysisAI/InferenceX-app/blob/3aa13aded9b8636c8c1ef3594f8a75303415ee7f/packages/app/src/app/api/v1/views/inference/route.ts#L181-L244)，按场景[去重、选择 GPU、计算坐标](https://github.com/SemiAnalysisAI/InferenceX-app/blob/3aa13aded9b8636c8c1ef3594f8a75303415ee7f/packages/app/src/lib/views-api/series.ts#L275-L341)，[按系列、精度、日期、角色计算前沿并应用双筛](https://github.com/SemiAnalysisAI/InferenceX-app/blob/3aa13aded9b8636c8c1ef3594f8a75303415ee7f/packages/app/src/lib/views-api/series.ts#L374-L450)。[有效横轴条件](https://github.com/SemiAnalysisAI/InferenceX-app/blob/3aa13aded9b8636c8c1ef3594f8a75303415ee7f/packages/app/src/lib/charts/chart-utils.ts#L483-L489)为有限正数，[此处使用的 Pareto 扫描](https://github.com/SemiAnalysisAI/InferenceX-app/blob/3aa13aded9b8636c8c1ef3594f8a75303415ee7f/packages/app/src/lib/charts/chart-utils.ts#L513-L540)会删除被支配点。[SKU 选择](https://github.com/SemiAnalysisAI/InferenceX-app/blob/3aa13aded9b8636c8c1ef3594f8a75303415ee7f/packages/app/src/components/inference/utils/best-series-per-sku.ts#L324-L371)和[面积计算](https://github.com/SemiAnalysisAI/InferenceX-app/blob/3aa13aded9b8636c8c1ef3594f8a75303415ee7f/packages/app/src/components/inference/utils/best-series-per-sku.ts#L419-L470)使用坐标，未读取原始摘要标记。网页精度依据[模型预设](https://github.com/SemiAnalysisAI/InferenceX-app/blob/3aa13aded9b8636c8c1ef3594f8a75303415ee7f/packages/app/src/lib/catalog/data-mappings.ts#L385-L397)与[筛选状态](https://github.com/SemiAnalysisAI/InferenceX-app/blob/3aa13aded9b8636c8c1ef3594f8a75303415ee7f/packages/app/src/providers/GlobalFilterContext.tsx#L558-L583)，纵轴可查[默认项](https://github.com/SemiAnalysisAI/InferenceX-app/blob/3aa13aded9b8636c8c1ef3594f8a75303415ee7f/packages/app/src/components/inference/metric-registry.ts#L475-L475)。
4. **逐点对照。** [本地脚本](frontier/replay.ts)先对原公开行建立基线，30 次对照覆盖 26 条不同 URL。数据 GET 校验**整个**模型组 AgentX 点 ID 集合。图表 GET 逐点比对 ID、坐标、并发、系列、两个筛选标记，并核对生效精度、轴及方向。随后替换待测行或整个运行，重复同一批查询，断言三态投影一致。在此限定范围内，本地原版代码的基线与线上逐点一致。线上实际部署 SHA、历史当天的缓存和浏览器会话均不可由结果相等推定。

```bash
# 在案例目录执行。使用已保存的三组 pipeline 入库输出和公开竞争数据。
out=$(mktemp -d)
bash frontier/run.sh "$out" "$PWD/pipeline"
python3 frontier/check.py "$out"
# 可选，在已安装 Playwright 和 Chromium 的环境检验离线交互
python3 frontier/check.py "$out" --browser
# 打开 "$out/explore.html" 可切换场景与布尔标记。
```

需要 Git、PostgreSQL 17 客户端与服务端、Python 3、App 清单固定的 Bun 1.4.4。可用 `BUN_FOR_FRONTIER` 指定其绝对路径。默认从本地 Bun 缓存安装锁定依赖，首次备依赖可设置 `OFFLINE=0`。脚本使用临时目录、随机本地端口，执行完清除数据库与临时工作树。公开数据原文以压缩 JSON 留存，脚本读取前核对解压后的 SHA-256。需要另取线上快照时运行 `python3 frontier/capture.py "$out/public"`，然后用 `PUBLIC_FRONTIER_SNAPSHOT="$out/public"` 指定其绝对路径。网站更新可能改变最新截面，冻结结果以本次 [采集清单](frontier/public/http.json) 为准。
