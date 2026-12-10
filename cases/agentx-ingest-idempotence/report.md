# 同一份 AgentX 工件为何在第二次入库时改变了指标

2026 年 12 月 6 日 · 三份有效重试 · 本地 PostgreSQL 连续入库与正式 API 路由对照

[切换测点与入库轮次查看图表](app/explore.html) · [281 项逐字段对照](replay/fields.csv) · [增量补丁](patches/InferenceX-app.patch) · [复现脚本](verify.sh)

## 核心结论

**【已证实事实】首次退化发生在第二轮的第一条冲突更新。** 来源指纹确认三轮使用了相同输入。第一轮先把聚合 JSON 写入数据库，再由轨迹任务补上更完整的统计和缓存率。第二轮的 `ON CONFLICT DO UPDATE` 再次用聚合值替换 `metrics`，抹掉了回填结果。轨迹外键仍然有效，附件任务直接跳过，导致退化值进入 API。第三轮重复第二轮的值。前一版补丁解决了跨测量混用，同一测量内不同计算步骤的写入优先级仍有缺口。 [逐次 SQL](replay/events.csv) · [写入机制与事务](replay.md)

**本地修复后三个点三轮的完整数据库主行逐字段相等，同一查询的 API 响应与图表坐标也一致。** 三个有效重试分别代表三种结果，旧版第二轮共丢失 20 个键、改写 17 个值。以第一次完整入库的应用口径为检验目标，从原始请求、服务器计数及日志独立复算 241 项，全部 37 个漂移项都包括在内。各点修复后的三轮均与复算值精确相等。 [37 项首次得到正确值及首次偏离的位置](oracle/drift.csv) · [复算方法](oracle.md)

## 三个测点的数据库与图表结果

以下“第几次写入”在每点的独立库里从第一次 INSERT 起计。每个点使用已核实 `submission_valid=true` 的重试，各轮对应相同聚合成员、轨迹、主日志和同一来源指纹。前沿按测量日期、同 GPU 和精度、P90 用户速度与每 GPU 总吞吐筛选。 [逐点读数](app/points.csv) · [API 变化字段](app/changes.csv)

|有效重试|旧版第 1 轮 → 第 2 轮，第 3 轮同第 2 轮|可见影响与修复后的三轮|
|---|---|---|
|#439242 · GLM-5.2 / B200 · 尝试 3|第 6 次写入使 34 项发生变化。20 项消失，12 项 ITL 或速度统计与 2 项缓存率被覆盖。P90 ITL 从 98.474453 ms 变为 98.470000 ms|全候选图横坐标从 10.154918 变为 10.155377 tok/s/user，纵坐标为 2,977.17510 tok/s/GPU。详情 GPU 命中率从 17.76% 变为 17.77%。该点受同群其他点支配，始终未进入 4 点前沿。修复后 97 项指标和横坐标均与首轮一致|
|#440062 · GLM-5.2 / MI355X · 尝试 2|第 6 次写入仅改 GPU 缓存命中率。相同命中数 150,956,688，首轮除以 156,309,841 个提示词 token，第二轮回到聚合的分母 157,853,156 并舍入|详情显示从 96.58% 降至 95.63%。该点始终在 6 点前沿，坐标 (74.294205, 9651.09687)。修复后始终显示 96.58%|
|#445010 · Kimi K3 / MI355X · 尝试 2|第 5 次写入将 CPU 命中率 0.008650960957… 写成 0.00865，GPU 命中率 0.928593068728… 写成 0.92859|详情页的 CPU 命中率从 0.87% 变为 0.86%。该点始终在 8 点前沿，坐标 (33.852404, 11984.78628)。修复后三轮均保留服务器计数的比值|

三个点的 TTFT 和每 GPU 吞吐在各轮相等。#439242 的 P90 前沿名单也相等，但列表 API 少了字段，全候选图横坐标发生变化。对每个阶段分别读取单点库和补入公开同群的库，共调用正式 GET 处理器 972 次，其中 612 次为图表视图。旧版有 43 个响应在第二轮发生变化，修复后为 0。轨迹时间线与请求图表可按独立响应核验。 [API 与前沿逐点报告](app.md) · [图表查询清单](app/views.csv)

## 修复与回归

本地提交 `8318b1968` 基于来源指纹补丁 `22bb3c013`，沿用迁移 030。本轮生产逻辑只改共享入库 SQL。在指纹相等的 AgentX 冲突更新中，把已存的 CPU、GPU 缓存率带回新指标对象。当已有 `median_full_response_itl` 而聚合缺该字段时，同时带回完整响应 ITL、用户速度及其展示别名。其余普通指标继续接受映射更新。这样的条件也允许已丢失附件引用的行保有派生值，后续用原 ID 正常补挂。 [修复设计](fix.md) · [补丁与测试](patches/InferenceX-app.patch) · [版本和校验和](versions.json)

|回归|实测结果|
|---|---|
|同源连续三轮|旧版 34 / 1 / 2 项漂移，修复后 0 / 0 / 0。三个点的第一轮在两个版本上一致|
|分别清空轨迹、主日志、两个引用后重入|修复版九组均补挂成功，第三轮引用稳定。按内容摘要确认附件属于有效重试|
|跨来源补传聚合、再传完整无效原件|前者回执 `source_conflict`，后者 `submission_invalid`，目标行写入数均为 0|
|同源双进程竞争|#439242 第二个进程在 upsert 等待第一个进程提交轨迹回填。修复后保住首轮 97 项指标|
|原生数据库测试|四项新断言在旧版失败。修复后 141 个文件、1,879 项测试全通过，DB 类型检查通过|

[36 组对照与 108 次串行入库](replay/scenarios.csv) · [双进程写入](replay/after/race.json) · [原生测试记录](fix/native-tests.txt)

## 证据边界与复核

- 以现行首次完整入库的口径定义规范值。#439242 的旧格式需要从纳秒时间戳复算，应用使用 JavaScript 双精度数。若先做整数相减，个别极短请求的倒数及其标准差会不同。报告保留两套数值。本轮处理重复写入的一致性。281 个指标中其余 40 项涉及外部语料或配置，仅做逐字段对照。 [精度说明](oracle.md) · [覆盖清单](oracle/coverage.json)
- 升级实验先用旧版写两轮，再用新版写第三轮。已经退化的三行仍保有退化值。需要纠正此类存量行时，应先核对工件并显式重算。补挂实验模拟引用缺失、同一套文件仍可读的情况。输入文件集合变化仍按来源冲突处理。 [升级与补挂实验](replay.md)
- 本地重放验证了给定版本和输入下的机制。三个编号对应历史案例，本轮研究各自的有效重试。前沿竞争集来自 2026 年 12 月的公开归档，查询使用历史日期过滤。结果适用于所列查询，生产当年的入库次数及缓存状态超出证据范围。所有写入都在临时本地实例中进行，代码提交留在独立工作树。 [背景快照与过滤条件](app.md)

在本目录执行 `bash verify.sh` 可从归档重算并核对 SQL、API 和补丁。`bash verify.sh --browser` 另检验离线图表与报告。`bash verify.sh --full` 从固定 Git 对象叠加三轮补丁，新建临时库、逐轮导出并还原快照，运行 API、并发和原生回归。完整复现依赖此前案例归档、Bun 1.4.4 与离线依赖缓存、Python 3.11+、PostgreSQL 17、jq、unzip、tar 和 Playwright 浏览器。可设 `JOBS=1` 顺序处理不同点，每个点自身始终串行。 [一键脚本](verify.sh) · [数据库重放](replay/run.sh) · [原始复算](oracle/recompute.py) · [API 重建](app/run.sh) · [原生回归](fix/test.sh)


---

## 哪一次 SQL 写入让指标偏离了复算值

三个点各有两个可定位的时刻。**第一轮 INSERT 写入的是聚合映射值**，其中部分数值与最终展示口径已有差异。**第二轮冲突 UPDATE 将已经正确的值改回聚合映射值**，这一步构成重复入库引起的退化。以下序号来自本地触发器，按每个独立数据库的目标行计数。三个公开编号用于定位原始案例，重放输入取对应的有效重试，本地先分配 ID 1。 [逐字段对照](replay/fields.csv) · [逐次写入 SQL](replay/events.csv)

|目标|首轮写入 1–3|首轮写入 4–5|第二轮唯一一次写入|第三轮|
|---|---|---|---|---|
|#439242|插入聚合、挂日志、挂轨迹|第 4 次将 CPU、GPU 命中率更新为服务器计数之比。第 5 次补 32 个完整响应 ITL、用户速度及其别名，其中新增 20 个键|第 6 次删去 20 键，另改 14 值。97 键变 77 键|第 7 次重复第二轮结果|
|#440062|插入聚合、挂日志、挂轨迹|第 4 次改 GPU 命中率分母。第 5 次补 ATOM KV 池容量|第 6 次只覆盖 GPU 命中率，已有的 KV 容量保留，仍为 90 键|第 7 次重复第二轮结果|
|#445010|插入聚合、挂日志、挂轨迹|第 4 次将 CPU、GPU 命中率更新为全精度比值|第 5 次将二者写回五位小数，仍为 94 键|第 6 次重复第二轮结果|

三点第 3 次至首轮末次写入属于**同一事务**。SQL 触发器逐条记录事务内的状态，外部读者在该事务提交后看到整组回填。此前聚合行与日志关联分别提交，因此首轮完成前确实有只含聚合口径的可见阶段。第二、三轮的目标行均只有一次冲突更新，各自提交。用阶段结束后的数据库快照测量 API，避开了事务内部状态。 [#439242 行与事务号](replay/before/439242-repeat.json) · [#440062](replay/before/440062-repeat.json) · [#445010](replay/before/445010-repeat.json)

### 聚合、主行与附件任务的职责

1. CI 准备阶段从工件解压相同成员，逐轮以成员 SHA-256 对照发布回执中的文件摘要和归档。入库映射把嵌套统计展开，例如 `request_metrics.latency.itl.p50` 映射成 `median_itl`。若聚合提供完整响应 ITL，应用据其设置 ITL 与速度别名。#439242 的旧聚合缺这组字段。CSV 中 `aggregate_path` 指向聚合中同名口径，`first_sql` 展示实际映射结果，二者可因别名选择及归一化而不同。 [展平规则](https://github.com/SemiAnalysisAI/InferenceX-app/blob/3aa13aded9b8636c8c1ef3594f8a75303415ee7f/packages/db/src/etl/agentic-v3-flatten.ts#L67-L86) · [入库映射](https://github.com/SemiAnalysisAI/InferenceX-app/blob/3aa13aded9b8636c8c1ef3594f8a75303415ee7f/packages/db/src/etl/benchmark-mapper.ts#L224-L229) · [别名选择](https://github.com/SemiAnalysisAI/InferenceX-app/blob/3aa13aded9b8636c8c1ef3594f8a75303415ee7f/packages/db/src/etl/full-response-interactivity.ts#L154-L177)
2. 上一版来源校验对同源冲突允许更新。旧 SQL 将 `excluded.metrics` 写入目标行，仅显式带回 `kv_cache_pool_tokens`。JSONB 整体赋值会删除新对象缺少的键，并覆盖同名字段。指纹比较验证输入身份，整行的最终值还取决于后续附件任务。 [上游冲突更新](https://github.com/SemiAnalysisAI/InferenceX-app/blob/3aa13aded9b8636c8c1ef3594f8a75303415ee7f/packages/db/src/etl/benchmark-ingest.ts#L108-L127) · [本地基线的指纹条件](../agentx-mixed-provenance/patches/InferenceX-app.patch)
3. 首轮轨迹任务从 profile 计算完整响应统计，从服务器导出计算缓存命中率。写入轨迹与缓存率，若原行缺 `median_full_response_itl` 再写完整响应统计。#440062、#445010 的聚合已经带它，所以仅缓存率发生重入漂移。 [计算](https://github.com/SemiAnalysisAI/InferenceX-app/blob/3aa13aded9b8636c8c1ef3594f8a75303415ee7f/packages/db/src/etl/trace-replay-ingest.ts#L200-L228) · [写入](https://github.com/SemiAnalysisAI/InferenceX-app/blob/3aa13aded9b8636c8c1ef3594f8a75303415ee7f/packages/db/src/etl/trace-replay-ingest.ts#L411-L443)
4. 同源重入时，轨迹引用仍在。预检筛选空引用，事务内上锁后也复查。已挂接的行跳过上传及其回填。**基线第二轮的唯一事件已经包含全部 37 项差异**，其后 API 从该行读取。各轮累计 CLI 回执均能显示成功，因此仅检查作业退出码无法发现退化。 [预检](https://github.com/SemiAnalysisAI/InferenceX-app/blob/3aa13aded9b8636c8c1ef3594f8a75303415ee7f/packages/db/src/etl/trace-replay-ingest.ts#L461-L475) · [事务复检](https://github.com/SemiAnalysisAI/InferenceX-app/blob/3aa13aded9b8636c8c1ef3594f8a75303415ee7f/packages/db/src/etl/trace-replay-ingest.ts#L289-L300)

### 六组对照与并发

每个版本、每个点各跑六组，每组连续执行三次正常入库入口，共 36 组、108 次。每组从独立迁移库开始。主实验保持三个 ZIP 不变，另五组改变初始状态或后续输入。检查目标主行、主键、指纹、原始轨迹与主日志的解压摘要、引用及行数，使用真实写入回执。 [场景与引用 ID](replay/scenarios.csv) · [断言脚本](replay/check.py)

|场景|结果与判别意义|
|---|---|
|连续三次相同有效 ZIP|基线第二次发生漂移，第三次稳定在漂移值。修复后三轮主行及附件引用完全相等|
|第一轮后仅清空轨迹引用|基线第二轮重建轨迹并回填，第三轮再退化。修复后第二轮补挂成功，第三轮复用|
|仅清空主日志引用|基线第二轮补挂日志，但仍退化。修复后补挂成功且指标一致|
|同时清空两个引用|基线第二轮恢复，第三轮退化。修复后两种附件都补挂且保持指标。清空操作仅改外键，旧附件记录仍在，重新链接会分配新 ID，第三轮附件总数稳定|
|第二轮换成原件的聚合文件，第三轮换成完整无效原件|第二轮缺原始有效性判定，由指纹条件拒绝并回执 `source_conflict`，第三轮由 `submission_invalid` 拒绝。两轮均零目标行写入，事务版本 `xmin` 相同|
|先用旧版入库两次，再用新版入库|已退化的值仍在。此补丁是写入时的预防措施。核实并修正既有退化需要重算或显式纠正|

另以 #439242 两个真实 CI 进程写入同一有效件。用 PostgreSQL advisory lock 暂停第一次轨迹关联事务，观察另一个进程的 upsert 实际等待该事务，随后放行。基线最终指标摘要等于串行第二轮，修复后等于独立复算通过的第一轮。两边附件均来自有效件。并发实验覆盖这一具体交错。 [并发脚本](replay/race.py) · [基线记录](replay/before/race.json) · [修复记录](replay/after/race.json)

### 复现条件

在前一案例的固定源码上叠加本轮补丁，调用 `prepare-ci-artifacts`、`ingest-ci-run` 与 `check-database-writes.sh`。使用 Bun 1.4.4、PostgreSQL 17.11、隔离环境与本机回环连接，离线 GitHub 适配器提供已封存的 ZIP 和元数据。单点重放将轨迹工作线程数定为 1，每点三轮串行。临时 SQL 观察器记录每次目标行写入，把 SQL 文本上限扩为 16 KiB，并存储事务号、前后指标与附件摘要。每轮 pg_dump 导出实际业务库供 API 恢复，观察器在导出时移除。已封存的 JSON 记录保留完整指标，完整数据库快照由脚本按需生成。 [重放脚本](replay/stages.py) · [隔离数据库启动脚本](replay/run.sh) · [CI 适配器](../agentx-mixed-provenance/current/replay.py) · [观察器](../agentx-mixed-provenance/history/observe.sql)

逐字段表按三个点的 97、90、94 个数据库指标键排列，覆盖 281 个“点 × 指标”。`<absent>` 表示缺键，空白 `oracle` 表示独立复算范围以外。聚合文件不参与修改，原始嵌套对象保存在每份重放 JSON 的 `aggregate` 中。全行判等使用 `to_jsonb(benchmark_results)`，包括外键和来源指纹。数据库仍执行正常 UPDATE，并产生事务版本、序列和回执。这里的幂等性对应用户可读数据，以及正常重复时附件数量和引用的稳定性。


---

## 从原始轨迹确定重入后应保留的值

**【已证实事实】三份工件的首次完整入库值有独立依据。** 从原始请求、服务器计数、日志和汇总复算了 241 个数据库指标，包含全部 37 个漂移字段。第一次完整入库后，241 个值与复算结果逐项精确相等。修复前，第二次写入使 20 个键消失、17 个值改变，第三次沿用偏离后的结果。修复后，三次完整入库均与复算值相同，第二、三次的每条行级 SQL 写入也保持这些值。仅比较第二次和第三次是否相等，会把已经失去派生指标的状态判为通过。

[37 项逐字段核验](oracle/drift.csv)列出每个键最早获得规范值的 SQL 序号、首次重入覆盖序号、复算值和修复前后实测值。`[missing]` 表示 JSON 对象里没有这个键。[全部规范值](oracle/values.json)和[覆盖范围](oracle/coverage.json)可用于独立复核。下文的点 ID 作为定位槽位的标签，使用的是这些点的有效重试。

|槽位|有效原始 / 聚合工件|全部请求 / 测量成功|内容 ITL / 全响应 ITL 样本|独立复算 / 首次 DB 字段|键消失 / 值变化|
|---|---|---:|---:|---:|---:|
|#439242|9012457399 / 9012455535|832 / 655|653 / 653|84 / 97|20 / 14|
|#440062|9211896755 / 9211895828|1,133 / 1,046|1,045 / 1,045|76 / 90|0 / 1|
|#445010|11874120780 / 11874035970|2,816 / 2,543|2,517 / 2,542|81 / 94|0 / 2|

### #439242 的 32 个延迟与交互速度字段

旧版聚合只含内容 ITL，原始记录没有显式的 `full_response_inter_token_latency`。**首次入库在第 5 次目标行写入时，利用 profile 填出全响应 ITL；第二次入库的第 6 次写入移除了这次计算的结果。** 数据库里原本有四组字段，分别为 `full_response_itl`、`full_response_intvty`、`itl`、`intvty`。每组含平均数、中位数、P75、P90、P95、P99、P99.9 和总体标准差。前两组的 16 个键全部消失。后两组丢失 P99、P99.9 共四个键，余下 12 个值回到聚合映射的精度和口径。加上两项缓存率，合计 34 项漂移。

复算时从 832 条记录中过滤 177 条预热，保留 655 条成功测量。对可计算的 653 条，每条取 `((end_ns − start_ns) / 10⁹ − TTFT秒) / (输出token数 − 1)`。先按 App 的 JavaScript 数值语义处理绝对纳秒时间，再计算差值。按 ITL 排序，在 `(n−1)q` 位置线性插值。交互速度的分位值是相应 ITL 分位值的倒数。其标准差是逐请求 ITL 的倒数的总体标准差。参照[App 采样与优先级](../agentx-mixed-provenance/worktrees/InferenceX-app/packages/db/src/etl/full-response-interactivity.ts#L66-L133)和[统计实现](../agentx-mixed-provenance/worktrees/InferenceX-app/packages/db/src/queries/agentic-shared.ts#L85-L100)。这批数据的 P90 ITL 首次为 0.09847445300707797 秒，重入变为 0.09847 秒。P90 交互速度从 10.154918046898151 变为 10.155377272265664 token/s。每 GPU 吞吐始终为 2,977.17510 token/s。

**精度界限。** 本报告的规范值指当前首次完整入库算法的结果。另以整数纳秒先相减计算数学参考值。对于 #439242，单条 ITL 的最大绝对差为 146 纳秒。第 233 行仅有两个输出 token，按整数相减得到约 117.799 微秒，先转双精度再相减得到约 117.870 微秒。取倒数后分别约为 8,489.04 和 8,483.92 token/s。整组交互速度的标准差相应为 343.46577548637936 与 343.2749979705701。字段幂等性以 App 的既有口径为准，迁移到更高精度的时间戳算法需另做指标版本管理。

另两份有效重试的聚合均已有显式全响应 ITL。App 保留其五位小数并优先用于图表别名，交互速度别名由该舍入后 ITL 取倒数。这两个点未发生 ITL 漂移。#445010 的内容与全响应有效样本数相差 25，分别按自身有效记录计算分位数。[三组聚合对照](oracle/check.py)核对内容 ITL、显式全响应 ITL 和内容交互速度与工件中的统计量一致。

### 五个缓存率来自服务器计数

逐请求 JSONL 本身不能区分服务器从 GPU、主机读出的缓存 token。另读同一 ZIP 里的 `server_metrics_export.json`，排除预热指标区，将每个相关计数器正式测量的时间片总计相加，再核对每条序列的 `stats.total`。三个工件对每个所需标签只有一条序列，时间戳无重复。[输入与计数明细](oracle/inputs.json)保留完整分子、分母和成员 SHA-256。App [汇总时间片](../agentx-mixed-provenance/worktrees/InferenceX-app/packages/db/src/etl/compute-chart-series.ts#L830-L854)后[计算缓存率](../agentx-mixed-provenance/worktrees/InferenceX-app/packages/db/src/etl/trace-replay-ingest.ts#L96-L115)。

|点与字段|计数相除，首次入库|第二、三次入库，修复前|首次偏离|
|---|---|---:|---|
|#439242 GPU|22,375,616 / 125,953,429 = 0.1776499153508556|0.17765|序号 6|
|#439242 CPU|18,669,248 / 125,953,429 = 0.14822341994357296|0.14822|序号 6|
|#440062 GPU|150,956,688 / 156,309,841 = 0.9657529368224487|0.95631|序号 6|
|#445010 GPU|369,647,616 / 398,072,771 = 0.9285930687281296|0.92859|序号 5|
|#445010 CPU|3,443,712 / 398,072,771 = 0.00865096095708591|0.00865|序号 5|

四个 SGLang 和 vLLM 数值回到五位小数。**ATOM #440062 的差异涉及分母**。其[生产聚合代码](https://github.com/SemiAnalysisAI/InferenceX/blob/86b4838bee9107d22b839914aee3bf01a3b823d7/inferencex-e2e/infx/results/agentic/backends/atom.py#L52-L74)使用 `prefix_cache_full_tokens` 的 157,853,156，得到 0.95631。App 将同一分子除以 `prompt_tokens` 的 156,309,841，得到 0.9657529368。两者约差 0.9443 个百分点。原聚合与 App 使用不同指标定义，现有数据足以复现两种比率，无法证明哪种分母更能描述全部请求。幂等修复保留 App 已对外提供的首次值。五个缓存率都是首次运行的第 4 次目标行更新得到规范值，第二遍的冲突 upsert 将它们覆盖。[逐事件实验](replay/before/440062-repeat.json)保留每次写入前后的完整 JSON。

### 复算范围和操作

[独立脚本](oracle/recompute.py)仅使用 Python 标准库和[十份工件清单中的三份有效重试](../agentx-history-correction/seed/expected.json)。生成规范值时不读取任何被测数据库、API 响应或 App 函数。核对 ZIP、汇总、聚合及 profile 身份后，按成功的 profiling 请求计算 TTFT、端到端延迟、输入和输出长度、ITL、交互速度、完成数及 QPS。吞吐的时间窗为最早一个成功请求开始至最后一个成功请求结束的跨度，用成功请求的 token 总数除以跨度与 GPU 数。服务器 token 计数独立保留，不能代替这一分子。其他字段按服务器计数、KV 容量日志或原始汇总复算。理论缓存命中率只核验原始汇总的百分数到数据库比率的转换，未重建外部语料的理论缓存上限。40 个未独立复算字段包括 18 个依赖外部语料的预期输出长度统计与 22 个运行配置字段，名单见[覆盖说明](oracle/coverage.json)。

`values.json` 的 `raw` 保存未舍入的参考值，`value` 保存本次应维持的入库值。`policy` 以 `round5` 结尾时保留五位小数，`profile_binary64` 使用 App 的时间戳精度，`inverse_rounded_itl` 在舍入延迟后取倒数，`server_profile` 为服务器时间片计数相除。实际比对用数值精确相等，区分缺键与 null。在案例目录执行以下命令可离线复核。

```bash
python3 -B oracle/recompute.py --check
python3 -B oracle/check.py
```

第一条重新解压真实原件并验证独立输出。第二条对照聚合、两版数据库各三次完整写入，以及后两次每条 SQL 的即时结果。传入新的 replay 目录可验证重新运行的数据库实验。本节验证的是相同工件重入时的指标语义，未执行新 GPU 测量，也没有重新定义既有指标。


---

## 第二次入库改变了哪些 API 读数

[交互比较三轮的坐标与字段](app/explore.html) · [逐点汇总](app/points.csv) · [逐响应逐字段差分](app/changes.csv) · [全部图表查询及入选 ID](app/views.csv) · [响应核验摘要](app/summary.json)

**【已证实事实】修复前，三个测点在第二轮均向用户返回了变化的指标，第三轮保留第二轮的结果。** #439242 的变化影响图上横坐标，#440062 的变化直接体现在详情页的 GPU 缓存命中率，#445010 的 CPU 命中率落在百分比舍入边界附近。三个点的同日前沿成员均不变。修复后，三个点的首轮输出与原版本首轮相同，第二轮、第三轮所有受测响应均与首轮相同。完整流程见[写入实验](replay.md)，正确值的依据见[独立复算](oracle.md)。

### 完整点查询与历史查询返回不同数目的字段

| 历史槽位 | 按运行查询，首轮 → 第二轮指标键总数 | 完整点 / 历史查询变动字段数 | 服务器详情中的变化 | 同群 27 条 URL 中响应变化数 |
|---|---:|---:|---|---:|
| #439242 | 97 → 77 | 34 / 30 | GPU 和 CPU 两项命中率精度受损 | 8 |
| #440062 | 90 → 90 | 1 / 1 | GPU 命中率从 0.9657529368224487 降至 0.95631 | 4 |
| #445010 | 94 → 94 | 2 / 2 | GPU 从 0.9285930687281296 变为 0.92859，CPU 从 0.00865096095708591 变为 0.00865 | 4 |

按运行和按日期查到的目标点，完整 `metrics` 均逐键等于该轮数据库记录。#439242 有 **20 个键消失，14 个键数值变化**。消失的包括 16 个完整响应 ITL 或其倒数字段，以及常规 P99、P99.9 的 ITL 和倒数。其余 12 个常规 ITL 或速度字段及两项缓存率仍存在。差分 CSV 用 `<absent>` 区分缺键与 JSON 空值。[历史查询](../../InferenceX-app/packages/db/src/queries/benchmarks.ts#L343-L357)为缩小响应移除十个均值或标准差，其中包含四个受影响的字段，因此只显示 30 项变化。

[服务器指标接口](../../InferenceX-app/packages/db/src/queries/trace-server-metrics.ts#L216-L237)从性能行读取命中率放入 `meta`，本实验的服务器时间序列原样保留。按[详情页百分比格式](../../InferenceX-app/packages/app/src/components/inference/agentic-point/point-summary.tsx#L53-L55)，#440062 的 [GPU 命中率](../../InferenceX-app/packages/app/src/components/inference/agentic-point/point-summary.tsx#L117-L125)从 **96.58% 降至 95.63%**，原值相差约 0.9443 个百分点。另两点的精度变化恰好跨越显示边界。#439242 的 GPU 命中率由 17.76% 变成 17.77%，#445010 的 CPU 命中率由 0.87% 变成 0.86%。这里用返回值执行相同的 JavaScript 格式化表达式，已在[浏览器检查](app/check_browser.py)中复核。三个点的请求时间线、请求图紧凑元组、轨迹可用性、轨迹聚合、归一化速度响应、同配置详情列表均保持一致。时间线与请求图各含 832、1,133、2,816 条请求。由此可在同一次查询实验里区分性能行的变化与附件内容。

### 曲线发生位移，入选名单是否也会变

下表限定各自发布日、模型组、同 GPU 和 FP4，包含所有框架。横轴取 P90 用户速度（tok/s/user），纵轴取每 GPU 总吞吐（tok/s/GPU）。候选数取自不设最优筛选的视图，前沿数取自同时启用 `optimal=true` 和 `best=true` 的视图。

| 测点、日期及 GPU | 修复前首轮坐标 | 修复前第二、三轮坐标 | 修复后三轮 | 候选 / 前沿，全部轮次 |
|---|---|---|---|---|
| #439242，08-08，B200 | (10.154918047, 2977.17510) | (10.155377272, 2977.17510) | 均保持首轮 | 5 / 4，目标未入选 |
| #440062，08-19，MI355X | (74.294205052, 9651.09687) | 同首轮 | 均保持首轮 | 17 / 6，目标入选 |
| #445010，10-15，MI355X | (33.852403521, 11984.78628) | 同首轮 | 均保持首轮 | 22 / 8，目标入选 |

**#439242 的横轴由完整响应口径退回旧值。** [视图变换](../../InferenceX-app/packages/app/src/lib/benchmarks/benchmark-transform.ts#L74-L139)优先选择完整响应 ITL，再取所选分位数的倒数。首轮 P90 为 0.09847445300707797 秒，第二轮完整响应字段消失，常规 P90 为 0.09847 秒。P75 的横坐标也从 19.491382385 变为 19.493177388。以同组 #439243 为例，其 P90 坐标 (72.244311547, 6561.50642) 两轴均更优，因此目标始终在前沿之外。只在单点库查询时，它是唯一候选，位移直接体现在前沿上。加入同群后，位移仍可在未筛选图中观测，前沿响应保持完全相同。[正式筛选](../../InferenceX-app/packages/app/src/lib/views-api/series.ts#L374-L450)还考虑硬件与框架所属系列，表中使用最终入选结果。

#440062、#445010 的变化只涉及缓存率，所选吞吐图的两个坐标未使用这些字段。指定运行下的前沿结论与历史日期一致。归档最新截面内三个目标均已被其他运行取代，最新图不受影响。按当日查询 TTFT 或端到端延迟横轴也未见变化。所有情况下，同群其他点的历史 API 字段与所测曲线中的坐标、筛选标志均保持一致。结论针对[所列视图](app/views.csv)，未推及使用缓存率的其他计算器或任意价格假设。

### 如何从实际数据库状态重建读数

1. 每个版本、每点连续入库三次，每轮提交后导出 PostgreSQL 自定义格式快照，共 18 份。[还原器](app/restore.py)在独立临时实例依次读取每轮的实际状态，先查原单点库，然后在同库加入同群邻点。三种槽位分开实验，临时目标 ID 均为 1，图中用原发布 ID 标记其来源。邻点补入前后校验目标整行未发生变化，配置和来源运行按真实键对齐。GLM-5.2/5.3 使用[公开快照](../agentx-current-replay/frontier/public/http.json)中的 549 点和 75 个运行，Kimi K3 使用[历史清单](../agentx-validity-history/population/points.jsonl)中的 431 点和 44 个运行。每次仅替换研究中的那个槽位，邻点保留公开值。竞争集按 2026 年 12 月归档重建，邻点仅有公开字段，未恢复其私有列或全部附件。
2. [采集器](app/capture.ts)以只读数据库角色调用正式 Next.js GET，每种状态使用独立 Bun 进程和 Next 临时缓存。单点与同群共 36 种状态，每种查 27 条 URL，其中 17 条为图表。读路径固定于 `3aa13aded9`，入库版本差异由数据库快照承载。全程 **972 次 GET 均为 200**，含 612 次图表查询。采集在本地直接调用处理器，未经过公网 HTTP、CDN 或 Blob 缓存。归档的是规范化 JSON，对象按键排序，基准列表按 ID 排序，请求与曲线数组保留原序。
3. [完整响应清单示例](app/evidence/before-439242-2-cohort.json)按 URL 指向 SHA-256 命名的压缩对象，全部响应去重后共 175 个。[校验器](app/check.py)核对对象哈希、每轮 SQL 与 API 的完整指标、候选和前沿 ID，并比较所有 JSON 叶字段。修复前仅第二轮有差异，单点与同群合计 43 个响应变化，累计 243 项叶字段变化，同一指标可在多处出现。修复后全部归零，且两个版本的首轮响应完全一致。相同 URL 本地重复查询检验的是入库结果在 API 上是否稳定。网页中的坐标来自正式图表 GET，未复测生产页面的缓存或发布过程。

```bash
python3 -B app/check.py
python3 -B app/strict.py app/evidence before   # 预期退出码 1
python3 -B app/strict.py app/evidence after    # 预期退出码 0
# 如有 replay 逐轮产生的快照目录，可独立重建全部路由响应
bash app/run.sh "$dumps" "$fresh_output"
python3 -B app/check.py "$fresh_output"
```

[完整复现](verify.sh)会重新生成所需的临时快照。建议将完整响应逐键相等、首轮与独立复算相符分别纳入验收。仅检查重复后的第二、三轮，或仅检查前沿名单，都无法识别本次第二轮回退。


---

## 同源重入时保留已回填的指标

【已证实事实】来源指纹约束哪些工件有权更新同一测点。指标最终取值还取决于写入顺序。第一次入库时，聚合先写，随后轨迹任务更新缓存命中率，并在需要时回填完整响应的 ITL 与交互速度。第二次入库时，同一份聚合获准更新，原 SQL 覆盖这些派生字段。已有轨迹链接又使回填任务跳过。**首次偏离发生在第二次聚合 upsert 本身。第三次重复保留第二次的偏差。** [三点逐字段差异](oracle/drift.csv)覆盖 37 项，第一轮的值均与按原始来源复算的结果一致。

[本次增量补丁](patches/InferenceX-app.patch)只修改一个生产函数 `bulkIngestBenchmarkRows`，另外修改其测试和操作文档。基线为带有效性和来源检查的本地提交 `22bb3c0139f816011f32d4cec3c4546b7d615e22`，修复提交为 `8318b1968eb6304d5a97f857ecec5fc66206eaaa`。无新增迁移，无生产写入，无推送。[版本清单](versions.json)记录提交、树对象和补丁 SHA-256。

### 为什么在聚合写入时修复

| 写入步骤 | 基线的实际行为 | 本次处理 |
|---|---|---|
| 绑定输入 | [CI 确定附件并绑定来源](worktrees/InferenceX-app/packages/db/src/ingest-ci-run.ts#L723-L755)。数据库在唯一键冲突的行锁内校验 64 位十六进制指纹相等，缺失或不同均拒绝。 | [来源条件与返回 ID 的 SQL](worktrees/InferenceX-app/packages/db/src/etl/benchmark-ingest.ts#L162-L173)不变，跨来源写入得不到后续挂附件的 ID。 |
| 更新测点 | [基线 SQL](../agentx-mixed-provenance/worktrees/InferenceX-app/packages/db/src/etl/benchmark-ingest.ts#L116-L130)使用传入的 `metrics`，只额外保留已有的 `kv_cache_pool_tokens`。整份聚合并不包含完整的轨迹回填结果。 | [修复 SQL](worktrees/InferenceX-app/packages/db/src/etl/benchmark-ingest.ts#L123-L147)在同一条 UPDATE 内，将已知的派生字段合回新 JSONB，避免事后补写期间出现错误值。 |
| 挂载轨迹 | [CI 查询未挂载的 ID](worktrees/InferenceX-app/packages/db/src/ingest-ci-run.ts#L916-L932)，[查询只返回空链接](worktrees/InferenceX-app/packages/db/src/etl/trace-replay-ingest.ts#L161-L172)。首次挂载在[同一事务](worktrees/InferenceX-app/packages/db/src/etl/trace-replay-ingest.ts#L408-L444)中链接并回填。 | 保留跳过已挂载轨迹的优化。同源更新仍返回原 ID，缺失链接可以完成，已存在的附件无需重复上传。 |

#### 字段选择

- 对 AgentX 仅保留旧 JSONB 中实际存在的 `server_cpu_cache_hit_rate` 和 `server_gpu_cache_hit_rate`。[原回填器](worktrees/InferenceX-app/packages/db/src/etl/trace-replay-ingest.ts#L233-L253)按服务器计数写 GPU 值，CPU 值可用时才写。这里直接保留数据库数值，无再次舍入。#440062 的 GPU 比率曾从 `0.9657529368224487` 切到 `0.95631`，#445010 的两项变化体现精度损失。
- 对延迟和交互速度，沿用首次回填的判断条件。**已有 `median_full_response_itl` 且传入聚合缺此键**时，保留 `full_response_itl`、`full_response_intvty`、`itl`、`intvty` 四组字段。每组覆盖 `mean`、`median`、`p75`、`p90`、`p95`、`p99`、`p99.9` 和 `std`，最多 32 项。字段名采用[已有统计量定义](worktrees/InferenceX-app/packages/db/src/etl/full-response-interactivity.ts#L5-L13)，对应[生成器](worktrees/InferenceX-app/packages/db/src/etl/full-response-interactivity.ts#L116-L129)和[公共别名](worktrees/InferenceX-app/packages/db/src/etl/full-response-interactivity.ts#L154-L177)。#439242 同时涉及这 32 项和两个缓存字段，其中 20 个键消失、14 个值变化。若传入聚合已带完整响应中位数，沿用原有的聚合优先规则。
- 保留逻辑**不依赖 `trace_replay_id` 当前是否为空**。已回填的行若被清空链接，修复后的聚合 upsert 仍保留其指标，随后可用同一组输入补挂轨迹。即使补挂中断，也不会先丢失这些值。对从未挂载过轨迹的行，原挂载流程仍负责第一次回填。
- `metrics` 内其他字段使用新输入，外部功耗审计可按原规则刷新，过期键也可以移除。非 AgentX 的 SQL 结果保持原语义。无需读取原始大附件来重建每次重入的指标。

### 原生回归与复现

原生测试使用 PGlite 实际执行 SQL，以三条合成请求的 10、20、30 毫秒完整响应 ITL 调用轨迹准备函数，缓存比率在测试中作为预先准备好的任务输出传入。测试重点是各次写入前后的状态，真实工件计算见[独立复算](oracle.md)，完整 CLI 的数据库实测见[逐次写入](replay.md)。

| 验证项 | 断言 |
|---|---|
| [连续三次](worktrees/InferenceX-app/packages/db/src/etl/benchmark-ingest-upsert.test.ts#L181-L227) | 第一遍挂载后有精确指标。第二、三遍在聚合 SQL 返回时及附件任务结束后分别比较整行，包含全部键、值和链接。 |
| [链接丢失与独立字段](worktrees/InferenceX-app/packages/db/src/etl/benchmark-ingest-upsert.test.ts#L229-L262) | 清空轨迹链接后，补挂前的指标也稳定。另用同源输入模拟外部字段变化，功耗字段可更新，过期键可删除，无完整响应回填时普通 ITL 可刷新。 |
| [中断再试](worktrees/InferenceX-app/packages/db/src/etl/benchmark-ingest-upsert.test.ts#L264-L283) | 分别只缺主日志、只缺轨迹、两者均缺。重入返回同一测点 ID，结尾两类附件均存在，原有链接不变。 |
| [跨来源对照](worktrees/InferenceX-app/packages/db/src/etl/benchmark-ingest-upsert.test.ts#L130-L179) | 保留原有冲突、未知来源、延迟挂载和同批其他测点的测试。被拒行不会获得可供挂载的 ID。 |

在本案例目录运行以下命令。第二条从固定公开提交导出到临时目录，依次应用前两份本地补丁和本次增量，先在前版执行新测试并检查四个预期失败，再运行修复版类型检查和数据库包全量测试。默认离线，需要 Bun 1.4.4 和已缓存的锁定依赖。仅当需要下载锁定依赖时可设置 `ONLINE_INSTALL=1`。命令不连接生产库。

```bash
python3 patches/verify.py
bash fix/test.sh
```

[修复前的局部测试](fix/red.log)为 13 通过、4 失败，[修复后](fix/green.log)为 17 通过、0 失败。额外[中间版本负对照](fix/link-red.log)展示仅保护已挂载行时，清空链接的测试仍失败。[从补丁重建的结果](fix/native-tests.txt)为类型检查通过，141 个文件共 **1,879 项通过、0 项失败**。[校验脚本](patches/verify.py)以隔离的 Git 索引重建并验证最终树对象。

### 适用边界

**保证覆盖同版本计算规则下、输入完整且指纹相同的测点。** 补挂指本次输入一直包含该附件，数据库之前未完成挂载或链接后来丢失。若后来在工件目录新增文件，来源指纹会变化，仍按跨来源冲突拒绝。保护的是逻辑指标和可访问的附件，SQL 仍可执行 UPDATE、生成回执和推进序列。

这项修复不校正已漂移的历史值。指纹本身不能证明每个旧字段计算正确，也不记录派生算法版本。独立复算是这三个点采用首次结果作为基准的依据。存量疑点和未来有意更改口径的场景需要另行核验并显式纠正。新增轨迹派生字段时应同时更新字段清单和整行重入测试。当前三点覆盖的框架和工件不能证明其他写入器或所有配置都具备同样的幂等性。
