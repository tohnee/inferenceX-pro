# 历史 AgentX 测点与原始工件的匹配

2026-12-05，北京时间。统计单位为生产看板的唯一测点 ID。总体为 2026-07-29 至 2026-12-05 查得的 [6,448 个历史点](population/points.jsonl)。同一测量在不同曲线快照上重复出现时按 ID 只计一次。这里核查原始摘要中的字段及其点归属，生产回执与历史校验逻辑见[主报告](README.md)。

[打开本地交互清单](ledger.html)，可筛选全部状态，搜索运行、测点或工件 ID，并且展开 7 个反例的原始证据。

## 结论与分母

**【已证实事实】有 7 个生产看板历史点能唯一追溯到明确写有 `metadata.submission_valid=false` 的原始摘要。** 这些点来自 5 个源运行。6 个标记为测量阶段的时延信号覆盖不足，另 1 个标记为运行取消。7 个点均有原始摘要逐字节归档、同名后缀聚合 ZIP 和生产 API 行的三方比对，未给真实工件注入字段或修改取值。对照见[逐项校验记录](matching/siblings/manifest.json)。

| 原始摘要状态 | 看板点数 | 计数含义 |
|---|---:|---|
| true | 6,157 | 匹配到唯一摘要，字段为 JSON 布尔 true |
| false | 7 | 匹配到唯一摘要，字段为 JSON 布尔 false，且经同后缀聚合工件独立确认 |
| 字段缺失 | 0 | 已取得并唯一匹配摘要，但 metadata 无 submission_valid 键 |
| 工件不可得 | 284 | 在本次源目录和检索路径中，未取得能归属此点的摘要，因此无法判其布尔值 |
| 总计 | 6,448 | 已确认 6,164 个，占 95.60% |

在来源明确指向公开 SemiAnalysisAI/InferenceX 仓库的 6,177 个点中，确认 6,164 个，占 **99.79%**。其中 5,389 个优先使用 GCS 副本、775 个使用 GitHub。按整个可核查集合计算，false 占 7/6,164 = **0.114%**。这是这次可查集合的描述性比例，不能当作一切历史运行的故障概率。不可得项不参与这一分母。

## 七个反例的逐点归属

表中的 attempt 来自看板源运行链接，复用既有产物时生成工件的作业可以处在该运行较早的尝试。TTFT/ITL 列为原始摘要实际记录的末次信号覆盖率，判断时使用同时期的阈值。

| 看板 ID | 日期 | 模型 / GPU / 并发 | 源运行 / attempt | 原始摘要 | 聚合包 | 成功数 | 阈值 | TTFT / ITL 覆盖 |
|---|---|---|---|---|---|---:|---:|---:|
| 439242 | 2026-08-08 | glm5.2 / b200 / 16 | [31141585420 / 3](https://github.com/SemiAnalysisAI/InferenceX/actions/runs/31141585420/attempts/3) | [8983565236](matching/siblings/8983565236.profile_export_aiperf.json) | [8983562945](matching/siblings/8983562945.zip) | 456 | 98% | 73.77% / 74.13% |
| 439301 | 2026-08-08 | glm5.2 / mi325x / 2 | [31229823255 / 1](https://github.com/SemiAnalysisAI/InferenceX/actions/runs/31229823255/attempts/1) | [9014449911](matching/siblings/9014449911.profile_export_aiperf.json) | [9014448604](matching/siblings/9014448604.zip) | 130 | 98% | 93.03% / 100.00% |
| 439555 | 2026-08-12 | minimaxm3 / mi355x / 4 | [31558297538 / 1](https://github.com/SemiAnalysisAI/InferenceX/actions/runs/31558297538/attempts/1) | [9142069279](matching/siblings/9142069279.profile_export_aiperf.json) | [9142068017](matching/siblings/9142068017.zip) | 309 | 98% | 96.85% / 97.50% |
| 439560 | 2026-08-12 | minimaxm3 / mi355x / 1 | [31558297538 / 1](https://github.com/SemiAnalysisAI/InferenceX/actions/runs/31558297538/attempts/1) | [9139381918](matching/siblings/9139381918.profile_export_aiperf.json) | [9139381002](matching/siblings/9139381002.zip) | 167 | 98% | 97.42% / 97.47% |
| 439567 | 2026-08-12 | minimaxm3 / mi355x / 1 | [31558297538 / 1](https://github.com/SemiAnalysisAI/InferenceX/actions/runs/31558297538/attempts/1) | [9139393996](matching/siblings/9139393996.profile_export_aiperf.json) | [9139393084](matching/siblings/9139393084.zip) | 167 | 98% | 97.19% / 97.23% |
| 440062 | 2026-08-19 | glm5.2 / mi355x / 8 | [31765309673 / 2](https://github.com/SemiAnalysisAI/InferenceX/actions/runs/31765309673/attempts/2) | [9210205845](matching/siblings/9210205845.profile_export_aiperf.json) | [9210205002](matching/siblings/9210205002.zip) | 842 | 95% | 65.49% / 66.70% |
| 445010 | 2026-10-15 | kimik3 / mi355x / 24 | [38451594384 / 3](https://github.com/SemiAnalysisAI/InferenceX/actions/runs/38451594384/attempts/3) | [11868038479](matching/siblings/11868038479.profile_export_aiperf.json) | [11868197219](matching/siblings/11868197219.zip) | 1 | 无 | 无 |

前 6 行的原始原因都是 `insufficient_profile_metric_coverage`。#439301 的 ITL 比例达到 100%，TTFT 覆盖 93.03%，低于当时的 98%。#439555、#439560、#439567 的数据若使用 95% 阈值会通过此项，用历史 98% 则均未通过。#440062 的摘要已记录 95% 阈值。#445010 为 `run_cancelled`，没有给出覆盖率。本章不根据今天的阈值重写历史标记。

## 匹配方法

1. **锁定源运行。** 从 [点清单](population/points.jsonl)的 `run_url` 提取 GitHub 数字 ID 和尝试，缺少 URL 的点使用[运行映射](population/runs.jsonl)核查。内部 `workflow_run_id` 用于关联这张映射表。候选按源运行数字 ID 分组，避免将某个看板快照的曲线运行当成源运行。仅按运行、模型、硬件、框架、精度、是否分离和并发这样的组合，在最初快照中仍有大量同组候选，不能保证唯一归属。
2. **保留全部尝试的候选。** 对每个 `agentic_*` 包查找全路径中名为 `profile_export_aiperf.json` 的成员，多并发包内的 `conc_N/` 保留独立身份。不同下载位置中同 SHA-256 的摘要按同一份字节处理。作业复用、文件名截短和重跑可能造成相似名称。我们没有依据“时间最新”或“名称最相似”直接接纳一个点。[生产端命名](https://github.com/SemiAnalysisAI/InferenceX/blob/86b4838bee9107d22b839914aee3bf01a3b823d7/inferencex-e2e/infx/results/result_filename.py#L10-L30)和[多节点工件目录发现](https://github.com/SemiAnalysisAI/InferenceX-app/blob/3aa13aded9b8636c8c1ef3594f8a75303415ee7f/packages/db/src/etl/trace-artifact-discovery.ts#L55-L76)解释了为什么名称难以直接对应。
3. **比较 18 项请求统计。** 从摘要取 `time_to_first_token` 和 `request_latency` 各自 P50/P75/P90/P95，毫秒换秒，分别对应 API 的 ttft、e2el。另取 `input_sequence_length`、`output_sequence_length` 各自均值和上述 4 个分位数，对应 input_tokens、output_tokens_actual。history 查询[移除了若干时延均值](https://github.com/SemiAnalysisAI/InferenceX-app/blob/3aa13aded9b8636c8c1ef3594f8a75303415ee7f/packages/db/src/queries/benchmarks.ts#L340-L352)，本方案仅采用共有字段。匹配容差按各字段单位取 0.000005001，涵盖[五位小数舍入](https://github.com/SemiAnalysisAI/InferenceX/blob/86b4838bee9107d22b839914aee3bf01a3b823d7/inferencex-e2e/infx/results/agentic/common.py#L78-L93)的半步长和浮点计算余量。普通点要求唯一候选的 **18/18** 全部吻合，候选并列时不归属。决定归属所用的统计字段不包含待检验的布尔值。
4. **检查并发、计数和重复归属。** 6,163 个点达到 18/18，另 1 个有原始工件证实的稀疏统计。对所有 6,164 个点，原始请求数量均与 API 的完成数相等，包名或成员路径里的并发均与看板相等。没有计数冲突、并发冲突、摘要重复归属或最佳候选打平。有第二候选时，它们最多能匹配 7/18 项。每项来源、候选数、最佳和次佳字段吻合数、配置、尝试、摘要路径和 SHA-256 见[逐点 CSV](matching/points.csv)及[等价 JSONL](matching/points.jsonl.gz)。
5. **对 false 增加独立验证。** 七例均在同一源运行中取得与 `agentic_<suffix>` 对应的 `bmk_agentic_<suffix>`。核对原始摘要内容的 SHA-256、聚合 ZIP 的长度和 GCS 目录 MD5、包内 JSON 的 SHA-256，并检查配置、镜像、成功数、3 种吞吐、吞吐窗口与对应 API 行。所有存在的 18 项聚合统计和 API 逐项精确相等，原始摘要按上述舍入精度匹配。[实测字段明细](matching/siblings/manifest.json)保留逐项数值。七份聚合 JSON 均未保留摘要的 submission_valid 字段。
6. **稀疏点 #445010 的归属。** 原始摘要、同后缀聚合和看板均保留一个成功请求，均缺失 10 项输入输出 token 长度统计，8 项时延分位数全部对应同一次 866.842473 ms 观测。8 项统计不能作为 8 个独立样本。另核对同一镜像、同一 64 字符配方指纹、24 条通道、13.81349 秒窗口、输入/输出/总吞吐均为 0，才计入。相同运行的第二候选在 8 项中一项也未匹配。取消状态来自摘要内字段，无法凭一个 GitHub workflow 的状态替代。该点能被生产查询读到，是否进入特定图表还取决于横、纵坐标数据是否有效。

## 为什么原始 false 数不等于已发布 false 数

[原始成员统计](matching/inventory-counts.json)与[全部 false 成员处置清单](matching/false-artifacts.jsonl)可单独复查。两路下载合并、按工件 ID、成员路径与成员散列去重后，共读取 6,483 个有效 JSON 摘要，26 个标记 false。另有 707 个 ZIP 没有目标成员。缺少成员不会计为“字段缺失”。26 份 false 中 7 份归属历史点，15 份所在源运行有公开点但其统计与这些点不符，4 份的源运行在本次总体中没有点。后两组表明本次快照里未匹配，仅凭这些记录无法认定发布程序拦截了它们。例如工件 9001277215 有 `run_cancelled`，与其运行的实际公开点都不吻合。若仅凭同 run 和近似文件名，就会把未采用的尝试误判为反例。

**不可得项的边界。** 13 点来自[公开运行 32180077157](https://github.com/SemiAnalysisAI/InferenceX/actions/runs/32180077157)，[GitHub 工件清单](acquisition/runs/32180077157.json.gz)为空，本次 GCS 清单没有对应的原始包。另有 50 点明确来自其他仓库，221 点的源仓库 URL 缺失，其中 8 点未取得正的 GitHub 运行 ID。它们的看板可见性与源工件可得性需要分别记录。[不可得清单](matching/unavailable.jsonl.gz)给出逐点理由。不可得原始工件不代表机器没有完成测量，也不意味着字段缺失。版本回填、再次摄取或其他未来公开备份可能改变可查范围。

## 离线复查

在本案例根目录执行 `bash matching/verify.sh`。只需 Python 3.10+、bash、gzip 和 cmp，脚本不会访问网络。它先验证 7 个原始摘要和兄弟聚合，重建逐点清单、统计与排除表，然后和归档逐项比较，再运行 12 项边界测试。验证用的临时目录运行后清理。若要自行改匹配规则，在新目录执行 `python3 -B matching/match.py --out /path/to/output`。下载目录保留在 [GCS 清单](backup/artifacts.jsonl.gz)、[GCS 摘要投影](backup/summaries.jsonl.gz)和 [GitHub 摘要](acquisition/summaries.jsonl.gz)。七例原始摘要的完整字节单独保存在上表链接中。需要重新获取缺失的反例字节时，可执行 `python3 -B matching/counterexamples.py --download`，该网络步骤依赖 requests 与 GCS 工件仍可下载。

交互清单内嵌全部测点，直接在浏览器打开即可，无需搭建服务。默认只展示 false，按状态按钮切换，搜索词可组合。执行 `python3 -B matching/ledger.py` 可以重建页面，离线复查脚本也会核对页面内容。可选浏览器测试 `python3 -B matching/check_ledger.py` 需要额外安装 Playwright 及其 Chromium，本次在禁用网络的浏览器中通过了筛选、搜索、分页、证据展开及移动端宽度检查。
