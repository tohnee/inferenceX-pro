# AgentX 审查修复与验收

[2026-12-13 合并与回归报告](publication/sync-2026-12-13/README.md)记录新上游版本、兼容规则和本次实际测试。以下 15 项的原始审查基线为 `b5ca6672a6ade558471ce7ea5e7aab03441b56c7`。此分支改动三份可运行的源码和研究复算入口。原始研究报告、证据、历史补丁和案例内的版本工作树均保留。运行入口包括 [InferenceX](InferenceX/inferencex-e2e/infx/results/agentic/)、[App 入库与查询](InferenceX-app/packages/db/src/)、[App 图表](InferenceX-app/packages/app/src/) 和 [AgentX harness](agentx-harness/src/aiperf/)。

## 对照原审查

|编号|修复及验证方式|
|---|---|
|1|生产端 `cache_window.py` 和图表解析器 v26 都按正式阶段核算。仅当统一引擎、同源边界、预热命中和计算量与 prompt 守恒时才扣除。四份独立计数在下表核验。|
|2|按标签是否存在区分显式零、缺层和主机独占。Python、App 与 CSV 筛查都有单层零值测试。|
|3|有命中而缺可靠分母时撤回争议比率。仅在 TRT-LLM 计数器同端点、同窗口并测得预填充量时重建总量。新增错端点、错窗口、缺值与零值测试。|
|4|传播原始布尔判定、原因、已有的 AIPerf 版本及证据来源。明确 false 先于重试选择，阻止汇总副本复活同一无效点。未知值保留原有候选资格，不能据此推断有效。|
|5|用运行、尝试、聚合成员、行位置、可用摘要、轨迹和日志绑定来源。同源重入保留派生精度和撤回决定，异源或旧记录缺指纹时拒绝覆盖。收到来源冲突回执的点不参与后续附件绑定。备份 ZIP 与 CI 成员指纹分开。|
|6|写出计数以成功刷新为准。写失败保留批次、上报失败并阻断发布。用阶段、阶段序号及可用请求 ID 查重，检查成功、失败与完成数。历史无 ID 的明细只能核对可用计数。|
|7|回放复用主图转换，沿用 token 口径、芯片分母与百分位。覆盖分池与整机、总量与扣除前缀的组合。|
|8|逐帧选择完整观测，保留真实日期。未出现的点保持隐藏，过渡坐标标为插值并去掉可误导的 ID 和链接。|
|9|`matching/match.py` 预检固定摘要散列、缺失、空输入和重复路径，先在临时目录完成计算。部分重算需同时指定 `--allow-partial --out 新目录`，输出记录缺项和来源散列。缓存案例额外下载需显式 `--refetch`。|
|10|对 AgentX SGLang 同步处理 CPU 与 external 别名。超过边界或证据冲突时存储撤回决定，计价禁用相应折扣及理论回退。保留独立外部层和单轮测试原语义。|
|11|聚合、校验和功耗解析共同选择一个尝试。多目录时可用 `AIPERF_PROFILE_RUN=profile_runs/run_0001` 显式指定。入库应只提供相应目录。校验可用 benchmark ID，核对生产端声明的已附成员 SHA-256。|
|12|优先按原始轨迹 ID、外层和内层索引恢复子代理期望输出。无法配对时记录未匹配数，不套用父会话数值。|
|13|`measure.ts` v2 与 App 的时间单位换算一致，记录样本、缺失和未知单位。裸数及无单位输入按毫秒处理。新 CSV 初筛与归档算法分开运行。|
|14|在同一事务中仅为已接纳的点绑定数据集，并在行锁下核对已有绑定。PGlite 测试覆盖全拒、混合来源和冲突回滚。|
|15|子会话快速失败时按会话取消、通知根节点结束并处理迟到回复。预热取消广播失败时本地阶段检查继续阻止进入正式测量。|

## 上线次序与兼容性

1. 备份目标数据库，通过迁移器执行尚未应用的全部文件，包括官方 [030_append_only_mixed_image_lines.sql](InferenceX-app/packages/db/migrations/030_append_only_mixed_image_lines.sql) 和 Pro [030](InferenceX-app/packages/db/migrations/030_agentx_source.sql) 和 [031](InferenceX-app/packages/db/migrations/031_trace_cache_metrics.sql)。Pro 的两个迁移分别增加来源和原始判定、派生缓存决定及解析证据。两者新增列均可空，不推定历史记录来源。
2. 一起升级读取端和入库进程，再启用新生产端。检查数据库回执中的 `agenticSubmissions`、`submission_invalid` 和 `source_conflict`。入库期间应保持输入目录不变。详见[入库说明](InferenceX-app/docs/ingesting-runs.md)。
3. 对旧点先离线比对来源、有效性、计数和前沿变化。只有证据齐全时再另行安排有回滚记录的纠正。此分支不自动回填、删除或替换历史测量。回退代码时保留新增列及回执，并暂停旧版写入进程，避免旧逻辑再次覆盖派生值。

## 离线复验

使用 Python 3.12、Bun 1.4.4 及各子项目依赖。在仓库根目录运行以下命令。完整跨仓检查每次只展开一个测点。大体积原始 ZIP 位于完整 Release 的解压目录，检查脚本不联网。

```bash
python publication/verify.py --checkout
python publication/check-agentx.py --validity-only
python publication/check-agentx.py --inputs /path/to/release/cases/agentx-cache-counters/inputs
(cd InferenceX/inferencex-e2e && python -m pytest -q infx/tests/results/agentic infx/tests/bench/test_agentic_command.py)
(cd InferenceX-app/packages/db && bun run tsc --noEmit && bun run test:unit)
(cd InferenceX-app/packages/app && bun run tsc --noEmit --incremental false && bun run test:unit)
(cd agentx-harness && python -m pytest -q tests/unit/common/mixins/test_buffered_jsonl_writer_mixin.py tests/unit/post_processors/test_record_export_jsonl_writer*.py tests/unit/credit tests/unit/timing tests/unit/records)
python cases/agentx-derived-history/scan/test_counters.py
```

|归档点|正式阶段设备命中 token|正式阶段 prompt token|扣除预热命中 token|命中率|
|---|---:|---:|---:|---:|
|445706|337,889,152|353,059,830|0|95.70309%|
|445708|404,856,320|424,614,996|20,062,912|95.34668%|
|445709|477,813,760|500,759,422|24,248,256|95.41783%|
|445710|526,650,496|552,542,624|0|95.31400%|

[跨仓检查](publication/check-agentx.py)还核对七份 false 原件。[回放检查](publication/check-replay.ts)使用 #439309、#439222 及 #439228、#439270、#439524 的真实记录，验证卡数、前缀扣除和跨日来源。

## 保留原版与新版结果

在 2026-12-13 完整包的解压目录中运行有效性案例的 `bash verify.sh` 和派生历史案例的 `bash verify.sh --light`。后者使用 `--snapshot-v1` 复验封包时的 CSV 算法。使用 `python scan/audit.py 新目录` 生成新版初筛，摘要包含版本和读取脚本散列。已有的原生解析数据仍对应原先固定的提交。

有效性归档的 6,448 个点中，6,157 个原判定为 true，7 个为 false，284 个原件不可得。另一个派生历史快照共有 6,462 个点，新筛查保留了 1,682 个显式零值，13 个 Dynamo-TRT 点（#448584 至 #448596）因缺少可配对的计数而转入无法核验。此次差异未改变 142 个确认同源点和 15 个混合来源点的分类。这些数字仅描述对应的冻结集合。
