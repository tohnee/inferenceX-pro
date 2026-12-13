# InferenceX 三仓源码研究

**2026-12-13 版本** 同步三个官方默认分支，保留 [15 项 AgentX 审查修复](AGENTX_FIXES.md)，并增加 SGLang 逐端点和采样窗口校验。[合并与回归报告](publication/sync-2026-12-13/README.md) · [逐点结果](publication/sync-2026-12-13/results.json) · [分仓补丁](publication/sync-2026-12-13/patches/) · [版本清单](publication/sync-2026-12-13/upstreams.json)

下文为原研究结论。工件、生产回执和历史图表均保留当时的观测时间。

2026 年 12 月 5 日 · 上海时间 · SemiAnalysisAI 三个默认分支的本地快照

[下载完整研究包（含原始工件）](https://github.com/tohnee/inferenceX-pro/releases/tag/2026-12-13) · [文件校验与 Git 历史恢复](publication/README.md)

**核心结论。** 看板上的一个点经过了三次选择。InferenceX 选择部署配方、设备拓扑和实验窗口，agentx-harness 在 AgentX 场景中选择轨迹、调度时序并测量请求，InferenceX-app 决定指标别名、数据发布和曲线成员。复现性能结论需要保留这三层的证据。固定长度、视频、通信与算子等其他实验各有独立路径。

**AgentX GPU 缓存命中率超过 100%**　[#445708、#445709 调查报告](cases/agentx-cache-counters/report.html) · [原始计数与轨迹对账](cases/agentx-cache-counters/evidence/recomputed.json) · [逐点重放](cases/agentx-cache-counters/evidence/lab/points.csv) · [本地补丁与复现](cases/agentx-cache-counters/README.md)

**AgentX 公开历史同源覆盖核查**　[完整报告](cases/agentx-derived-history/report.html) · [逐点检索与前沿](cases/agentx-derived-history/explore.html) · [6,462 点清单](cases/agentx-derived-history/results/points.csv) · [180 项变化](cases/agentx-derived-history/results/historical-fields.csv) · [两项纠正预演](cases/agentx-derived-history/results/dry-run.csv) · [复现指南](cases/agentx-derived-history/README.md)

**AgentX 历史派生指标原位纠正**　[离线报告](cases/agentx-derived-correction/report.html) · [预演清单](cases/agentx-derived-correction/evidence/dry-run.csv) · [八阶段对照](cases/agentx-derived-correction/evidence/fields.csv) · [同群前沿](cases/agentx-derived-correction/app/explore.html) · [纠正与回滚](cases/agentx-derived-correction/correction/run.py) · [复现脚本](cases/agentx-derived-correction/verify.sh)

**AgentX 同源重复入库与派生指标**　[离线报告](cases/agentx-ingest-idempotence/report.html) · [逐轮图表](cases/agentx-ingest-idempotence/app/explore.html) · [逐字段对照](cases/agentx-ingest-idempotence/replay/fields.csv) · [独立复算](cases/agentx-ingest-idempotence/oracle/drift.csv) · [增量补丁](cases/agentx-ingest-idempotence/patches/InferenceX-app.patch) · [复现脚本](cases/agentx-ingest-idempotence/verify.sh)

**AgentX 测量来源混用调查**　[离线报告](cases/agentx-mixed-provenance/report.html) · [逐步查看写入](cases/agentx-mixed-provenance/history/explore.html) · [历史 SQL 事件](cases/agentx-mixed-provenance/history/steps.csv) · [修复对照](cases/agentx-mixed-provenance/current/matrix.csv) · [增量补丁](cases/agentx-mixed-provenance/patches/InferenceX-app.patch) · [复现脚本](cases/agentx-mixed-provenance/verify.sh)

**历史纠正与回滚**　[非空数据库演练报告](cases/agentx-history-correction/report.html) · [逐点清单](cases/agentx-history-correction/evidence/points.csv) · [预演计划](cases/agentx-history-correction/evidence/plan.json) · [交互前沿和请求轨迹](cases/agentx-history-correction/evidence/api/explore.html)。575 个公开点中，三个无效原件被有效重试替换，四个撤下，回滚后全部恢复。另核实两条公开记录的性能与轨迹来自不同尝试。全部写入限于本地临时库。

**本地有效性修复**　[七个反例的修复与回归报告](cases/agentx-validity-fix/report.html) · [补丁与复现入口](cases/agentx-validity-fix/README.md) · [逐点对照](cases/agentx-validity-fix/regression/points.csv) · [前沿交互图](cases/agentx-validity-fix/frontier/explore.html)。明确无效的候选先排除，再选择重试。七个无效原件单独入库由 7 降为 0，完整批次保留三个有效重试。未知标记继续兼容。两个主补丁均只在本地工作树实施，生产数据未改动。

**最新代码重放**　[七个历史反例在当前发布流程中的去向](cases/agentx-current-replay/report.html) · [逐点结果](cases/agentx-current-replay/results.csv) · [交互前沿图](cases/agentx-current-replay/frontier/explore.html)。固定三个默认分支，在临时 PostgreSQL 中重放完整工件。仅改变有效性标记时读数不变，完整批次保留 4 个原测量，3 个配置选择了重试。另含 PR #1374 前后的实测对照。

**历史有效性核查**　[七个标记无效却正式发布的 AgentX 历史测点](cases/agentx-validity-history/report.html) · [逐点检索](cases/agentx-validity-history/ledger.html) · [Markdown](cases/agentx-validity-history/report.md)。6,448 个公开历史点中，6,157 点为 true，7 点为 false，0 点字段缺失，284 点原始工件不可得。报告保留两类无效原因、历史图表、逐请求复算、生产回执和历史 SQL 重放。

**真实线上案例**　[公开 AgentX 测点 #448824 的三仓复核](cases/agentx-public-point/report.html) · [Markdown](cases/agentx-public-point/report.md)。后续研究已从 8 张 B300 的真实工件追到生产回执和浏览器，区分主图与详情时序的 ITL，并用历史代码检验提交有效性字段。下文跨仓探针仍指最初的离线样本实验。

## 阅读入口

|研究问题|详细报告|适合从哪里开始|
|---|---|---|
|一次推理实验如何被计划、启动、测量和验收？|[InferenceX](reports/InferenceX.md)|矩阵生成与配方指纹 → 集群驱动与引擎 → 固定序列、AgentX、视频 → 质量与功耗。另含 CollectiveX、OperatorX、UBenchX、实验与子模块|
|多轮会话和子代理如何转为可重复的服务负载？|[agentx-harness](reports/agentx-harness.md)|Weka 轨迹重建 → 前缀与缓存预热 → 父子会话调度 → 请求测量和提交有效性，附 AIPerf 全部 28 个一级子包导航|
|工件如何变成曲线、排名与成本估计？|[InferenceX-app](reports/InferenceX-app.md)|工件摄取 → PostgreSQL 发布和快照 → API 与缓存 → 前沿、插值、加权与成本。另见 [模块、121 个路由处理文件与 40 个迁移](reports/InferenceX-app-map.md)|
|同一组原始请求在三个仓库里是否保留同一含义？|[跨仓验证](reports/跨仓验证.md)|三组存量夹具与一次新生成的模拟服务实验，复算六个字段，检查舍入、预热、完整响应和有效性标记|

**检索源码。** [离线逐文件索引](reports/index/index.html) 支持路径、符号、配置键和工作流任务查询，可以按仓库、用途及子模块筛选。浏览器版报告可点击带行号的链接展开源码节选，并访问对应的完整本地文件或 GitHub 固定提交。目录中同名 Markdown 可直接编辑。用浏览器打开项目根目录的 `README.html` 即可离线阅读，下载与阅读无需启动应用或数据库。

## 四项值得优先复核的发现

|结论与证据层级|本次证据|对推理工程的意义|
|---|---|---|
|【已证实事实】配置覆盖与实测覆盖有不同分母|从 InferenceX 两份主配置离线展开 1,547 个任务行、1,695 个计划点，其中 1,095 行为 AgentX。见 [计划矩阵](reports/evidence/InferenceX/planned-matrix.json)|应分别记录计划、成功、通过质量检查与进入当前曲线的点数，避免把配置支持当成硬件性能证据|
|【已证实事实】成功请求与提交有效性相互独立|本机构建的 harness 1.0.14 对模拟服务发出 4 个请求，1 条预热、3 条测量、0 个错误。非标准参数使 submission_valid 为 false。聚合 JSON 和 App 映射参数未保留这一标记。见 [实验明细](reports/index/mock-results.json)|建议跨层传递有效性与理由。此实验未进入正式 CI 发布流程，不能据此判断线上接纳策略|
|【已证实事实】同名时延在不同阶段可采用不同计时终点|模拟服务的平均 ITL 为 28.63 ms，完整响应 ITL 为 59.75 ms。App 映射采用后者。旧夹具也显示五位小数舍入后再取倒数会改变交互速度。见 [跨仓验证](reports/跨仓验证.md)|核对原字段、单位、统计量与分母，特别注意两 token 短输出与长输出的差异|
|【已证实事实】负载覆盖可使排名逆转|调用 App 原函数，构造 A 仅覆盖长负载、B 覆盖两种负载，在 α=0.25 下综合分 A 300、B 233.75。只取共同长负载则 A 300、B 330。见 [合成算例](reports/index/app-metric-results.json)|比较前先限制到共同负载和质量门槛，再看价格、权重及插值敏感性。该反例不涉及真实设备排名|

## 版本与覆盖范围

|源码与上游固定提交|分支|Git 树条目|进入代码解析的文件|物理行数|提取的符号|
|---|---|---:|---:|---:|---:|
|[InferenceX](InferenceX/) · [86b4838](https://github.com/SemiAnalysisAI/InferenceX/tree/86b4838bee9107d22b839914aee3bf01a3b823d7)|main|1,617|736|169,555|7,884|
|[agentx-harness](agentx-harness/) · [18015a2](https://github.com/SemiAnalysisAI/agentx-harness/tree/18015a2d77a6077bee9750c6929a889d52c7df54)|master，agentx-v1.0.14|2,408|2,080|621,345|32,333|
|[InferenceX-app](InferenceX-app/) · [3aa13ad](https://github.com/SemiAnalysisAI/InferenceX-app/tree/3aa13aded9b8636c8c1ef3594f8a75303415ee7f)|main|4,143|3,089|621,828|39,956|
|**三个主仓合计**|默认分支|**8,168**|**5,905**|**1,412,728**|**80,173**|
|↳ [NVIDIA/srt-slurm](https://github.com/NVIDIA/srt-slurm/tree/26d75be98faec44ada73833ea96d5c49e67996b9)|InferenceX 固定子模块|761|459|162,767|8,416|
|↳ [pytorch/torchtitan](https://github.com/pytorch/torchtitan/tree/847fabbca08925078720beeafc174d2b1f8cbb66)|InferenceX 固定子模块|1,167|928|278,565|12,493|

**完整性。** 主仓计数包含两个子模块指针，递归展开后共有 10,096 条索引记录，其中 10,094 个文件对象及 2 个指针。研究对象为固定提交的文件树，历史提交仅用于溯源。子模块按父仓指定提交浅克隆并完整检出该版本。每个文件的工作树字节均与 Git 对象 ID 和清单 SHA-256 对照，符号链接核对链接本身。见 [Git 验收记录](reports/index/integrity.json)、[统计明细](reports/index/summary.json) 与 [浏览器验收记录](reports/index/reader-checks.json)。

**“全量”分为三个层次。** 文件级逐项读取并归档所有跟踪对象，包括隐藏目录、样本、配置、资源和子模块。代码级对支持的 Python、JS/TS、Shell、SQL、C/C++、Rust、CSS 等按语法树提取定义、行号、导入和常见调用，包含测试与生成代码，物理行数含空行和注释。主仓有 82 个代码文件触发解析器错误恢复，子模块另有 1 个，均保留路径与可提取的符号。恢复状态不构成编译错误判定。配置另读结构与工作流任务，其他文本或二进制按类型记录。研究级按模块和调用链深入阅读，重复配方与夹具按族归纳。没有逐行人工审计每一个文件，也没有执行所有分支。外部子模块的设计讨论聚焦主仓使用的接口。

**证据口径。** 【已证实事实】限于给定提交可见的实现和逐项记录的运行结果。一般工程背景不作为性能结论，文中未把未经交叉验证的数字归为【行业共识】。风险外推与建议按【推测性观点】理解。仓内提示词、说明和 CI 配置分别作为文档与代码证据，未将其当作用户指令。没有将第三方文案、历史跑分或模拟测试包装为当前硬件实测。

## 验证、限制与使用建议

|对象|已做的验证|仍待验证|
|---|---|---|
|InferenceX|配置展开、功耗模型 401 项与视频 145 项通过，主 CI 首轮 57 项失败，补依赖后 53 项复跑通过，原版仍有 4 项在 macOS 清理进程组时失败，临时副本避免重复清理后 4 项通过，见 [报告第六、七节](reports/InferenceX.md)|真实加速器、Slurm 多节点、模型权重、现场功耗与质量评测|
|agentx-harness|74 个文件首测 1,199 项通过、1 个计时断言失败后单独通过、7 跳过、1 预期失败。构建 wheel 并通过本地模拟服务。见 [验证记录](reports/index/agentx-verification.json)|全量测试矩阵、完整外部轨迹与大规模回放。端到端冒烟首轮注册超时，调整配置后通过|
|InferenceX-app|五工作区 15,405 项通过、3 项跳过，类型检查通过。部分包在独立复跑时放宽超时。见 [测试记录](reports/tools/app-tests.txt)|Cypress、完整生产构建、外部视频工件、生产数据库与线上缓存|
|跨仓|三组夹具共 30 条测量及新模拟服务 3 条测量，核对实际 CLI 与入库映射。见 [夹具结果](reports/index/contract-results.json) 和 [模拟结果](reports/index/mock-results.json)|实验在入库参数处结束。GPU 型号、引擎、模型前缀与卡数为测试映射而指定，不可用于容量规划|

**【推测性观点，高置信度】** 若要用这些仓库做硬件选型，最有价值的下一步是抽一条真实运行，把配方、原始 JSONL、聚合 JSON、数据库行、曲线快照与 API 响应对齐。先核对有效性和质量证据，再在共同工作负载与相同服务目标下比较吞吐、时延、功耗和成本。若用于源码学习，可直接从跨仓验证中的四条模拟记录开始，沿链接查看每一次转换。

## 如何复核研究材料

- [源码验收脚本](reports/tools/verify_sources.py) 在根目录运行 `python3 reports/tools/verify_sources.py`，检查固定提交、远端、工作树、子模块、Git 对象完整性和逐文件哈希。
- [索引生成器](reports/tools/index_sources.py) 使用 Python 3.11+ 和 [锁定的解析器版本](reports/tools/index-requirements.txt)。运行 `python3 reports/tools/index_sources.py . /tmp/inferencex-index` 可独立生成 JSONL、summary.json 和 catalog.js。按路径规则推定的用途可能与文件实际职责不同，常见调用是语法出现次数，不能当作运行频次或完整调用图。
- 每行一个文件的清单分别为 [InferenceX](reports/index/InferenceX.jsonl)、[agentx-harness](reports/index/agentx-harness.jsonl)、[InferenceX-app](reports/index/InferenceX-app.jsonl)。owner 为点号时属于主仓。symbols 中每项按名称、语法节点、起行、止行排列，行号从 1 开始。JSONL 中保留 Git 模式、对象 ID、字节数和 SHA-256。
- [跨仓探针](reports/tools/contract_probe.py)、[harness 复跑脚本](reports/tools/verify_agentx.sh)、[App 复跑脚本](reports/tools/verify_app.sh) 和各报告列出的命令可复核实验。建议将依赖与运行产物保存在临时目录。
- [HTML 生成器](reports/tools/render_reports.py) 使用 [阅读器依赖](reports/tools/reader-requirements.txt)、Chrome 与 Mermaid 11.12.1 的 mermaid.min.js。运行 `python3 reports/tools/render_reports.py /path/to/mermaid.min.js` 可从 Markdown 重新生成内嵌 SVG 和源码节选。节选最多展示 140 行，每行最多 600 字符，完整内容可打开原文件。[浏览器检查](reports/tools/verify_reader.py) 覆盖断网阅读、引用弹窗、检索与分页。已有 HTML 无需安装生成工具。
