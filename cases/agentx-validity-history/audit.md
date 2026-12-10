# 六个覆盖率反例的独立复算与发布追踪

## 逐请求复算检验的是测量时窗的末端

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

## 作业失败如何与正式发布同时发生

[源作业与派发原日志](audit/inputs/)及[带行号的摘录](audit/trace.json)支持三条具体路径。每个原始 ZIP 和配套聚合 ZIP 的数字 ID 均可在同一作业找到。表中的作业链接在 GitHub 上可能只剩元数据，存档原日志可离线读取。

- **#439242 与 #440062** 的工件在 attempt 1 生成。源作业失败后 `always()` 上传，生产看板分别链接 attempt 3 和 2。摘要与聚合数值都对应较早的失败尝试。按看板 URL 的 attempt 过滤会漏掉这两项。
- **#439301** 的作业和源运行 attempt 1 都是 `failure`。合并作业仍向生产目标派发这个源运行 ID，官方历史点保留其配套聚合数值。这个反例无需借助重试来解释。
- **#439555、#439560、#439567** 的内层回放与 Slurm 命令均报退出码 1。MI355X 启动脚本继续执行清理，未把 `srun` 的失败状态传回，外层错误率检查通过，三个源作业均记为 `success`。日志的命令顺序、启动脚本尾部及作业结论互相印证。仅要求源作业成功也会漏掉这三项。

## 与历史代码和生产回执逐项对应

|点 ID|源作业结果|代码与生产派发|时间匹配的接收端|
|---|---|---|---|
|[439242](https://github.com/SemiAnalysisAI/InferenceX/actions/runs/31141585420/job/92752700218)|failure，attempt 1|[时长阈值](https://github.com/SemiAnalysisAI/agentx-harness/blob/b7b16cf851885567988a643282266bce74e34437/src/aiperf/common/scenario/inferencex_agentx_mvp.py#L35-L40) · [无效原因](https://github.com/SemiAnalysisAI/agentx-harness/blob/b7b16cf851885567988a643282266bce74e34437/src/aiperf/records/records_manager.py#L2126-L2142) · [请求错误率](https://github.com/SemiAnalysisAI/InferenceX/blob/7667f21ba20b0b6ea0fa1cf8d950540d68f023d8/utils/agentic/validation/validate_agentic_result.py#L58-L86) · [上传](https://github.com/SemiAnalysisAI/InferenceX/blob/7667f21ba20b0b6ea0fa1cf8d950540d68f023d8/.github/workflows/benchmark-tmpl.yml#L330-L346) · [派发 31232842323](https://github.com/SemiAnalysisAI/InferenceX/actions/runs/31232842323)|[App 31232878647](https://github.com/SemiAnalysisAI/InferenceX-app/actions/runs/31232878647) · [入库代码](https://github.com/SemiAnalysisAI/InferenceX-app/blob/4097c8c8cc39eee541da2aaeed59434d9638f05a/packages/db/src/ingest-ci-run.ts#L507-L520)|
|[439301](https://github.com/SemiAnalysisAI/InferenceX/actions/runs/31229823255/job/93031505836)|failure，attempt 1|[时长阈值](https://github.com/SemiAnalysisAI/agentx-harness/blob/bcfc235c552a17de6d1a7a5d2345cf012401588d/src/aiperf/common/scenario/inferencex_agentx_mvp.py#L35-L40) · [无效原因](https://github.com/SemiAnalysisAI/agentx-harness/blob/bcfc235c552a17de6d1a7a5d2345cf012401588d/src/aiperf/records/records_manager.py#L2126-L2142) · [请求错误率](https://github.com/SemiAnalysisAI/InferenceX/blob/64b3ca76f8065119e27dbbaac2e9bfa6946c879c/utils/agentic/validation/validate_agentic_result.py#L58-L86) · [上传](https://github.com/SemiAnalysisAI/InferenceX/blob/64b3ca76f8065119e27dbbaac2e9bfa6946c879c/.github/workflows/benchmark-tmpl.yml#L330-L346) · [派发 31283264306](https://github.com/SemiAnalysisAI/InferenceX/actions/runs/31283264306)|[App 31283288612](https://github.com/SemiAnalysisAI/InferenceX-app/actions/runs/31283288612) · [入库代码](https://github.com/SemiAnalysisAI/InferenceX-app/blob/25e1464c64b223222d52f26c8ea1cc447e62d801/packages/db/src/ingest-ci-run.ts#L507-L520)|
|[439555](https://github.com/SemiAnalysisAI/InferenceX/actions/runs/31558297538/job/93995347716)、[439560](https://github.com/SemiAnalysisAI/InferenceX/actions/runs/31558297538/job/93995347676)、[439567](https://github.com/SemiAnalysisAI/InferenceX/actions/runs/31558297538/job/93995347699)|success，attempt 1|[时长阈值](https://github.com/SemiAnalysisAI/agentx-harness/blob/49634d1c6c2e6dcc18979d704a65e7c7064efc49/src/aiperf/common/scenario/inferencex_agentx_mvp.py#L35-L40) · [无效原因](https://github.com/SemiAnalysisAI/agentx-harness/blob/49634d1c6c2e6dcc18979d704a65e7c7064efc49/src/aiperf/records/records_manager.py#L2126-L2142) · [请求错误率](https://github.com/SemiAnalysisAI/InferenceX/blob/691b8f79c5c0dfd840f4fbf766354668b8aa85fe/utils/agentic/validation/validate_agentic_result.py#L58-L86) · [上传](https://github.com/SemiAnalysisAI/InferenceX/blob/691b8f79c5c0dfd840f4fbf766354668b8aa85fe/.github/workflows/benchmark-tmpl.yml#L330-L346) · [Slurm 启动](https://github.com/SemiAnalysisAI/InferenceX/blob/691b8f79c5c0dfd840f4fbf766354668b8aa85fe/runners/launch_mi355x-amds.sh#L316-L332) · [派发 31605973416](https://github.com/SemiAnalysisAI/InferenceX/actions/runs/31605973416)|[App 31606058849](https://github.com/SemiAnalysisAI/InferenceX-app/actions/runs/31606058849) · [入库代码](https://github.com/SemiAnalysisAI/InferenceX-app/blob/f3c582d3e70d1a6514a6720cf82abf19603ac6da/packages/db/src/ingest-ci-run.ts#L507-L520)|
|[440062](https://github.com/SemiAnalysisAI/InferenceX/actions/runs/31765309673/job/94660184400)|failure，attempt 1|[时长阈值](https://github.com/SemiAnalysisAI/agentx-harness/blob/754356e9a39acc6cc6afb242d123bb57c3fb6f75/src/aiperf/common/scenario/inferencex_agentx_mvp.py#L35-L40) · [无效原因](https://github.com/SemiAnalysisAI/agentx-harness/blob/754356e9a39acc6cc6afb242d123bb57c3fb6f75/src/aiperf/records/records_manager.py#L2126-L2142) · [请求错误率](https://github.com/SemiAnalysisAI/InferenceX/blob/d4f825b1101604b5126b18b3ff024207b27c803e/utils/agentic/validation/validate_agentic_result.py#L58-L86) · [上传](https://github.com/SemiAnalysisAI/InferenceX/blob/d4f825b1101604b5126b18b3ff024207b27c803e/.github/workflows/benchmark-tmpl.yml#L330-L346) · [派发 32208849279](https://github.com/SemiAnalysisAI/InferenceX/actions/runs/32208849279)|[App 32208902847](https://github.com/SemiAnalysisAI/InferenceX-app/actions/runs/32208902847) · [入库代码](https://github.com/SemiAnalysisAI/InferenceX-app/blob/28e8173332944b4b77869390ee883c4764eb6bf8/packages/db/src/ingest-ci-run.ts#L549-L562)|

[代码清单](audit/code.json)含路径、提交、Git blob ID、行号和摘录。harness 的提交直接取自源作业子模块 checkout。InferenceX 的四个临时 PR merge 提交在本次按 SHA 获取时已不可得。日志仍记录了实际 checkout 与双亲提交，我们用双亲执行 `git merge-tree --write-tree`，并核对重建树的子模块 SHA 与作业一致。对引用的 InferenceX 文件，表中链接指向与重建树 blob 完全相同的父提交。重建结果不能证明整个临时树逐字节等于当年的 checkout。

**回执边界。** 四份合并日志都写明 `source-run-id`、`merge-run-id`、`database-target=production`。在派发命令日志时间前 1 秒至后 60 秒内，按 `repository_dispatch` 和 App 工作流名各查到一个成功运行。四个接收作业日志均返回 HTTP 410，接收运行各有零个现存工件。按创建日期和 App 运行 ID 在同一 GCS 备份桶补查，四次均未找到日志 ZIP。其对应关系是基于时间和流程名称的推断。六个点的生产状态有官方历史视图、逐点详情、原始及聚合数值支持，无法从接收日志核验具体写入语句或排除后来的重放。直接打印点 ID 的接收端回执见 [#445010 案例](publication.md)。

从案例目录运行 `python3 audit/trace.py`、`python3 audit/code.py`、`python3 audit/recompute.py` 可分别重建作业链、历史源码摘录与覆盖率。前者与后者加 `--online` 会补下载缺失的缓存，前者使用已登录的 gh 和 httpx，后者使用 requests。三仓保留在项目根目录，若在新克隆中缺少 PR head，可给 `audit/code.py` 加 `--fetch`。
