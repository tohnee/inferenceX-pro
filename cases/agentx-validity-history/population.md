# 统计分母如何确定

[返回总报告](README.md) · [总体统计](population/summary.json) · [6,448 个点的原始历史行](population/points.jsonl) · [来源运行映射](population/runs.jsonl) · [请求与响应哈希](population/responses/http.json)

**【已证实事实】截至 2026-12-05，公开历史接口覆盖 6,448 个独立 AgentX 测点、648 个内部运行，物理测量日期字段从 2026-07-29 到 2026-12-05。** 同时查询的最新接口只返回其中 1,880 个点，单查最新会遗漏 4,568 个（70.84%）。这里的“正式发布”以生产域名上无需指定非官方运行就能读取的历史记录为总体。具体反例另核对历史视图、运行与摄取证据。[详见图表验证](visibility.md)。

## 1. 从模型注册表到物理测点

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

## 2. 来源分层

| API 返回的来源 | 运行 | 测点 |
|---|---:|---:|
| SemiAnalysisAI/InferenceX | 613 | 6,177 |
| NVIDIA/nv-perf-sa-review | 3 | 39 |
| SemiAnalysisAI/InferenceX-Private-TPU | 2 | 11 |
| 来源仓为空，`reproduce` 返回正 GitHub 运行号 | 29 | 213 |
| 来源仓为空，`reproduce` 返回 `github_run_id=-4`、attempt=0 | 1 | 8 |
| **合计** | **648** | **6,448** |

针对 30 个无 `run_url` 的内部运行，选择代表点 ID 请求 [reproduce](https://inferencex.semianalysis.com/api/v1/reproduce?id=442048)，只保存 `id/run` 元数据，复查所属运行号、尝试与 SHA。负号只是数据库记录的标识，不能作为 GitHub Actions 运行号使用。项目文档说明允许清空非公开仓来源地址，也会给 CI 外部快照分配负号。对单个空 URL，无法据此反推出原仓或认定原始摘要缺字段。见 [reproduce.ts L173-200](https://github.com/SemiAnalysisAI/InferenceX-app/blob/3aa13aded9b8636c8c1ef3594f8a75303415ee7f/packages/db/src/queries/reproduce.ts#L173-L200)、[data-pipeline.md L121-132](https://github.com/SemiAnalysisAI/InferenceX-app/blob/3aa13aded9b8636c8c1ef3594f8a75303415ee7f/docs/data-pipeline.md#L121-L132)、[data-pipeline.md L708-714](https://github.com/SemiAnalysisAI/InferenceX-app/blob/3aa13aded9b8636c8c1ef3594f8a75303415ee7f/docs/data-pipeline.md#L708-L714)。逐模型/月数量见[统计 JSON](population/summary.json)。

## 3. 证据边界与复现

**总体是采集时仍在生产历史接口中的点。** SQL 的曲线行只汇集无 `br.error` 的记录，`latest_workflow_runs` 按 GitHub 运行号选择最高尝试。已删除、已被新尝试替代、只在预览或非官方覆盖层出现的点不可由本次接口恢复。以历史查询做统计能覆盖已被新运行替换的旧曲线，但不能穷尽数据库所有曾写入或曾短暂展示的行。不同请求经过 CDN，无法保证严格同一事务时刻。首次枚举与正式存档两轮结果逐字节相同，当前视图、可用性也作了独立交叉核验。见 [023_benchmark_curve_run_lines.sql L35-50](https://github.com/SemiAnalysisAI/InferenceX-app/blob/3aa13aded9b8636c8c1ef3594f8a75303415ee7f/packages/db/migrations/023_benchmark_curve_run_lines.sql#L35-L50)、[011_append_only_curves.sql L19-23](https://github.com/SemiAnalysisAI/InferenceX-app/blob/3aa13aded9b8636c8c1ef3594f8a75303415ee7f/packages/db/migrations/011_append_only_curves.sql#L19-L23)。

```bash
# 在案例目录离线重算，校验响应哈希、分母和运行映射
python3 population/census.py population --offline

# 重新采集，使用新目录。需要 Python 3.9+ 与 curl
out=$(mktemp -d)
python3 population/census.py "$out"
```

`responses/http.json` 将 URL 对应到请求时间与 SHA-256，逐个归档已解码响应，重复载荷只保存一份。`reproduce` 只保留允许公开的来源字段及完整响应摘要。查询模型键见 [models.txt](population/models.txt)。更新注册表时同步从目标版本 `Object.values(MODEL_REGISTRY).flatMap(m => m.dbKeys)` 提取，脚本也会合并在线可用性里的新键。输出中的 `points.jsonl` 保留历史 API 返回的原始行，最终 true/false 等判定见[逐点匹配结果](matching/points.jsonl.gz)。
