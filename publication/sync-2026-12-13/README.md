# InferenceX Pro 2026-12-13 合并与回归

**结论**　上海时间 2026-12-13 20:28 冻结三个默认分支。14 个文本冲突全部在 App。7 份明确无效的历史原件均被排除，3 个点回退到有效重试，4 个没有可用候选。4 个真实 SGLang 对照及异常点的正式阶段计数与独立账本一致。仅改变一个端点或移动一组桶的时间后，App 撤回比率，重复入库也不会把它恢复。所有数据库写入仅发生在新建的本地临时库。

[逐点结果](results.json) · [浏览器结果](browser-results.json) · [版本、冲突及逐文件对照](upstreams.json) · [原 15 项修复](../../AGENTX_FIXES.md) · [复现脚本](reproduce.sh) · [完整包](https://github.com/tohnee/inferenceX-pro/releases/tag/2026-12-13)

## 1　同步范围与审查基线

原 Pro 提交为 [40f1fdd](https://github.com/tohnee/inferenceX-pro/commit/40f1fdd8a719771a164ec194afa189362d95a05b)。下表新增提交数由官方原始导入点至冻结点的 Git 可达提交差集计算。分仓补丁对准右侧的官方提交，包含 Pro 之前和本次的变更。

| 仓库 | 原始基线 | 本次官方版本 | 新增提交 | 官方文件数 | Pro 增改文件 | 单独补丁 |
|---|---|---|---:|---:|---:|---|
| InferenceX | 86b4838 | [main · 6f8b287](https://github.com/SemiAnalysisAI/InferenceX/commit/6f8b2877da5f05df4edbec7178f419b915dba980) | 115 | 1,649 | 14 | [生产端](patches/InferenceX.patch) |
| agentx-harness | 18015a2 | [master · 18015a2](https://github.com/SemiAnalysisAI/agentx-harness/commit/18015a2d77a6077bee9750c6929a889d52c7df54) | 0 | 2,408 | 19 | [测量端](patches/agentx-harness.patch) |
| InferenceX-app | 3aa13ad | [main · 826bfed](https://github.com/SemiAnalysisAI/InferenceX-app/commit/826bfed45bb529d849b8e98a2545414c4110fee2) | 157 | 5,671 | 65 | [入库、API 与图表](patches/InferenceX-app.patch) |

按 InferenceX 的 gitlink 展开 [srt-slurm](https://github.com/NVIDIA/srt-slurm/commit/ecadb98b869fd2820708ce2f1a3c42ec18a1fa3f) 的 878 个文件和 [torchtitan](https://github.com/pytorch/torchtitan/commit/847fabbca08925078720beeafc174d2b1f8cbb66) 的 1,167 个文件。共核对 11,773 个上游路径，保留原 Pro 的 91 个差异路径，新增 7 个差异路径。其中 13 个文件为相对上游新增文件。将三份补丁分别应用于独立临时索引，验证 11,786 个最终文件的路径、类型、模式及 Git 对象 ID，未遗漏官方文件。完整列表见 [upstreams.json](upstreams.json)。后续上游可能继续提交。

### 14 个冲突文件如何处理

| 冲突范围 | 文件数 | 保留的行为 |
|---|---:|---|
| `benchmark-artifacts.ts`、`ingest-ci-run.ts`、`ingest-gcs-backup.ts` | 3 | 官方强制功耗扣留与无效提交分开处理。先判定原始有效性，再决定重试和批次覆盖。数据集与已接受行在同一事务内绑定 |
| `benchmark-ingest.ts`、`trace-replay-ingest.ts`、`backfill-chart-series-row.ts` | 3 | 逐行来源保护、首次派生精度、来源标签、补挂、撤回及回填事务同时生效 |
| `compute-chart-series.ts` | 1 | 保留 TokenSpeed 准入分母、分离式角色范围及 TRT-LLM 口径。图表版本升至 26 |
| `ingest-ci-run-pglite.test.ts`、`retry-copies.test.ts`、`trace-replay-ingest.test.ts` | 3 | 同时覆盖功耗扣留、整批复活、回退、重复写入和各引擎的计数选择 |
| `api-documentation.ts`、`api-route-catalog.ts`、`data-pipeline.md`、`integrity.json` | 4 | 更新中英文 API 说明、数据来源和校验摘要，将新计数逻辑纳入接口变更复核 |

官方新增 [Ergo 部署配方](https://github.com/SemiAnalysisAI/InferenceX/pull/5579)、功耗规则、TokenSpeed、硬件目录、[图例键盘操作](https://github.com/SemiAnalysisAI/InferenceX-app/pull/2129)、[轨迹键盘操作](https://github.com/SemiAnalysisAI/InferenceX-app/pull/2130)与[拓扑图控件](https://github.com/SemiAnalysisAI/InferenceX-app/pull/2131)及[硬件链接与术语表对比度改进](https://github.com/SemiAnalysisAI/InferenceX-app/pull/2132)随快照保留。测试覆盖代码路径，本次没有部署这些硬件。

## 2　SGLang 计数与兼容策略

生产端 [cache_window.py](../../InferenceX/inferencex-e2e/infx/results/agentic/cache_window.py) 记录 v2 证据。App [sglang-window.ts](../../InferenceX-app/packages/db/src/etl/sglang-window.ts) 在合并时间轴之外检查正式阶段的原始时间片，再由 [图表解析器](../../InferenceX-app/packages/db/src/etl/compute-chart-series.ts) 和[入库器](../../InferenceX-app/packages/db/src/etl/trace-replay-ingest.ts)决定是否保留比率。

1. 先按原始端点、模型、角色、工作进程和并行 rank 配对。逐组核对命中预算。重复层、负增量、缺失分母、单端点超额、总计与分层冲突均不能借其他端点抵消。显式零仍有测量意义。
2. 活跃序列的时间片须有正长度、连续、无重叠且终点相同。#439242 的分母先记录了长串零，迟启的命中表仍覆盖首个有请求的采样桶。仅在有零前缀证据且首个非零桶尚未结束时容许这种起点差。完全空闲的非流式旁路不改变活跃区间。
3. 预热扣除只用于单一统一引擎。首个正桶必须跨过预热边界并与预热量吻合，预填充缓存及计算量须与提示词守恒。真实工件的 `realtime_tokens` 会单独多报零 rank，只有唯一匹配的工作计数器可作这种兼容。预热扣除后再检查正式区间。
4. 有矛盾时撤回 GPU、CPU 和 external 相关比率，保留证据与 `server_cache_unresolved=1`，清空有争议的整体与来源命中率序列。通过 `trace_cache_metrics` 持久保存撤回决定。旧工件缺 `submission_valid` 保持未知，仍可参与旧流程的其余校验。只有汇总值且双方都没有时间片时，生产端沿用配对汇总兼容逻辑。CSV 筛查只核对可见身份、计数和可用起止边界，不能证明完整采样覆盖。归档的 `--snapshot-v1` 结果不改写。

| 固定计数 | 同端点同窗口 | 异端点 | 时间不重叠 | 端点和时间都不同 |
|---|---:|---:|---:|---:|
| 原 Pro 的 80 / 100 | 80% | 80% | 80% | 80% |
| 本版生产端和 App | 80% | 未知 | 未知 | 未知 |

见[生产端测试](../../InferenceX/inferencex-e2e/infx/tests/results/agentic/test_cache_meter_alignment.py)和 [App 测试](../../InferenceX-app/packages/db/src/etl/sglang-window.test.ts)。该对照为合成探针。另在 #445706 原件的内存副本上分别改动命中端点、平移命中时间片 1 秒，在事务中验证数据库、重复写入、API 查询与回滚。没有证据将历史生产异常归因为这两个合成改动。导出的非负增量无法排除原始累积计数器曾重置后被截断为零。

## 3　真实工件与临时数据库

[准备脚本](regression.py)按归档 SHA-256 验证原始 ZIP、汇总、逐请求轨迹与选定主日志。[数据库脚本](postgres.ts)只连接新建目录下的 PostgreSQL Unix 套接字，检查数据目录、监听地址和连接类型，退出时销毁临时库。工作流日期和本地记录 ID 是测试值。重试时间顺序为受控输入，不据此重建生产历史。

| 历史 ID | 原件处理 | 新轨迹请求数 | 独立核验的历史偏差字段 | 每 GPU 吞吐量，token/s |
|---|---|---:|---:|---:|
| #439242 | 无效原件排除，选有效 SGLang 重试 | 832 | 34 | 2,977.17510 |
| #440062 | 无效原件排除，选有效 ATOM 重试 | 1,133 | 1 | 9,651.09687 |
| #445010 | 将无效件排在最新，仍选有效 vLLM 重试 | 2,816 | 2 | 11,984.78628 |
| #439301、#439555、#439560、#439567 | 各自原件和整批副本均无可发布行 | — | — | — |

初次合并时 #440062 复现了取值冲突，官方的生产端优先策略保留了 0.95631，正式阶段计数为 0.9657529368224487。现在对已绑定来源且有可用计数证据的 ATOM、vLLM 保留轨迹精度。TRT-LLM 块复用、TokenSpeed 准入分母及 ATOM 分离式角色另行处理。参见[独立复算器](../../cases/agentx-ingest-idempotence/oracle/recompute.py)和 [37 项差异清单](../../cases/agentx-ingest-idempotence/oracle/drift.csv)。

| 历史 ID | 轨迹请求数 | 正式命中 token | 正式提示词 token | 扣除预热命中 | GPU 命中率 |
|---|---:|---:|---:|---:|---:|
| #445706 | 3,410 | 337,889,152 | 353,059,830 | 0 | 95.70309% |
| #445708 | 4,194 | 404,856,320 | 424,614,996 | 20,062,912 | 95.34668% |
| #445709 | 4,824 | 477,813,760 | 500,759,422 | 24,248,256 | 95.41783% |
| #445710 | 5,418 | 526,650,496 | 552,542,624 | 0 | 95.31400% |

7 个入库点共 22,627 条轨迹请求，含预热。先模拟写入成功但尚未关联附件的中断，再对每点连续执行 3 次完整写入，并做一次图表回填。验证同一 ID 补挂轨迹与主日志、指纹不变、全行指标不漂移、查询结果与逐点图表坐标稳定，替换来源指纹时写入数为 0，其他点不变。对 #439242、#440062、#445010 的 37 项数值逐项与原始请求及服务器复算值比较，相对与绝对容差均为 1e-12。四份缓存点另验分子、分母及扣除量。

三个临时库使用相同 PostgreSQL 17.11 实例。空库执行 32 个迁移。带真实 #445706 指标的官方结构从 30 个迁移补 2 个，旧 Pro 结构从 31 个补 1 个。同号 030 文件按全名识别。两次升级均保留旧行、空指纹和未知判定，重复运行新增 0 个迁移。

## 4　验收范围与边界

| 检查范围 | 结果 |
|---|---|
| InferenceX 的 results、bench 两个测试目录 | 1,092 通过，2 跳过。独立检出后运行，保留官方 HEAD 供历史快照测试使用 |
| App 数据库及前端 | 数据库 1,906 通过，前端 1,556 通过。两包 TypeScript 检查通过 |
| API 工具包 | 400 通过 |
| harness 单元测试 | 19,721 通过，150 跳过，99 未选入，3 个预期失败，38 条警告。未安装可选的 BoTorch，相关测试报告 TPE 回退 |
| 历史与浏览器 | 6,448 点有效性快照及 6,462 点派生历史快照离线复验。14 项身份匹配、4 项计数及延时检查通过。Chromium 148 验证 5 个历史点的回放与 4 个缓存点的键盘导航 |

harness 全套测试额外发现原始 JSONL 快速路径重复计数，5 行曾报 10 行。两条路径现在复用[同一个刷新队列](../../agentx-harness/src/aiperf/common/mixins/buffered_jsonl_writer_mixin.py)，仅成功刷新后计数。另为 [ScenarioSpec](../../agentx-harness/src/aiperf/common/scenario/base.py) 的环境浮点值启用有限性校验，拒绝 NaN 和正负无穷。原始字节快速路径仍依赖上游对 JSON 的验证。

**证据边界**　两份历史快照的分母不同。本次按清单核对归档并对选中的真实工件做本地回放，没有重跑全部历史测量。API 测试调用实际查询函数 `getBenchmarksForRun`。浏览器在断网页面加载 App 回放函数和 `ChartHover` 组件。逐点坐标稳定不能证明所有生产曲线都保持原状。未执行全站 Cypress、GPU 实机压测、线上工作流或生产迁移。已有无效记录和历史混用不会自动追删，建议先按来源做只读核对，再单独审批历史纠正。

## 5　复现

请从本版 [Release](https://github.com/tohnee/inferenceX-pro/releases/tag/2026-12-13) 下载完整 ZIP 和校验文件，按[解包说明](../README.md)校验。案例复现以解压目录为根。环境使用 Python 3.12、Bun 1.4.4、Node 24、PostgreSQL 17 和 Chromium。外层 Python 需要 `requests`、`httpx`、Playwright 及本地 Chromium，数据库命令需在 PATH 上。安装依赖与获取 Git 历史可联网。运行临时数据库使用普通用户。

```bash
(cd InferenceX-app && bun install --frozen-lockfile --ignore-scripts)
(cd InferenceX/inferencex-e2e && uv sync --frozen --python 3.12 --all-extras --group test)
export INFX_PYTHON="$PWD/InferenceX/inferencex-e2e/.venv/bin/python"
bash publication/sync-2026-12-13/reproduce.sh
```

单独运行 [PostgreSQL 回归](regression.py) 不需要 Git 历史。仅有 Git 克隆时可将 `--cases` 指向完整包中已解压的案例目录。

```bash
"$INFX_PYTHON" publication/sync-2026-12-13/regression.py \
  --cases /path/to/inferenceX-pro/cases --out /tmp/agentx-local-results.json
```

全套源码测试另需恢复历史及 harness 测试环境。harness 的分词器测试需事先缓存 Qwen/Qwen3-0.6B 的 tokenizer 与配置文件，本次使用 c1899de289a04d12100db370d81485cdf75e47ca。仅运行单元测试，遵循项目原有标记。脚本将分词器测试指向本地不可用端口，避免依赖远程服务。

```bash
python3 publication/restore-git.py
uv venv --python 3.12 agentx-harness/.venv
export HARNESS_PYTHON="$PWD/agentx-harness/.venv/bin/python"
uv pip install --python "$HARNESS_PYTHON" -e './agentx-harness[test]'
bash publication/sync-2026-12-13/reproduce.sh --suites
```

在外层有 Git 索引的 Pro 克隆中，可使用已经恢复五份历史的独立目录验证三份补丁。脚本使用临时对象目录与临时索引，保留上游工作目录原状。

```bash
python3 publication/sync-2026-12-13/overlay.py --source-cache /path/to/restored/inferenceX-pro
```
