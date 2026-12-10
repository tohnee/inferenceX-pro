# 纠正与回滚后，按旧 ID 还能读到什么

[交互查看各阶段的曲线与轨迹](evidence/api/explore.html) · [七个 ID 的逐阶段状态](evidence/api/points.csv) · [全部图表查询与增减点](evidence/api/views.csv) · [校验摘要](evidence/api/summary.json)

**【已证实事实】提交纠正后，七个原 ID 的详情、时间线和请求图表均返回 404。三个有效重试以本地新 ID 返回 200，另四个没有替代。** 同一非空 PostgreSQL 实例依次执行预览、纠正、再次纠正、回滚和再次回滚。纠正时，历史吞吐图上的 #439301 消失，#440062 被一组不同坐标替代。回滚后，旧 ID、请求内容和前沿都恢复。只看曲线点数会漏掉 #440062 的变化。

## 两次历史测量如何改变前沿

前沿限定在 GLM-5.2/5.3 的 Agentic Traces，同 GPU 型号、同精度，允许所有框架参与。图表使用模型组在指定日期仍有效的测量。横轴为 P90 用户速度（tok/s/user），纵轴为总吞吐（tok/s/chip）。同时要求点处于系列内前沿（`optimal=true`），系列在该 SKU 上最优（`best=true`）。[全部 URL 和响应摘要](evidence/api/before.json)记录筛选条件。

| 日期与测点 | 纠正前 | 纠正后，重复纠正结果相同 | 回滚后 |
|---|---|---|---|
| 2026-08-08，MI325X FP8，#439301 | 7 个候选，3 点前沿。并发 2 位于 (20.712510, 778.46172) | 6 个候选，2 点前沿。剩 #439298 和 #439299，没有新点补位 | 原坐标恢复，前沿 3 点 |
| 2026-08-19，MI355X FP4，#440062 | 17 个候选，6 点前沿。ATOM 并发 8 位于 (69.930070, 10015.67539) | 同为 17 个候选、6 点前沿。本地 #9440062 在 (74.294205, 9651.09687) 取代旧测量，其余 5 个前沿点未变 | #9440062 退出，#440062 及原坐标恢复 |

**#439301 的撤下还影响后续日期。** 精确到 8 月 8 日，整个模型组由 17 点降至 16 点，模型组默认图由 12 点降至 11 点。同日的 #439242 也已换成有效副本，它属于 B200，不在 MI325X 的比较范围内。8 月 19 日整个模型组由 47 点降至 46 点，默认图由 32 点降至 31 点。该日期的查询仍包含早先发布的 #439301，纠正后净减 1 点。#440062 及其替代各占 1 点，MI355X 自身的点数保持不变。用精确运行查询，两例的前沿变动方向与历史日期一致。不设日期时，最新 GLM 截面的 171 个测点及其图表投影均不变，后续批次已经取代这些历史测量。

**#440062 的轨迹在纠正前已经来自有效重试。** [公开详情取证](inspection/public/http.json)与[原件配对](seed/expected.json)表明，旧 ID 的性能汇总是 842 次完成、每芯片 10015.67539 tok/s，时间线却与有效重试的 1,133 条请求相同。纠正后新 ID 的完成数为 1,046，时间线仍为该组 1,133 条请求。#439242 也存在相同现象，两阶段在各自 ID 下都返回 832 条同源请求。这两例的时间线内容哈希保持相同，但可访问 ID 和聚合指标改变。回滚会忠实恢复原有的混合状态。[与七个公开点逐字段比对](evidence/public-comparison.json)，初始状态下的完整点记录、时间线和请求图表均一致。七个原 ID 和三个重试 ID 合计关联八份独立 JSONL，去重后核对 5,931 条实际请求。公开响应可证明内容相同，无法据此推断当时形成混合状态的具体写入顺序。

## #445010 的轨迹随测量身份切换

| 阶段 | 旧 #445010 / 本地 #9445010 时间线状态码 | 总请求 | 预热 | 正式测量 | 正式无错误 / 有错误 | 吞吐 tok/s/chip |
|---|---|---:|---:|---:|---:|---:|
| 纠正前、预览后 | 200 / 404 | 289 | 265 | 24 | 1 / 23 | 0 |
| 纠正后、再次纠正 | 404 / 200 | 2,816 | 265 | 2,551 | 2,543 / 8 | 11,984.78628 |
| 回滚后、再次回滚 | 200 / 404 | 289 | 265 | 24 | 1 / 23 | 0 |

旧轨迹来自[原始工件 11868038479](../agentx-current-replay/retry/archives/11868038479.zip)，有效轨迹来自[重试工件 11874120780](../agentx-current-replay/retry/archives/11874120780.zip)。[按原始日志独立重建](seed/timeline.py)时间线，[逐条核对](api/check.py#L242-L277)请求顺序、来源、相对时间、长度、TTFT 和 TPOT 等字段。再核对[请求图表 API 的紧凑元组](../../InferenceX-app/packages/db/src/queries/request-chart-data.ts#L142-L186)。两份工件的预热数相同，正式测量的无错误行数分别对应聚合里的完成数 1 和 2,543。原件被判为 `run_cancelled`，其 24 个正式请求的 `was_cancelled` 均为 false。运行级判定与单个请求的取消标记有不同含义。重试有效也不表示每个请求均成功。

[摘要](evidence/api/summary.json)同时记录原始 JSONL 与 API 时间线的 SHA-256。每次验证都解压原始 ZIP 并重建，再对照[按 ID 下载时间线的正式实现](../../InferenceX-app/packages/app/src/app/api/v1/request-timeline/route.ts#L55-L72)。纠正后旧 ID 不重定向到新 ID。点与重试的对应关系保留在[纠正清单](evidence/plan.json)，读者可以显式查新 ID，避免将成功轨迹归到原失败测量。

## 证据与适用范围

1. **数据范围。** [2026-12-05 的 GLM 公开查询](../agentx-current-replay/frontier/public/http.json)涵盖 549 个物理测点和 75 个运行，再用[已归档的全历史清单](../agentx-validity-history/population/points.jsonl)补齐另外两个目标运行的 17 个 MiniMax 点与 9 个 Kimi 点，合计 575 点、77 个运行。竞争测点使用公开 API 可得字段，目标原件和重试通过[真实工件与公开状态重建](seed.md)。纠正前核对线上历史、按运行、最新视图共 30 组条件下的点 ID、坐标、所属系列与筛选标记。其他模型只覆盖相关运行，无全站排名结论。
2. **读取与写入分离。** [采集器](api/capture.ts#L23-L51)在每次事务完成后新启动 Bun 进程，用无写权限的 `lab_reader` 构造 `NextRequest` 并直接调用官方 Next.js GET 处理器。由正式[数据查询](../../InferenceX-app/packages/app/src/app/api/v1/benchmarks/route.ts#L12-L25)、[视图查询](../../InferenceX-app/packages/app/src/app/api/v1/views/inference/route.ts#L349-L398)和[前沿筛选](../../InferenceX-app/packages/app/src/lib/views-api/series.ts#L374-L450)访问同一个数据库。采集器不增删目标，也不替换查询函数。更新与恢复仅由[纠正脚本](correction.md)执行。
3. **六阶段共 450 次读取。** 每阶段 75 个不同 URL，覆盖五个来源运行、三个模型的历史、两种 GPU 的曲线以及七对旧 ID 和候选新 ID 的详情、轨迹与请求图。[初始](evidence/api/before.json)、[预览](evidence/api/dry-run.json)、[纠正](evidence/api/after.json)、[重复纠正](evidence/api/idempotent.json)、[回滚](evidence/api/rollback.json)、[重复回滚](evidence/api/rollback-idempotent.json)清单均含状态码与内容哈希。完整 JSON 放在 `evidence/api/objects/<sha256>.json.gz`。纠正使其中 55 个 URL 的响应内容或状态发生变化，20 个保持原样。[保存响应时](api/capture.ts#L77-L107)先按键名规范化对象，基准列表按 ID 排序，保留请求和曲线的原有顺序。[状态比对](api/check.py#L199-L229)显示，预览与初始、重复纠正与初次纠正、两次回滚与初始，75 个响应的状态与规范化内容全部相同。568 个对照点的历史 API 行逐字段不变。
4. **边界。** 采集覆盖本地 GET 处理器和数据库，不经过公网 HTTP、CDN 或生产 Blob。每阶段独立进程使用 Next 原生临时缓存，无跨阶段缓存。没有验证线上缓存刷新、重定向或历史链接的展示。若未来另行规划上线，需独立验证缓存失效与按旧 ID 访问的行为。本次仅做本地演练。

```bash
# 在案例根目录检查归档中的完整 API 响应与原始 ZIP
python3 -B api/check.py
python3 -B api/check_browser.py
# 重新创建非空库，并在每阶段采集
tmp=$(mktemp -d)
bash lab.sh --out "$tmp/evidence"
python3 -B api/check.py "$tmp/evidence/api"
```

[校验程序](api/check.py)根据完整响应重算两份 CSV、摘要及交互图，并与归档逐项比对。[浏览器测试](api/check_browser.py)在 390 和 1280 像素宽的离线 Chromium 上切换阶段、时间范围和目标，检查点数、替代 ID、轨迹总数与页面宽度。
