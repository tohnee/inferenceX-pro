# 公开 AgentX 测点 #448824 的三仓复核

2026 年 12 月 5 日采证 · GLM‑5.3 NVFP4 · 8 × NVIDIA B300 · SGLang 0.5.22 · TP8 · 并发 1

[完整离线报告](report.html) · [完整 Markdown](report.md) · [公开测点](https://inferencex.semianalysis.com/zh/infx/inference/agentic/448824) · [采集作业](https://github.com/SemiAnalysisAI/InferenceX/actions/runs/47192298516/job/144562129702) · [正式入库](https://github.com/SemiAnalysisAI/InferenceX-app/actions/runs/47224036656)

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
