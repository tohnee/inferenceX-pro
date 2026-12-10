# 聚合端补丁与真实工件回归

**【已证实事实】修复后，原始摘要中的有效性和原因在聚合后仍可读取。** 7 个历史反例原样重建得到 7 个 false，#445010 第二次成功尝试原样重建得到 true。8 个候选均生成了聚合文件。各自改变标记为 true、false、缺失，在基线与补丁上共运行 48 次真实聚合。**修复只改变两个顶层字段，原有指标、配置和尝试号保持不变。** 生成和收集阶段保留候选及证据，正式写入前的逐行选择交给 App。见[数据库回归](regression.md)和[前沿回放](frontier.md)。

## 改动位置与字段语义

[InferenceX 生产补丁](patches/InferenceX.patch)基于 [main 的固定提交 86b4838](https://github.com/SemiAnalysisAI/InferenceX/tree/86b4838bee9107d22b839914aee3bf01a3b823d7)，本地提交 `0251afebf1efd906478c4b74f8dd906d71fcf334`。只修改 [AgentX 聚合构造器](worktrees/InferenceX/inferencex-e2e/infx/results/agentic/__init__.py#L259-L275)和[对应测试](worktrees/InferenceX/inferencex-e2e/infx/tests/results/agentic/test_process_agentic_result.py#L2525-L2555)。[基线构造器](https://github.com/SemiAnalysisAI/InferenceX/blob/86b4838bee9107d22b839914aee3bf01a3b823d7/inferencex-e2e/infx/results/agentic/__init__.py#L259-L266)仅从原始 metadata 透传数据集，导致后续行失去提交判定。修复后，字段在聚合顶层即可供逐任务文件和整批文件消费者读取。无需改动 Harness、重新测量 GPU 或更新任何数据库表。

| 原始摘要的 metadata | 聚合行顶层 | 对候选的意义 |
|---|---|---|
| `submission_valid=false` | JSON 布尔 false | 明确无效，App 在选择重试之前排除 |
| `submission_valid=true` | JSON 布尔 true | 有效性已知，仍须通过既有检查 |
| 无键、null、其他类型或无 metadata | JSON null | 有效性未知，保留旧件可用性，回执可区分 |
| `submission_invalid_reasons` 是数组 | 原数组中的字符串，保持顺序 | 独立透传原因，不用它推断布尔值 |
| 原因缺失或不是数组 | `[]` | 没有可用原因 |

数字 0 和字符串 `"false"` 不会被强转为布尔值。按需求，唯一直接排除的状态是 JSON 布尔 false。原因存在而标记缺失时仍为未知。保留原因使单字段对照成立，也方便核查输入中的矛盾。旧的聚合行没有这些键时，App 可按同工件后缀与并发绑定原始摘要。两边都没有可确认的布尔值时记录未知。既有聚合与配套原件冲突时，任一明确 false 即拒绝。

## 为什么保留无效候选

[评分入口](https://github.com/SemiAnalysisAI/InferenceX/blob/86b4838bee9107d22b839914aee3bf01a3b823d7/inferencex-e2e/infx/bench/agentic/run.py#L167-L187)先写聚合，再返回作业状态。[单节点](https://github.com/SemiAnalysisAI/InferenceX/blob/86b4838bee9107d22b839914aee3bf01a3b823d7/.github/workflows/benchmark-tmpl.yml#L413-L429)和[多节点](https://github.com/SemiAnalysisAI/InferenceX/blob/86b4838bee9107d22b839914aee3bf01a3b823d7/.github/workflows/benchmark-multinode-tmpl.yml#L453-L465)在失败时也可上传结果。保留这些文件能追踪拒绝依据，并让下游知道哪些槽位已经有逐任务判定。如果在聚合端直接丢弃无效行，只有旧的整批副本留下，后续就缺少识别该槽位的证据。

当前[单节点工件名](https://github.com/SemiAnalysisAI/InferenceX/blob/86b4838bee9107d22b839914aee3bf01a3b823d7/.github/workflows/benchmark-tmpl.yml#L277-L284)和[多节点工件名](https://github.com/SemiAnalysisAI/InferenceX/blob/86b4838bee9107d22b839914aee3bf01a3b823d7/.github/workflows/benchmark-multinode-tmpl.yml#L294-L300)都包含 `github.run_attempt`，过长时[以完整名称计算散列后截短](https://github.com/SemiAnalysisAI/InferenceX/blob/86b4838bee9107d22b839914aee3bf01a3b823d7/inferencex-e2e/infx/results/result_filename.py#L9-L29)。[收集入口](https://github.com/SemiAnalysisAI/InferenceX/blob/86b4838bee9107d22b839914aee3bf01a3b823d7/inferencex-e2e/infx/results/collect_results.py#L6-L22)将各目录里的 JSON 依次拼接，不按尝试择优。本地用 8 个原生工件分别在两个版本执行真实收集，两版都保留 8 行和 #445010 的两个尝试。补丁下标记为 7 个 false 和 1 个 true。另一端的 App 准备阶段还有独立的去重逻辑，需同步修复，否则可能在读到标记之前丢掉有效旧副本。若上传服务已经覆盖或删除原包，本补丁无法恢复未下载的字节。

## 真实输入与对照方法

[回放脚本](upstream/replay.py)用 `git archive` 在临时目录取固定基线，并对第二份快照应用独立补丁。原始 ZIP 来自[上轮七例](../agentx-current-replay/upstream/results.json)和 [#445010 成功重试 #11874120780](../agentx-current-replay/retry/archives/11874120780.zip)。核验原始 ZIP 的 SHA-256 后读取摘要、请求日志、服务器指标以及存在的服务器日志。每份输入仅改变标记字面量或删除该键，原始无效原因和其他数据不动。7 个原件的三态摘要哈希与上轮一致。真实 CLI `infx.results.agentic.process_agentic_result` 在每个版本执行 24 次。补丁的聚合行移除两个新键后与基线对照，逐点结果见[基线](upstream/before.json)、[修复](upstream/after.json)、[七点聚合](upstream/aggregates.json)和[重试聚合](upstream/retry-aggregates.json)。

这里读取的是历史 Harness 的真实结论。#439301 的旧摘要明确写 false，尽管当前 Harness 按已放宽的规则重判会通过，本补丁保留当年的标记。#445010 的成功重试原生没有无效原因，若把它改为 false 做反事实实验，原因数组仍为空。未从真实原件中推断或伪造新原因。重建环境与[上轮](../agentx-current-replay/upstream.md)一致，缺少精确主机内存和外部语料推导的预期输出长度。对比采用同一输入和环境，不会把这些差异计入补丁效果。

## 测试与复现

| 测试 | 实际结果 |
|---|---|
| 10 个生产端契约用例 | [未改基线 10 个失败](upstream/tests/red.log)，均缺字段。[修复后 10 个通过](upstream/tests/green.log) |
| AgentX 结果处理目录 | [209 个通过](upstream/tests/agentic.log) |
| 上游 CI 的 infx、CollectiveX、OperatorX、UBenchX | [4,120 个通过、4 个失败、6 个跳过，另有 499 个子测试通过和 4 个警告](upstream/tests/full.log) |
| Power Model 测试 | [401 个通过](upstream/tests/power.log) |
| Ruff | 修改的生产模块通过检查与格式验证 |

完整 CI 在 macOS 26.5.1 / Python 3.12.1 的四个失败均涉及[进程组清理](https://github.com/SemiAnalysisAI/InferenceX/blob/86b4838bee9107d22b839914aee3bf01a3b823d7/inferencex-e2e/infx/matrix/revision.py#L276-L284)的 `os.killpg` 返回 `PermissionError`。在未改的固定基线上[重跑相同四项](upstream/tests/baseline-1.log)也全部失败，另一次重跑其中一项偶尔通过。两个测试文件的具体用例如下。

- `test_revision.py::test_batch_generation_raises_the_generators_own_failure`
- `test_revision.py::test_batch_generation_fails_like_each_run_when_an_import_writes_to_stdout[False]`
- `test_revision.py::test_batch_generation_fails_like_each_run_when_an_import_writes_to_stdout[True]`
- `test_changed.py::test_a_base_with_the_same_code_and_recipes_still_reports_every_difference`

在案例目录执行 `bash upstream/verify.sh` 即可复查全部真实输入，两版重建后逐字节核对归档。仅需 Python 3.11+ 和 git，以及之前的本地仓库及工件。执行 `bash upstream/test-producer.sh` 可复现失败到通过的测试过程，需本地提交的工作树、uv 缓存和 Python 3.12。加 `--full` 可运行两个完整 CI 测试命令，上述四项在本平台可能导致非零退出。脚本不变更线上数据，也不会推送提交。
