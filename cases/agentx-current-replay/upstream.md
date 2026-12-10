# 从历史请求到当前可发布工件

## 结论

**【已证实事实】在 2026-12-05 核对的默认分支上，`metadata.submission_valid` 本身不决定 InferenceX 是否生成或收集 AgentX 聚合行。** 对 7 个正式发布过的历史反例，每份原始摘要分别保留 false、改为 true、删除该键。7 组的组内聚合 JSON 均逐字节相同。7 组原始测量按当前 Harness 的实际校验逻辑重判，4 个通过、3 个仍失败。**3 个失败点也全部生成了聚合 JSON**。作业失败后，工作流仍可能上传已经写出的文件。生产入库和前沿选择见[主报告](README.md)。

这两项实验回答不同问题。修改已导出标记，可以隔离字段本身对后续处理的影响。依据同一组历史请求重跑规则，可以判断当年的数据按今天的标准是否合格。后者未重新启动服务器、生成响应或测量 GPU 性能。

## 逐点结果

7 组完整原始工件共含 2,712 条请求记录，其中 2,095 条属于 profiling 阶段。按该阶段计算，前 6 组均无请求报错，最后一组 24 次请求中有 23 次报错。下表中的覆盖率是**最后一次信号相对阶段起点的时间 / 配置时长**，限制在 0 到 1，与成功请求比例分开计算。所有点的原始布尔值均为 false。

| 原测点 ID | 历史覆盖要求 | TTFT / ITL 末次信号覆盖 | 当前 Harness 重判 | InferenceX 错误率检查 | 按当前判定推得的评分退出码 | 三态聚合 |
|---|---|---|---|---|---:|---|
| 439242 | 两者均 ≥ 98% | 73.77% / 74.13% | false，覆盖不足 | 0/456，通过 | 1 | 相同 |
| 439301 | 两者均 ≥ 98% | 93.03% / 100.00% | true，ITL 达标 | 0/130，通过 | 0 | 相同 |
| 439555 | 任一 ≥ 98% | 96.85% / 97.50% | true，两者均达标 | 0/309，通过 | 0 | 相同 |
| 439560 | 任一 ≥ 98% | 97.42% / 97.47% | true，两者均达标 | 0/167，通过 | 0 | 相同 |
| 439567 | 任一 ≥ 98% | 97.19% / 97.23% | true，两者均达标 | 0/167，通过 | 0 | 相同 |
| 440062 | 任一 ≥ 95% | 65.49% / 66.70% | false，覆盖不足 | 0/842，通过 | 1 | 相同 |
| 445010 | 取消，跳过覆盖检查 | 无 | false，运行取消 | 23/24，失败 | 1 | 相同 |

- **#439301 的变化来自“任一信号达标”这一规则。** 该点 ITL 达 100%，在 98% 阈值下也能通过新规则。若仍要求两者达标，仅放宽至 95% 也不足以让 TTFT 通过。[当年的判断](https://github.com/SemiAnalysisAI/agentx-harness/blob/bcfc235c552a17de6d1a7a5d2345cf012401588d/src/aiperf/common/models/record_models.py#L440-L446)与 [PR #39 所引入的判断](https://github.com/SemiAnalysisAI/agentx-harness/commit/49634d1c6c2e6dcc18979d704a65e7c7064efc49)可以直接比较。
- **#439555、#439560、#439567 的变化来自阈值。** 当年已经允许两种信号择一，但它们的最大覆盖率都小于 98%。[PR #41](https://github.com/SemiAnalysisAI/agentx-harness/commit/754356e9a39acc6cc6afb242d123bb57c3fb6f75)降至 95% 后三点均通过。#440062 测量时已采用 95% 阈值，今天仍无法通过。历史作业与确切版本见[上轮代码索引](../agentx-validity-history/audit/links.md)。
- **#445010 在两道独立的请求错误率检查中失败。** Harness 在累计到 `max(并发, 10) = 24` 条 profiling 记录时，23/24 = 95.833% 超过 10%，触发取消。当前控制器记录 `ProfileAborted`，跳过覆盖率检查，导出原因 `run_cancelled`。第二道检查在 InferenceX 评分时读取摘要里的计数，同样失败。因此即使强制把布尔值改为 true，或在评分入口把 replay 退出码设为 0，仍返回 1。[计数下限](https://github.com/SemiAnalysisAI/agentx-harness/blob/18015a2d77a6077bee9750c6929a889d52c7df54/src/aiperf/records/records_manager.py#L593-L605)、[实时取消](https://github.com/SemiAnalysisAI/agentx-harness/blob/18015a2d77a6077bee9750c6929a889d52c7df54/src/aiperf/records/records_manager.py#L716-L764)、[控制器响应](https://github.com/SemiAnalysisAI/agentx-harness/blob/18015a2d77a6077bee9750c6929a889d52c7df54/src/aiperf/controller/system_controller.py#L450-L479)、[评分时错误率校验](https://github.com/SemiAnalysisAI/InferenceX/blob/86b4838bee9107d22b839914aee3bf01a3b823d7/inferencex-e2e/infx/results/agentic/validate_agentic_result.py#L47-L88)分别说明这两道检查。这里是失败尝试的测量数据，成功重试的选择见主报告。

## 三个可以独立核查的实验

### 一、用当前 Harness 重判历史记录

[重判脚本](upstream/harness.py)以原始摘要的 `input_config` 构造 `BenchmarkRun`，执行[场景约束](https://github.com/SemiAnalysisAI/agentx-harness/blob/18015a2d77a6077bee9750c6929a889d52c7df54/src/aiperf/common/scenario/validator.py#L61-L131)，7 份配置均通过。随后逐条读取 `profile_export.jsonl`，从毫秒恢复内部纳秒表示，用真实 [MetricsAccumulator](https://github.com/SemiAnalysisAI/agentx-harness/blob/18015a2d77a6077bee9750c6929a889d52c7df54/src/aiperf/metrics/accumulator.py#L193-L221) 累积时间戳，并用 [RecordsManager](https://github.com/SemiAnalysisAI/agentx-harness/blob/18015a2d77a6077bee9750c6929a889d52c7df54/src/aiperf/records/records_manager.py#L1901-L2019) 运行阶段校验。TTFT 信号取请求开始时刻加 TTFT，ITL 信号取具有有效 ITL 的请求的结束时刻，预热记录不参与覆盖率。非取消的 6 份工件，重算两种比例与历史摘要的差异均小于 10⁻⁹。[覆盖率计算](https://github.com/SemiAnalysisAI/agentx-harness/blob/18015a2d77a6077bee9750c6929a889d52c7df54/src/aiperf/metrics/accumulator.py#L360-L405)、[95% 阈值](https://github.com/SemiAnalysisAI/agentx-harness/blob/18015a2d77a6077bee9750c6929a889d52c7df54/src/aiperf/common/scenario/inferencex_agentx_mvp.py#L32-L46)和[择一判定](https://github.com/SemiAnalysisAI/agentx-harness/blob/18015a2d77a6077bee9750c6929a889d52c7df54/src/aiperf/common/models/record_models.py#L444-L451)共同决定结论。

脚本还运行真实的失败请求取消、[控制器错误收集](https://github.com/SemiAnalysisAI/agentx-harness/blob/18015a2d77a6077bee9750c6929a889d52c7df54/src/aiperf/controller/system_controller.py#L666-L696)和[导出有效性计算](https://github.com/SemiAnalysisAI/agentx-harness/blob/18015a2d77a6077bee9750c6929a889d52c7df54/src/aiperf/exporters/aggregate/aggregate_base_exporter.py#L123-L148)。当前 Harness 可因场景违规、上下文溢出、取消或运行期校验失败写出无效原因。即使控制器已有致命错误，[仍会先导出可用指标，再以非零退出](https://github.com/SemiAnalysisAI/agentx-harness/blob/18015a2d77a6077bee9750c6929a889d52c7df54/src/aiperf/controller/system_controller.py#L1124-L1141)。实验用进程内的记录计数器和消息接收函数连接真实判定方法，省略异步服务、网络与停机动作。**当前 replay 退出码是依据控制器已收集的错误推得的值**，假设没有额外服务故障。阶段起点取自摘要，精度为微秒。完整结果见 [harness.json](upstream/harness.json)。

[InferenceX 安装配置](https://github.com/SemiAnalysisAI/InferenceX/blob/86b4838bee9107d22b839914aee3bf01a3b823d7/inferencex-e2e/infx/bench/agentic/requirements.txt#L1-L2)固定为 `agentx-harness==1.0.14`，通过[独立 Python 环境安装](https://github.com/SemiAnalysisAI/InferenceX/blob/86b4838bee9107d22b839914aee3bf01a3b823d7/inferencex-e2e/infx/bench/agentic/venv.py#L74-L92)。默认分支 master 与标签 `agentx-v1.0.14` 在此次快照恰好指向同一提交。仓库根 [pyproject.toml](https://github.com/SemiAnalysisAI/agentx-harness/blob/18015a2d77a6077bee9750c6929a889d52c7df54/pyproject.toml#L12-L23) 仍写 `aiperf 0.13.0`。我们从 [PyPI 1.0.14](https://pypi.org/project/agentx-harness/1.0.14/) 获取正式 wheel 并校验 SHA-256。包内 801 份 aiperf Python 文件中，799 份与默认分支逐字节相同，差异仅为 `__init__.py` 和 `_build_info.py` 的构建信息。分别从分支源码和正式包导入方法，7 份重判输出完全一致。[包元数据](upstream/package/release.json)和[比对记录](upstream/gates.json)可复查。

### 二、单独改标记，运行 InferenceX 评分

[评分脚本](upstream/replay.py)读取 [7 份原始 ZIP 及其哈希](upstream/results.json)。对每份工件做三种输入，false 使用原字节，true 仅替换布尔字面量，missing 仅删除键值对及相应逗号。逐次断言解析后的全部其他字段与原始摘要相等，保持 `submission_invalid_reasons`、覆盖率、取消状态、版本、计数以及所有请求和服务端记录不变。故意保留 true 和历史无效原因并存的输入，目的是隔离布尔字段，不能将该对照当成 Harness 真实导出的结果。

每种输入向当前 [`_score`](https://github.com/SemiAnalysisAI/InferenceX/blob/86b4838bee9107d22b839914aee3bf01a3b823d7/inferencex-e2e/infx/bench/agentic/run.py#L167-L187) 分别传入 `replay_rc=0` 和 `replay_rc=1`，合计 **7 × 3 × 2 = 42 次真实评分**。每次启动聚合、分布分析和失败率校验子进程，均未替换返回值。改变退出码前删除输出文件，确保第二次确实重新生成文件。42 次都写出聚合，每个测点的 6 份输出字节完全相同。聚合与分布分析退出码均为 0。评分函数在写完文件后按 replay、聚合、失败率、功耗的顺序返回首个失败。当 `replay_rc=0` 时，仅 #445010 得到非零评分。当 `replay_rc=1` 时，7 点均得到非零评分。每一组中修改标记均不改变评分结果。

前 6 点的历史作业直接打印 replay 退出码 1。#445010 首次作业打印外层 benchmark 退出码 1，原始 `benchmark.log` 有 `AIPerf System Exit Errors` 和 `ProfileAborted`。其[历史 1.0.7 控制器](https://github.com/SemiAnalysisAI/agentx-harness/blob/0f885254c30522e58b601848ca70d5bed1662694/src/aiperf/controller/system_controller.py#L1124-L1141)据错误列表返回 1。没有取得明确打印该子进程退出码的行，因此仅推定 replay 退出码为 1。对这个点取 0 或 1 都不会改变最终评分或聚合。[逐点历史证据与两种评分](upstream/gates.json)保留准确的日志成员与行。

[聚合入口](https://github.com/SemiAnalysisAI/InferenceX/blob/86b4838bee9107d22b839914aee3bf01a3b823d7/inferencex-e2e/infx/results/agentic/process_agentic_result.py#L32-L69)读取原始摘要、逐请求记录及服务器指标，[过滤预热和错误记录](https://github.com/SemiAnalysisAI/InferenceX/blob/86b4838bee9107d22b839914aee3bf01a3b823d7/inferencex-e2e/infx/results/agentic/artifacts.py#L38-L77)，按实际成功记录构造输出。[构造器](https://github.com/SemiAnalysisAI/InferenceX/blob/86b4838bee9107d22b839914aee3bf01a3b823d7/inferencex-e2e/infx/results/agentic/__init__.py#L216-L268)从摘要的 metadata 取数据集信息，不将有效性或无效原因写入聚合。所有聚合均无 `benchmark_outcome`。该键可由[固定序列结果处理器](https://github.com/SemiAnalysisAI/InferenceX/blob/86b4838bee9107d22b839914aee3bf01a3b823d7/inferencex-e2e/infx/results/fixed_sequence.py#L67-L78)产生。因此，下游对显式 `benchmark_outcome.status=failed` 的过滤不会自动覆盖这些 AgentX 工件。供下游读取的 [aggregates.json](upstream/aggregates.json)按测点 ID、三种状态保存 21 份原行，生成作业的 `run_attempt` 均为 1。

### 三、评分退出后，结果仍可到达收集阶段

当前[单节点工作流](https://github.com/SemiAnalysisAI/InferenceX/blob/86b4838bee9107d22b839914aee3bf01a3b823d7/.github/workflows/benchmark-tmpl.yml#L322-L333)另设一项错误率检查，阈值[为 10%](https://github.com/SemiAnalysisAI/InferenceX/blob/86b4838bee9107d22b839914aee3bf01a3b823d7/.github/workflows/benchmark-tmpl.yml#L145-L150)。AgentX 聚合和原始文件的上传步骤由 [`always()`](https://github.com/SemiAnalysisAI/InferenceX/blob/86b4838bee9107d22b839914aee3bf01a3b823d7/.github/workflows/benchmark-tmpl.yml#L413-L429)控制，只要文件存在，前置步骤失败仍有机会上传。[多节点模板](https://github.com/SemiAnalysisAI/InferenceX/blob/86b4838bee9107d22b839914aee3bf01a3b823d7/.github/workflows/benchmark-multinode-tmpl.yml#L453-L462)也有类似条件，本文 7 组都是单节点。流程中断、文件不存在或上传失败仍可使下游拿不到文件。

在 setup 成功、有结果计划等前提下，[工作流收集条件](https://github.com/SemiAnalysisAI/InferenceX/blob/86b4838bee9107d22b839914aee3bf01a3b823d7/.github/workflows/run-sweep.yml#L941-L960)允许 agentic sweep 的结果是 failure。[收集作业](https://github.com/SemiAnalysisAI/InferenceX/blob/86b4838bee9107d22b839914aee3bf01a3b823d7/.github/workflows/collect-results.yml#L26-L46)下载 `bmk_*` 并执行 [collect_results](https://github.com/SemiAnalysisAI/InferenceX/blob/86b4838bee9107d22b839914aee3bf01a3b823d7/inferencex-e2e/infx/results/collect_results.py#L6-L22)。本地把 7 行放入临时目录，按 true、false、missing 分别运行真实收集命令，三次结果各含 7 行，SHA-256 完全相同。此测试隔离了拼接逻辑，未将 7 个点视为历史上同一次运行。

[合并入库工作流](https://github.com/SemiAnalysisAI/InferenceX/blob/86b4838bee9107d22b839914aee3bf01a3b823d7/.github/workflows/merge-ingest.yml#L89-L141)还要求复用来源，并在 AgentX 路径派发生产目标。以真实源运行元数据和聚合工件名调用[复用运行校验](https://github.com/SemiAnalysisAI/InferenceX/blob/86b4838bee9107d22b839914aee3bf01a3b823d7/inferencex-e2e/infx/workflows/reuse.py#L177-L214)，明确指定运行时 5 个源运行均满足此项。若没有指定，#439301 所在运行的结论为 failure，不满足仅接收 success 的条件。其余 4 个运行总体为 success。此项仅核实运行条件，完整授权、下游选择、入库和图表的实测见主报告。没有调用线上上传、派发或写入。

## 证据边界与复现

- 7 份完整 ZIP 都以 GCS 对象代次、大小和 MD5 校验，原始摘要与上轮提取的原字节逐一相同。两份复用上轮 ZIP，其余五份位于 [archives](upstream/archives)。[输入清单](upstream/results.json)逐点记录来源链接、压缩包及成员 SHA-256、实际使用的文件、配置参数和历史差异。
- 配置取自历史聚合和作业日志，GPU 数从历史作业或既有聚合读取。未恢复历史主机内存的精确 MiB，也未把完整的外部 Hugging Face 数据集当作输入，因此省略 `allocated_cpu_dram_gb` 与预期输出长度的分布。历史行与重建行共有的数值没有变化，当前代码为部分点增加了时延指标等字段。差异已逐路径列于 `changes_from_historical_aggregate`。采用功耗检查关闭、无必需服务器指标前缀的评分配置，隔离标记和失败率的行为。功耗、审批和其他运行条件的失败仍可能单独阻止发布。
- 在本案例目录执行 `bash upstream/verify.sh`，会用 uv 缓存创建临时 Python 3.11 环境，分别从源码和正式包导入 Harness，重跑 42 次评分、三次收集并比对所有 JSON。若本机缓存不齐，可运行 `bash upstream/verify.sh --install` 联网安装依赖，或设置 `AGENTX_PYTHON` 为已安装固定包的解释器绝对路径。源码默认使用同项目下的两个仓库，须处于本次固定提交。也可通过 `INFERENCEX_REPO` 和 `AGENTX_HARNESS_REPO` 指定对应提交的独立工作树。运行时读取相邻旧案例与本案例的归档，只在临时目录写结果。最大的单个服务端指标 JSON 解压后约 665 MB，解析时需要数 GB 内存。
