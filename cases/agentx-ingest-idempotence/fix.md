# 同源重入时保留已回填的指标

【已证实事实】来源指纹约束哪些工件有权更新同一测点。指标最终取值还取决于写入顺序。第一次入库时，聚合先写，随后轨迹任务更新缓存命中率，并在需要时回填完整响应的 ITL 与交互速度。第二次入库时，同一份聚合获准更新，原 SQL 覆盖这些派生字段。已有轨迹链接又使回填任务跳过。**首次偏离发生在第二次聚合 upsert 本身。第三次重复保留第二次的偏差。** [三点逐字段差异](oracle/drift.csv)覆盖 37 项，第一轮的值均与按原始来源复算的结果一致。

[本次增量补丁](patches/InferenceX-app.patch)只修改一个生产函数 `bulkIngestBenchmarkRows`，另外修改其测试和操作文档。基线为带有效性和来源检查的本地提交 `22bb3c0139f816011f32d4cec3c4546b7d615e22`，修复提交为 `8318b1968eb6304d5a97f857ecec5fc66206eaaa`。无新增迁移，无生产写入，无推送。[版本清单](versions.json)记录提交、树对象和补丁 SHA-256。

## 为什么在聚合写入时修复

| 写入步骤 | 基线的实际行为 | 本次处理 |
|---|---|---|
| 绑定输入 | [CI 确定附件并绑定来源](worktrees/InferenceX-app/packages/db/src/ingest-ci-run.ts#L723-L755)。数据库在唯一键冲突的行锁内校验 64 位十六进制指纹相等，缺失或不同均拒绝。 | [来源条件与返回 ID 的 SQL](worktrees/InferenceX-app/packages/db/src/etl/benchmark-ingest.ts#L162-L173)不变，跨来源写入得不到后续挂附件的 ID。 |
| 更新测点 | [基线 SQL](../agentx-mixed-provenance/worktrees/InferenceX-app/packages/db/src/etl/benchmark-ingest.ts#L116-L130)使用传入的 `metrics`，只额外保留已有的 `kv_cache_pool_tokens`。整份聚合并不包含完整的轨迹回填结果。 | [修复 SQL](worktrees/InferenceX-app/packages/db/src/etl/benchmark-ingest.ts#L123-L147)在同一条 UPDATE 内，将已知的派生字段合回新 JSONB，避免事后补写期间出现错误值。 |
| 挂载轨迹 | [CI 查询未挂载的 ID](worktrees/InferenceX-app/packages/db/src/ingest-ci-run.ts#L916-L932)，[查询只返回空链接](worktrees/InferenceX-app/packages/db/src/etl/trace-replay-ingest.ts#L161-L172)。首次挂载在[同一事务](worktrees/InferenceX-app/packages/db/src/etl/trace-replay-ingest.ts#L408-L444)中链接并回填。 | 保留跳过已挂载轨迹的优化。同源更新仍返回原 ID，缺失链接可以完成，已存在的附件无需重复上传。 |

### 字段选择

- 对 AgentX 仅保留旧 JSONB 中实际存在的 `server_cpu_cache_hit_rate` 和 `server_gpu_cache_hit_rate`。[原回填器](worktrees/InferenceX-app/packages/db/src/etl/trace-replay-ingest.ts#L233-L253)按服务器计数写 GPU 值，CPU 值可用时才写。这里直接保留数据库数值，无再次舍入。#440062 的 GPU 比率曾从 `0.9657529368224487` 切到 `0.95631`，#445010 的两项变化体现精度损失。
- 对延迟和交互速度，沿用首次回填的判断条件。**已有 `median_full_response_itl` 且传入聚合缺此键**时，保留 `full_response_itl`、`full_response_intvty`、`itl`、`intvty` 四组字段。每组覆盖 `mean`、`median`、`p75`、`p90`、`p95`、`p99`、`p99.9` 和 `std`，最多 32 项。字段名采用[已有统计量定义](worktrees/InferenceX-app/packages/db/src/etl/full-response-interactivity.ts#L5-L13)，对应[生成器](worktrees/InferenceX-app/packages/db/src/etl/full-response-interactivity.ts#L116-L129)和[公共别名](worktrees/InferenceX-app/packages/db/src/etl/full-response-interactivity.ts#L154-L177)。#439242 同时涉及这 32 项和两个缓存字段，其中 20 个键消失、14 个值变化。若传入聚合已带完整响应中位数，沿用原有的聚合优先规则。
- 保留逻辑**不依赖 `trace_replay_id` 当前是否为空**。已回填的行若被清空链接，修复后的聚合 upsert 仍保留其指标，随后可用同一组输入补挂轨迹。即使补挂中断，也不会先丢失这些值。对从未挂载过轨迹的行，原挂载流程仍负责第一次回填。
- `metrics` 内其他字段使用新输入，外部功耗审计可按原规则刷新，过期键也可以移除。非 AgentX 的 SQL 结果保持原语义。无需读取原始大附件来重建每次重入的指标。

## 原生回归与复现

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

## 适用边界

**保证覆盖同版本计算规则下、输入完整且指纹相同的测点。** 补挂指本次输入一直包含该附件，数据库之前未完成挂载或链接后来丢失。若后来在工件目录新增文件，来源指纹会变化，仍按跨来源冲突拒绝。保护的是逻辑指标和可访问的附件，SQL 仍可执行 UPDATE、生成回执和推进序列。

这项修复不校正已漂移的历史值。指纹本身不能证明每个旧字段计算正确，也不记录派生算法版本。独立复算是这三个点采用首次结果作为基准的依据。存量疑点和未来有意更改口径的场景需要另行核验并显式纠正。新增轨迹派生字段时应同时更新字段清单和整行重入测试。当前三点覆盖的框架和工件不能证明其他写入器或所有配置都具备同样的幂等性。
