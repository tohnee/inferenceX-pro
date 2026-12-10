# 排除无效候选后，两个历史图表前沿怎么变

[打开前后对照图](frontier/explore.html) · [18 行逐场景比较](frontier/comparison.csv) · [每种视图的增减集合](frontier/sets.json.gz) · [修复后所有竞争点的坐标](frontier/projections.json.gz) · [修复前的同口径坐标](../agentx-current-replay/frontier/projections.json.gz)

**【已证实事实】完整批次按原始标记回放，#439301 退出双筛前沿，#440062 的槽位仍由有效重试占据。** 两个原测量单独回放时，修复前 `false` 都能进入前沿，修复后都被拒绝。打开重试选择后，情况不同。MI325X 并发 2 没有其他副本，去掉 #439301 使前沿从 3 点缩到 2 点。MI355X 并发 8 有一个较新的原生 `true` 副本，修复前的整批回放就已经选中了它，修复后仍由它入选。**后一例的曲线外观几乎不变，回执里的拒绝记录才能表明旧件已被识别为无效。** 以下均为临时库内重建，历史生产记录保持原样。

## 1. 明确为 false 时，退出与补位的逐点结果

两例位于 GLM-5.2/5.3 模型组的 Agentic Traces 场景。横轴为 P90 用户速度，单位 tok/s/user。纵轴为每芯片总吞吐，单位 tok/s/chip。按 `date` 查询截至原测量日仍有效的曲线。筛选 GPU 基础型号和精度，纳入所有框架。双筛表示同时要求该点处于系列内前沿（`optimal=true`），其系列也要成为同 SKU 的最佳系列（`best=true`）。

| 测点及入库方式 | 修复前 → 修复后，SKU/精度候选数 | 修复前 → 修复后，双筛点数 | 谁退出，谁补位 |
|---|---:|---:|---|
| #439301，2026-08-08 MI325X FP8，固定旧件或重新聚合 | 7 → 6 | 3 → 2 | 原点退出，无新增 |
| #439301，同运行完整批次 | 7 → 6 | 3 → 2 | 只剩 #439298、#439299，无新增 |
| #440062，2026-08-19 MI355X FP4，固定旧件或重新聚合 | 17 → 16 | 6 → 5 | 原点退出，无新增，ATOM 仍是最佳系列 |
| #440062，同运行完整批次 | 17 → 17 | 6 → 6 | 两版都选择同一有效重试，前沿集合不变 |

**#439301 的完整运行只有一件被拒绝。** [来源运行](https://github.com/SemiAnalysisAI/InferenceX/actions/runs/31229823255) 共 7 个候选。修复后的回执对并发 2 记为 `submission_invalid`，其余 6 个均为 `written`。原点的坐标为 (20.712510, 778.46172)，两侧的 #439298 和 #439299 分别为 (16.78697, 813.031) 和 (27.08559, 688.241)。原点消失后，其他竞争者仍被两侧的点支配，未产生新前沿点。整个模型组该日期的 SQL 结果从 17 点变为 16 点，在仅设模型、AgentX 和日期的默认视图中从 12 点变为 11 点。

**#440062 要以测量身份判断。** [来源运行](https://github.com/SemiAnalysisAI/InferenceX/actions/runs/31765309673) 在同槽位有两次上传。单独回放旧件，原坐标 (69.930070, 10015.67539) 被移除，ATOM 余下 #440061、#440064、#440065、#440066、#440067。SGLang 的 10 个候选也参与比较。移除旧件后 ATOM 的前沿面积从 1,168,536.659 降至 1,146,848.470，仍超过 SGLang 的 780,849.841，故没有换框架。整个模型组的 SQL 结果从 47 点降到 46 点，默认 AgentX 视图从 32 点降到 31 点。

| 同是 MI355X、ATOM、FP4、TP4、并发 8 | 原 #440062 | 重试测量 |
|---|---:|---:|
| 原始摘要工件 / 配套聚合工件 | 9210205845 / 9210205002 | 9211896755 / 9211895828 |
| 生成作业 | [尝试 1](https://github.com/SemiAnalysisAI/InferenceX/actions/runs/31765309673/attempts/1) | [尝试 2](https://github.com/SemiAnalysisAI/InferenceX/actions/runs/31765309673/job/94694700848) |
| 原生标记 / 完成请求 | false / 842 | true / 1046 |
| 横轴 / 纵轴 | 69.930070 / 10015.67539 | 74.294205 / 9651.09687 |
| 修复后完整批次的判定 | submission_invalid | written |

完整运行的 8 个候选中只拒绝旧件，其他 7 个进入数据库。把旧件设为 `true` 或删除字段，较新重试仍胜出。两版在这一批的原生状态下返回相同的 6 点双筛集合，重试与其余 5 个 ATOM 点共同入选。为防止误把重试称为 #440062，图中对它使用明确标注的本地模拟编号 9000003。详见[配对工件与上传作业](../agentx-current-replay/pipeline/provenance.json)、[完整批次入库行](regression/after/selectedRuns.json)和[逐候选回执](regression/after/receipts.jsonl.gz)。

## 2. 标记与重试的效果分开检查

| 实验输入 | 标记 | #439301 的原测量 | #440062 的原测量 |
|---|---|---|---|
| 固定旧聚合配套原始件，或重新聚合 | false | 入选 → 拒绝 | 入选 → 拒绝 |
| 同上 | true | 两版均入选 | 两版均入选 |
| 同上 | 缺字段 | 两版均入选，修复后标记未知 | 两版均入选，修复后标记未知 |
| 完整批次，仅改变目标旧件 | false | 入选 → 拒绝 | 两版均由有效重试占位 |
| 同上 | true 或缺字段 | 两版均入选 | 两版均由有效重试占位 |

此处“入选”同时核对了 SQL 结果、未过滤曲线与两项筛选后的曲线。精确运行查询也得到相同的目标身份。默认视图仅指定模型、AgentX 和日期，纵轴为每美元 token 数，与上述总吞吐图分开计数。**不设日期时**，冻结的最新截面有 171 个模型组 AgentX 点，两个旧 ID 在修复前已被后续批次替换。修复前后最新 SQL 点集保持一致。因此仅比较最新首页看不出这次修复有没有成功。

## 3. 回放实证与适用范围

1. **先做失败测试。** 重新执行修复前实际入库结果的图表 GET，将其交给要求排除明确 `false` 的[回归断言](frontier/check.py)。[失败日志](frontier/red.txt)显示原测量仍在 SQL 和前沿。随后同一组断言在修复后的实际入库行上[通过](frontier/green.txt)。
2. **保留真实竞争。** 复用 [2026-12-05 的公开快照](../agentx-current-replay/frontier/public/http.json)，含两个模型键、549 个物理点、75 个运行。迁移临时 PostgreSQL 17.11，按原日期与运行排序还原公开候选。先对照 30 组线上基线，核对所有 AgentX 点 ID、点坐标、系列、两个筛选标记与生效精度。单点实验只替换该点，完整运行实验替换该运行的全部已入库成员。其他运行保持冻结状态，以便识别因本次修复直接引起的增减。这次检验仅覆盖目标运行重新入库的影响。[其余 5 个反例](regression/before/database.json)中，#439242 同属 GLM 模型组，硬件为 B200，另 4 个属于 MiniMax 或 Kimi 模型组，均在两个目标的 SKU 比较范围之外。
3. **实际执行原版查询和筛选。** [回放程序](frontier/replay.ts)调用 [数据 GET](../../InferenceX-app/packages/app/src/app/api/v1/benchmarks/route.ts#L12-L25)与[图表 GET](../../InferenceX-app/packages/app/src/app/api/v1/views/inference/route.ts#L349-L398)。[历史 SQL](../../InferenceX-app/packages/db/src/queries/benchmarks.ts#L268-L325)限定日期或运行，[最新 SQL](../../InferenceX-app/packages/db/src/queries/benchmarks.ts#L379-L459)读取当前曲线。随后[选场景、映射坐标](../../InferenceX-app/packages/app/src/lib/views-api/series.ts#L275-L341)，[计算前沿并选出 SKU 最佳](../../InferenceX-app/packages/app/src/lib/views-api/series.ts#L374-L450)。[面积公式](../../InferenceX-app/packages/app/src/components/inference/utils/best-series-per-sku.ts#L450-L467)在本例等于按 x 降序累加 x 乘以新增覆盖的 y。修复发生在写入前，图表代码无需改变。
4. **区分新建与存量。** 这里将候选集重新建库，因此被拒绝的行不再出现在该次实验。对已有旧行执行修复后的再次入库，跳过候选不会删除已存在的生产行。[非空数据库对照](checks/populated-after.json)专门验证了这一边界。图表读数属于冻结负载和当前查询口径，无法用来推断部署后的历史记录已被删除或未来排名。

```bash
# 在案例根目录运行，使用已冻结的实际入库输出
out=$(mktemp -d)
bash frontier/run.sh "$out" regression/after
python3 frontier/check.py "$out"
python3 frontier/check_browser.py "$out"  # 可选，需要 Playwright 和 Chromium
# 在同一断言上复现修复前的失败
BASE_ONLY=1 bash frontier/run.sh "$out/before" ../agentx-current-replay/pipeline
python3 frontier/check.py "$out/before"  # 预期失败
```

[图表回放脚本](frontier/run.sh)默认离线，使用锁定的 Bun 1.4.4、临时源码、临时数据库和随机本地端口，结束后清理。无需生产权限。可查看[原始入库回归](regression.md)了解如何从 ZIP 重新生成输入。交互图已在离线 Chromium 的 390 和 1280 像素宽度检查切换版本、测点、标记、日期和双筛。
