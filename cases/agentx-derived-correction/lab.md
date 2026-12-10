# 非空库重现、逐次写入与整库核对

**【已证实事实】纠正和回滚各在一个事务内更新三行。** 独立的行级触发器记录每次 INSERT、UPDATE、DELETE 的目标 ID、事务号、语句、变化的指标键，并核对其余列。纠正时三个键集恰好是预演中的 34、1、2 项。回滚时键集相同、方向相反。两次操作中三条记录的其他列逐字段相等，977 条邻点始终保留原行版本。 [实际写入](evidence/events.json) · [观测触发器](lab/watch.sql) · [整库摘要](evidence/state/summary.json)

## 从 977 条同群历史记录开始

使用上一次封存的公开 GLM-5.2/5.3 和 Kimi K3 测量，按配置和运行构建背景。原集合含 980 个槽位，先去掉待演练的三个槽位，再将 977 条其他测量、127 个配置、119 个工作流载入已迁移的 PostgreSQL。为保持历史 URL 可以逐 ID 对比，在首次写入目标前按预留的 ID 设置序列，随后恢复至全表最大 ID。纠正、回滚脚本均只操作已有行。公开编号在本实验标识的是有效重试的本地记录，不能据此推定生产旧行也持有同样的工件。邻点来自公开字段，原始附件覆盖范围以三个目标为限。 [同群种子](app/seed.py) · [ID 分配与入库](lab/ingest.py)

两个入库版本都在固定上游 `3aa13aded9` 上从已验证补丁重建。旧版 `22bb3c013` 已有有效性检查和来源指纹，连续两次摄取同源文件可重现退化。新版 `8318b1968` 用于验证纠正后的重入。两版均运行原生 CI 的准备、入库、写入检查三个入口，GitHub 文件适配器返回真实归档 ZIP，核对原始有效性、成功回执、来源指纹与整行。测试在一个非空库中推进全部八个阶段，负对照在 dry-run 后克隆的独立库。 [固定源码与启动脚本](lab/run.sh) · [旧版](../agentx-mixed-provenance/versions.json) · [新版](../agentx-ingest-idempotence/versions.json) · [CI 适配器](../agentx-mixed-provenance/current/replay.py)

|阶段|操作|结束后与独立复算不符的项数|目标行写入|
|---|---|---:|---|
|`pristine`|旧版首次摄取三个有效重试|0|各插入一行，再关联附件和回填|
|`before`|旧版再次摄取相同工件|37|三次冲突 UPDATE|
|`dry-run`|核对输入与依赖，生成计划|37|0|
|`after`|首次纠正|0|同一事务更新 3 行，补 20 个键，替换 17 个值|
|`repeat`|再次执行相同纠正|0|0|
|`reingest`|新版重新摄取三个工件|0|三次同值 UPDATE|
|`rollback`|按原计划回滚|37|同一事务更新 3 行，删除 20 个键，恢复 17 个值|
|`rollback-repeat`|再次回滚|37|0|

表中“不符”是在 241 项可独立复算指标里逐项比较，涵盖原始轨迹和服务器计数。`before` 与 `rollback` 的 37 项恰好相同。退化状态就是本次回滚的目标。另核对完整主行的 281 个指标位置以及其他列。以旧版首次完成后的主行为额外对照，纠正与重入均精确匹配。 [八阶段逐字段结果](evidence/fields.csv) · [原始正确行](evidence/state/pristine-rows.json) · [退化行](evidence/state/before-rows.json) · [纠正后](evidence/state/after-rows.json) · [回滚后](evidence/state/rollback-rows.json)

## 其他记录、附件与序列的实测结果

每个阶段在只读可重复读事务中对 `public` 中 33 张表做逐行二进制序列化，取每行 SHA-256，再按哈希排序聚合为表摘要，保留重复行的数量。另算含 `xmin` 和 `ctid` 的摘要以检测同值重写。每条性能行单独存主键、内容哈希及行版本，12 个序列单独读值。前后两个摘要相等表示本次实验中的字段和成员一致。行版本只在同一临时实例内比较。纠正日志和观察器分别存放在 `ixfix`、`ixwatch`，独立于业务数据。 [阶段比较](lab/state.py) · [实际快照索引](evidence/state/before.json) · [复用的表摘要算法](../agentx-history-correction/inspection/state.py)

|范围|纠正与回滚|新版正常重入|
|---|---|---|
|三个性能行|每次仅 `metrics` 中指定键变化，点 ID、指纹、附件引用及全部非指标列相等|三行发生同值 UPDATE，整行内容相同|
|977 个邻点|成员、整行内容及 `xmin/ctid` 均相同|同左|
|其他 32 张业务表|逻辑内容与行版本均相同|逻辑内容相同。`changelog_entries`、`run_datasets`、`server_logs`、`workflow_runs` 出现同值重写|
|12 个业务序列|纠正与回滚本身各自推进 0 个|`benchmark_results_id_seq`、`changelog_entries_id_seq`、`workflow_runs_id_seq` 各推进 3，最终保留推进后的值|
|只读预演、重复纠正、重复回滚|对各自起点，33 表逻辑摘要、行版本、12 序列全部相同|—|

因此，**回滚恢复纠正前的全部业务行、新建字段原来的缺失状态、附件内容、API 响应和前沿**。整个流程保留由正常重入推进的序列和数据库事务版本，并保留纠正与回滚的审计流水。这里的“恢复”指逻辑记录和查询结果。 [纠正前后各阶段比较](evidence/state/summary.json) · [事务日志](evidence/journal.json)

在退化、纠正、回滚三个阶段，还在最终中止的事务内根据迁移 028、029 重新生成查询所用的五类投影和四个待维护队列。重建结果与现有投影逐表核对，四个队列均为空，中止事务后重新检查表摘要。正式 GET 以只读账号在阶段提交后调用。公开快照的时间范围、筛选条件与逐响应结果见 [API 与前沿](app.md)。

## 复现操作

`bash lab/run.sh <新的输出目录>` 创建独立集群、装入背景、完成全流程并保留清单和证据，再清理临时库。数据库角色、端口和 Unix socket 均由启动脚本生成。手动分步操作可使用 `bash lab/run.sh <新的输出目录> interactive`，进入时已完成两轮旧版摄取与观测。以下命令在该临时 shell 内执行，结束后输入 `exit` 释放实例。完整八阶段证据与副本测试由自动流程采集。 [编排脚本](lab/stages.sh) · [修复入口](correction/run.py)

```bash
python3 -B correction/run.py dry-run
python3 -B lab/plan.py "$OUTPUT/plan.json" > "$OUTPUT/dry-run.csv"
python3 -B correction/run.py apply
python3 -B correction/run.py apply
python3 -B lab/ingest.py reingest
python3 -B correction/run.py rollback
python3 -B correction/run.py rollback
python3 -B correction/run.py journal
```

环境基于 PostgreSQL 17.11、Bun 1.4.4、Python 3.11+、Git、jq、tar、unzip 及此前案例的离线归档与 Bun 缓存。默认离线安装。报告浏览器检验依赖 Playwright，重新渲染需 markdown-it-py 和 Beautiful Soup。SQL 修复入口限定本机临时集群，完整库快照按阶段摘要留档，大型附件从原始归档重新载入。
