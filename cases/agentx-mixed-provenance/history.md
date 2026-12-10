# 历史代码第一次把不同测量写到同一行的位置

**【已证实事实】在复现两个 GLM 公开结果的临时库里，第三次写入目标行时就发生了混用。** 第一次插入有效重试的指标，第二次关联它的主日志，第三次由无效原件对同一槽位执行 `INSERT … ON CONFLICT … DO UPDATE`。完成数随即从 655 变为 456，或从 1,046 变为 842，日志外键不变。此时轨迹尚未关联。后续异步任务将有效重试的轨迹挂到这条已被覆盖的行上，形成公开可见的三种来源。这里的“第三次”以本地触发器对目标行的观察计数，不能据此断言生产的第三条 SQL 就是该语句。

[离线交互时间线](history/explore.html)可切换三个点、十组试验和各次 SQL 写入，默认显示首次混用。

## 在同一条记录上观察指标与两个附件

下表中的“原”均指历史判定为 false 的原件，“重”指历史判定为 true 的重试。三个来源的次序依次是核心性能指标、原始逐请求 profile 和主服务器日志。空表示当时尚未建立外键。主日志在两个 GLM 点为 `results/server.log`，在 Kimi 点为 `results/benchmark.log`。[逐事件 CSV](history/steps.csv)记录每一步的本地行 ID、事务号、完成数、吞吐和来源，[汇总清单](history/summary.json)列出每次试验全部文件的相关顺序和公开指标差异。

|目标与完整试验|第 1 步|第 2 步|第 3 步，首次混用|第 4 步，关联轨迹|最终状态|
|---|---|---|---|---|---|
|[#439242，单工作线程](history/results/439242-replacement-first.json)|重 / 空 / 空|重 / 空 / 重|原 / 空 / 重|原 / 重 / 重|原 / 重 / 重，符合公开来源|
|[#439242，四工作线程](history/results/439242-native.json)|重 / 空 / 空|重 / 空 / 重|原 / 空 / 重|原 / 原 / 重|原 / 原 / 重，轨迹与公开不同|
|[#440062，四工作线程](history/results/440062-native.json)|重 / 空 / 空|重 / 空 / 重|原 / 空 / 重|原 / 重 / 重|原 / 重 / 重，符合公开来源|
|[#445010，四工作线程](history/results/445010-native.json)|原 / 空 / 空|原 / 空 / 原|重 / 空 / 原|重 / 原 / 原|原 / 原 / 原，整批文件最后覆写指标|

同一份档案可以产生不同轨迹关联。#439242 的两个完整试验按相同顺序处理全部七份聚合文件。相关三个文件依次为有效副本（后缀 `_05`，655 次完成）、中间失败副本（`_03`，0 次完成）、无效原件（`_04`，456 次完成）。中间副本工件 9007218124 在[映射阶段](https://github.com/SemiAnalysisAI/InferenceX-app/blob/4097c8c8cc39eee541da2aaeed59434d9638f05a/packages/db/src/etl/benchmark-mapper.ts#L204-L220)被跳过，未引发目标行写入。单工作线程先将有效副本的 832 条 profile 写入，四线程那次先写了无效原件的 633 条。两次主日志都来自有效副本。只有一次符合公开轨迹，故必须保留两次结果。在本机还原目标顺序时，单线程预加载器指定两个文件的相对顺序，实测与四线程自然顺序相同。两次读取每个 ZIP 的字节完全相同。

#440062 的原生目录顺序先是有效的 `_00`，后是无效的 `_08`。先写 1,046 次完成及主日志，再写 842 次完成，关联 1,133 条有效轨迹。两条 GLM 运行的冻结清单均没有 `results_bmk`，不需要整批写入就能复现混用。两个点从未依赖手动改 SQL 或生产补丁来制造最终行。

## 分开处理的三个写入动作

1. **指标以后到者为准。** [8 月 8 日的准备器](https://github.com/SemiAnalysisAI/InferenceX-app/blob/4097c8c8cc39eee541da2aaeed59434d9638f05a/packages/db/src/lib/ci-artifact-preparation.ts#L10-L45)按完整工件名称选择最新上传。换了 runner 后缀的两份逐任务聚合均被保留。入库再次从文件系统枚举目录，[8 月 8 日](https://github.com/SemiAnalysisAI/InferenceX-app/blob/4097c8c8cc39eee541da2aaeed59434d9638f05a/packages/db/src/ingest-ci-run.ts#L394-L451)和 [8 月 19 日](https://github.com/SemiAnalysisAI/InferenceX-app/blob/28e8173332944b4b77869390ee883c4764eb6bf8/packages/db/src/ingest-ci-run.ts#L418-L475)均未在此处对名称排序。下载清单的排列不能证明后续枚举顺序。性能行的 SQL 唯一键不含工件 ID。两个版本分别在[冲突语句](https://github.com/SemiAnalysisAI/InferenceX-app/blob/4097c8c8cc39eee541da2aaeed59434d9638f05a/packages/db/src/etl/benchmark-ingest.ts#L58-L90)和[含配方的冲突语句](https://github.com/SemiAnalysisAI/InferenceX-app/blob/28e8173332944b4b77869390ee883c4764eb6bf8/packages/db/src/etl/benchmark-ingest.ts#L91-L111)中替换核心指标，保留附件外键，并返回相同主键。
2. **主日志以先关联者为准。** 旧程序[按文件后缀定位主日志](https://github.com/SemiAnalysisAI/InferenceX-app/blob/4097c8c8cc39eee541da2aaeed59434d9638f05a/packages/db/src/ingest-ci-run.ts#L539-L563)，随后[只对空外键写入](https://github.com/SemiAnalysisAI/InferenceX-app/blob/4097c8c8cc39eee541da2aaeed59434d9638f05a/packages/db/src/etl/benchmark-ingest.ts#L93-L134)。每个文件原本与自身日志正确配对，但两份文件写到了同一主键。查询观察到第一次关联后，冲突更新前后的日志 ID 和主文本 SHA-256 完全相同。
3. **轨迹取决于谁先锁到尚未关联的行。** 入库[提交 worker 任务](https://github.com/SemiAnalysisAI/InferenceX-app/blob/4097c8c8cc39eee541da2aaeed59434d9638f05a/packages/db/src/ingest-ci-run.ts#L570-L617)，压缩和计算可以和下一份指标写入重叠。持久化再次[锁行检查空外键](https://github.com/SemiAnalysisAI/InferenceX-app/blob/4097c8c8cc39eee541da2aaeed59434d9638f05a/packages/db/src/etl/trace-replay-ingest.ts#L254-L270)，先取得锁且符合条件的任务[设置轨迹外键并补充部分派生指标](https://github.com/SemiAnalysisAI/InferenceX-app/blob/4097c8c8cc39eee541da2aaeed59434d9638f05a/packages/db/src/etl/trace-replay-ingest.ts#L347-L383)。另一任务见已有外键便跳过。这里检查的是外键是否为空，缺少“当前指标是否仍属于本次测量”的条件。具体主键上的 SQL 写入经行锁串行化，仍允许过时任务绑定到已经变更身份的主键。

## #445010 的终态为何看似一致

10 月版本改为[按目录名排序](https://github.com/SemiAnalysisAI/InferenceX-app/blob/b13806f86e03eeb7d5aa436463505c1b60e14c83/packages/db/src/etl/benchmark-artifacts.ts#L40-L62)。两个逐任务文件先后排在第 5、6 位，整批在第 11 位，和[生产日志](production/evidence/october-steps.json)对应。第 5 个文件带来 1 次完成的原件，第 6 个冲突更新为 2,543 次完成。旧日志外键仍在，异步关联的是 289 条原始轨迹。第 11 个文件中，同一槽位的两行[按最后出现的副本合并](https://github.com/SemiAnalysisAI/InferenceX-app/blob/b13806f86e03eeb7d5aa436463505c1b60e14c83/packages/db/src/etl/benchmark-ingest.ts#L62-L87)，随后[写回](https://github.com/SemiAnalysisAI/InferenceX-app/blob/b13806f86e03eeb7d5aa436463505c1b60e14c83/packages/db/src/etl/benchmark-ingest.ts#L121-L142)原件的指标。此时三个来源重新一致，最终测量仍无效。保留两份真实候选并[撤去整批文件](history/controls/445010-original-no-bulk.json)，终态就停在“重试指标、原件轨迹、原件主日志”。两种结果说明，仅检查最终三种来源是否相同，会漏掉中间混用和最终无效这两个问题。

## 对照与复核边界

**控制目录顺序。** 取两次 GLM 运行中目标槽位的全部逐任务候选及对应原始和日志 ZIP，保留合并运行元数据，固定一个工作线程，只交换两份可映射聚合的目录位置。两点均从“原指标、重试轨迹、重试主日志”翻转为“重试指标、原轨迹、原主日志”。这表明首个文件能决定日志，而最后一个可映射文件能决定核心指标。#445010 的两组对照固定其正式代码的字典序，仅改变是否提供整批文件。合计四组完整输入、六组缩小范围的对照。缩小范围会改变并发负载，用来检验代码机制。完整输入的实验使用全部可复核的源运行库存，分别为 28、30、64 个工件，并提供各自合并运行的元数据与工件。实际准备和入库的文件由当时的正式程序选择。

**核对来源的依据。** [SQL 观察器](history/observe.sql)安装在每次新建并按历史提交迁移的 PostgreSQL 17.11 临时库。在每次行写入后保存旧值、新值、事务号、SQL 开头和附件摘要。[来源判定](history/observer.py)解压关联的 profile 与归档逐字节核对，比较主日志 SHA-256 和各候选日志成员。核心指标按完成数、吞吐及 TTFT 中位数识别，[核验程序](history/check.py)再以[真实原件统计量](../agentx-current-replay/pipeline/provenance.json)核对可用的 TTFT、端到端延迟及长度统计，GLM 每组 18 项，Kimi 取消副本 8 项。全部十次试验中，首次可识别的来源不一致均发生于第二次聚合 upsert。本批记录 53 次目标行 SQL 写入。序号表示观察器触发的顺序，事务号可区分同一次提交中的多条语句。在历史代码中，涉及外键的每次写入都会触发观察器。它不会记录只读查询或单纯更新附件表的事务。

**公开吻合的范围。** 公开状态以[上一轮冻结的响应和逐件复核](../agentx-history-correction/seed.md)为依据。本次未用公开响应覆盖本地指标。三个目标均有完整批次试验复现公开的核心指标来源、profile 和主日志。后两项可按解压后的原始字节核对。与公开 API 的全量指标对象比较，#439242 的匹配试验仍有四个差异（两种缓存命中率和两个推测解码字段），#440062 有四个差异（GPU 缓存命中率、KV 池容量和两个推测解码字段），#445010 有三个差异（GPU 缓存命中率和两个推测解码字段）。它们可能涉及后续回填和计算口径。历史 SQL 观察证明一次入库足以造成核心指标与附件混用，无法排除生产后来还有重导入或回填。生产证据和可确证顺序见[生产回执调查](production.md)。

**复现条件。** [运行脚本](history/replay.py)从本地仓库按三个固定 SHA 提取代码，匹配提交指定的 Bun 1.3.14、1.3.14 和 1.4.0。[依赖核验](history/deps.py)比对 DB 包精简锁文件与历史完整锁里的版本和完整性摘要。运行时从 `~/.cache/inferencex-replay/bun-版本号/bun` 或当前 PATH 读取相应版本。默认离线，仅在显式设置 `--online-deps` 时下载 npm 依赖。GitHub 下载和元数据查询从已有 ZIP 和 API 库存重放。使用真实程序完成准备、迁移与入库，不发送通知或缓存刷新。Kimi 的辅助日志单文件上限为 32 MiB，目标日志 ZIP 的全部内容在此限额内，主日志完整摘要与原件吻合。实验机是 macOS，历史 runner 为 Linux。标记 `native` 的试验采用本机实际目录顺序和四个工作线程，这与 16 vCPU runner 的[默认线程数](https://github.com/SemiAnalysisAI/InferenceX-app/blob/4097c8c8cc39eee541da2aaeed59434d9638f05a/packages/db/src/etl/trace-replay-worker-pool.ts#L12-L31)一致。文件系统、机器负载、网络延迟和观察器本身都可改变异步竞速，无法期待每次回放都复现同一线程先完成。单线程实验提供稳定的顺序对照。

在案例目录执行 `python3 -B history/check.py` 可离线检查现有证据。执行 [`bash history/verify.sh 新目录`](history/verify.sh) 可串行重放全部十组并保存新证据。需要 Python 3.11、PostgreSQL 工具、相应 Bun 版本及缓存和上轮归档。新建的数据库限定在回环地址，每次试验从空库开始，退出时关闭。输出每组 SQL 的 JSON、程序 stdout 的 gzip、汇总 JSON 和逐步 CSV。重新执行时应检验写入机制和指纹关系，事务号、异步步骤的相对顺序及具体事件数可能变化。
