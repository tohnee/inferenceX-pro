# 哪一次 SQL 写入让指标偏离了复算值

三个点各有两个可定位的时刻。**第一轮 INSERT 写入的是聚合映射值**，其中部分数值与最终展示口径已有差异。**第二轮冲突 UPDATE 将已经正确的值改回聚合映射值**，这一步构成重复入库引起的退化。以下序号来自本地触发器，按每个独立数据库的目标行计数。三个公开编号用于定位原始案例，重放输入取对应的有效重试，本地先分配 ID 1。 [逐字段对照](replay/fields.csv) · [逐次写入 SQL](replay/events.csv)

|目标|首轮写入 1–3|首轮写入 4–5|第二轮唯一一次写入|第三轮|
|---|---|---|---|---|
|#439242|插入聚合、挂日志、挂轨迹|第 4 次将 CPU、GPU 命中率更新为服务器计数之比。第 5 次补 32 个完整响应 ITL、用户速度及其别名，其中新增 20 个键|第 6 次删去 20 键，另改 14 值。97 键变 77 键|第 7 次重复第二轮结果|
|#440062|插入聚合、挂日志、挂轨迹|第 4 次改 GPU 命中率分母。第 5 次补 ATOM KV 池容量|第 6 次只覆盖 GPU 命中率，已有的 KV 容量保留，仍为 90 键|第 7 次重复第二轮结果|
|#445010|插入聚合、挂日志、挂轨迹|第 4 次将 CPU、GPU 命中率更新为全精度比值|第 5 次将二者写回五位小数，仍为 94 键|第 6 次重复第二轮结果|

三点第 3 次至首轮末次写入属于**同一事务**。SQL 触发器逐条记录事务内的状态，外部读者在该事务提交后看到整组回填。此前聚合行与日志关联分别提交，因此首轮完成前确实有只含聚合口径的可见阶段。第二、三轮的目标行均只有一次冲突更新，各自提交。用阶段结束后的数据库快照测量 API，避开了事务内部状态。 [#439242 行与事务号](replay/before/439242-repeat.json) · [#440062](replay/before/440062-repeat.json) · [#445010](replay/before/445010-repeat.json)

## 聚合、主行与附件任务的职责

1. CI 准备阶段从工件解压相同成员，逐轮以成员 SHA-256 对照发布回执中的文件摘要和归档。入库映射把嵌套统计展开，例如 `request_metrics.latency.itl.p50` 映射成 `median_itl`。若聚合提供完整响应 ITL，应用据其设置 ITL 与速度别名。#439242 的旧聚合缺这组字段。CSV 中 `aggregate_path` 指向聚合中同名口径，`first_sql` 展示实际映射结果，二者可因别名选择及归一化而不同。 [展平规则](https://github.com/SemiAnalysisAI/InferenceX-app/blob/3aa13aded9b8636c8c1ef3594f8a75303415ee7f/packages/db/src/etl/agentic-v3-flatten.ts#L67-L86) · [入库映射](https://github.com/SemiAnalysisAI/InferenceX-app/blob/3aa13aded9b8636c8c1ef3594f8a75303415ee7f/packages/db/src/etl/benchmark-mapper.ts#L224-L229) · [别名选择](https://github.com/SemiAnalysisAI/InferenceX-app/blob/3aa13aded9b8636c8c1ef3594f8a75303415ee7f/packages/db/src/etl/full-response-interactivity.ts#L154-L177)
2. 上一版来源校验对同源冲突允许更新。旧 SQL 将 `excluded.metrics` 写入目标行，仅显式带回 `kv_cache_pool_tokens`。JSONB 整体赋值会删除新对象缺少的键，并覆盖同名字段。指纹比较验证输入身份，整行的最终值还取决于后续附件任务。 [上游冲突更新](https://github.com/SemiAnalysisAI/InferenceX-app/blob/3aa13aded9b8636c8c1ef3594f8a75303415ee7f/packages/db/src/etl/benchmark-ingest.ts#L108-L127) · [本地基线的指纹条件](../agentx-mixed-provenance/patches/InferenceX-app.patch)
3. 首轮轨迹任务从 profile 计算完整响应统计，从服务器导出计算缓存命中率。写入轨迹与缓存率，若原行缺 `median_full_response_itl` 再写完整响应统计。#440062、#445010 的聚合已经带它，所以仅缓存率发生重入漂移。 [计算](https://github.com/SemiAnalysisAI/InferenceX-app/blob/3aa13aded9b8636c8c1ef3594f8a75303415ee7f/packages/db/src/etl/trace-replay-ingest.ts#L200-L228) · [写入](https://github.com/SemiAnalysisAI/InferenceX-app/blob/3aa13aded9b8636c8c1ef3594f8a75303415ee7f/packages/db/src/etl/trace-replay-ingest.ts#L411-L443)
4. 同源重入时，轨迹引用仍在。预检筛选空引用，事务内上锁后也复查。已挂接的行跳过上传及其回填。**基线第二轮的唯一事件已经包含全部 37 项差异**，其后 API 从该行读取。各轮累计 CLI 回执均能显示成功，因此仅检查作业退出码无法发现退化。 [预检](https://github.com/SemiAnalysisAI/InferenceX-app/blob/3aa13aded9b8636c8c1ef3594f8a75303415ee7f/packages/db/src/etl/trace-replay-ingest.ts#L461-L475) · [事务复检](https://github.com/SemiAnalysisAI/InferenceX-app/blob/3aa13aded9b8636c8c1ef3594f8a75303415ee7f/packages/db/src/etl/trace-replay-ingest.ts#L289-L300)

## 六组对照与并发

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

## 复现条件

在前一案例的固定源码上叠加本轮补丁，调用 `prepare-ci-artifacts`、`ingest-ci-run` 与 `check-database-writes.sh`。使用 Bun 1.4.4、PostgreSQL 17.11、隔离环境与本机回环连接，离线 GitHub 适配器提供已封存的 ZIP 和元数据。单点重放将轨迹工作线程数定为 1，每点三轮串行。临时 SQL 观察器记录每次目标行写入，把 SQL 文本上限扩为 16 KiB，并存储事务号、前后指标与附件摘要。每轮 pg_dump 导出实际业务库供 API 恢复，观察器在导出时移除。已封存的 JSON 记录保留完整指标，完整数据库快照由脚本按需生成。 [重放脚本](replay/stages.py) · [隔离数据库启动脚本](replay/run.sh) · [CI 适配器](../agentx-mixed-provenance/current/replay.py) · [观察器](../agentx-mixed-provenance/history/observe.sql)

逐字段表按三个点的 97、90、94 个数据库指标键排列，覆盖 281 个“点 × 指标”。`<absent>` 表示缺键，空白 `oracle` 表示独立复算范围以外。聚合文件不参与修改，原始嵌套对象保存在每份重放 JSON 的 `aggregate` 中。全行判等使用 `to_jsonb(benchmark_results)`，包括外键和来源指纹。数据库仍执行正常 UPDATE，并产生事务版本、序列和回执。这里的幂等性对应用户可读数据，以及正常重复时附件数量和引用的稳定性。
