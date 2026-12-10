# 原始标记为 false 的点是否出现在正式图表

[返回总报告](README.md) · [历史查询分母](population.md) · [匹配方法](matching.md) · [七点四种视图的逐项响应](visibility/api/points.json) · [浏览器选中读数与链接](visibility/browser/observations.json)

**【已证实事实】7/7 个点能从生产域名的历史图表按 ID 找到，其中 6 个有正吞吐。** 先据已下载工件中的 `metadata.submission_valid=false` 与同运行测量指纹完成[逐点匹配](matching/false.jsonl.gz)，再查公开图表。按 `runId` 精确查询与按 `date` 截至当天查询，两条路径都返回这七个点，`benchmark-siblings` 也全部返回原 GitHub 运行和点 ID。**其中 #439301、#440062 两个点在该硬件/精度、每卡总吞吐指标下，开启最优点和每 SKU 最佳筛选后仍然出现在历史前沿。** 另外五个可以在关闭这两项筛选后查到。七个均未出现在本次当前曲线查询中。发布、默认筛选与当前快照是不同问题。

## 1. 实际 API 响应

2026-12-05 请求生产站 `/api/v1/views/inference`，固定 `scenario=agentic-traces`、`metric=y_tpPerGpu`、模型、硬件与精度。默认横轴为 P90 交互速度。依次查询精确运行、历史日期、相同历史日期开启 `best=true&optimal=true`、无时间限制的当前曲线。除第三种状态外，明确设置 `best=false&optimal=false` 保留非前沿点。四种请求均无 `unofficialrun` 参数。另用 `/api/v1/benchmark-siblings?id=…` 对照详情 ID 和来源运行。原始请求 URL、响应时间和 SHA-256 见 [HTTP 清单](visibility/api/http.json)。

| 点详情 | 日期 | 模型 / 硬件 / 计算框架 | 并发 | 主图 x（tok/s/user） | 主图 y（tok/s/chip） | 截至当天，仅最优与每 SKU 最佳 |
|---|---|---|---:|---:|---:|---|
| [#439242](https://inferencex.semianalysis.com/zh/infx/inference/agentic/439242) | 08-08 | GLM-5.2 / B200 / SGLang | 16 | 10.154918 | 2602.39471 | 隐藏 |
| [#439301](https://inferencex.semianalysis.com/zh/infx/inference/agentic/439301) | 08-08 | GLM-5.2 / MI325X / SGLang | 2 | 20.712510 | 778.46172 | **保留** |
| [#439555](https://inferencex.semianalysis.com/zh/infx/inference/agentic/439555) | 08-12 | MiniMax M3 / MI355X / vLLM | 4 | 36.363636 | 3170.30237 | 隐藏 |
| [#439560](https://inferencex.semianalysis.com/zh/infx/inference/agentic/439560) | 08-12 | MiniMax M3 / MI355X / vLLM | 1 | 52.576236 | 2115.26933 | 隐藏 |
| [#439567](https://inferencex.semianalysis.com/zh/infx/inference/agentic/439567) | 08-12 | MiniMax M3 / MI355X / vLLM | 1 | 53.022269 | 4240.80449 | 隐藏 |
| [#440062](https://inferencex.semianalysis.com/zh/infx/inference/agentic/440062) | 08-19 | GLM-5.2 / MI355X / ATOM | 8 | 69.930070 | 10015.67539 | **保留** |
| [#445010](https://inferencex.semianalysis.com/zh/infx/inference/agentic/445010) | 10-15 | Kimi K3 / MI355X / vLLM | 24 | 0（横轴值不可用） | 0 | 隐藏 |

#445010 的 `tput_per_gpu` 为 0，历史行缺少有效的 `p90_itl`/`p90_intvty`。视图返回坐标 (0,0)，只说明该 ID 在返回集合中，无法把它当作有意义的成功运行或据此判定用户速度为零。六个正吞吐点给出独立的反例。表中的“保留”限定该日期、轴、硬件和精度，未声称当时网站首页默认选中该模型，或当年页面外观与今天相同。

## 2. 在公开主图实际点选

**[打开 #439301 的历史图表](https://inferencex.semianalysis.com/zh/infx/inference/glm-5-3?i_gpus=mi325x_sglang&i_seq=agentic-traces&i_prec=fp8&i_metric=y_tpPerGpu&i_best=1&i_optimal=1&i_xmode=interactivity&g_runid=31229823255&g_rundate=2026-08-08)。** 该点位于红色历史前沿上。浏览器使用无登录 Chromium，依据可见坐标轴定位并点击点，面板读到单节点、8 芯片、TP8、并发 2、x=20.713、y=778.462。详情链接含 `/agentic/439301`，来源指向 [31229823255](https://github.com/SemiAnalysisAI/InferenceX/actions/runs/31229823255)。数字均与原始图表 API 舍入至三位小数一致。

![在开启仅最优和每 SKU 最佳筛选的中文历史图表中点选 #439301](visibility/browser/chart-439301.png)

**[打开 #439242 的历史图表](https://inferencex.semianalysis.com/zh/infx/inference/glm-5-3?i_gpus=b200_sglang&i_seq=agentic-traces&i_prec=fp4&i_metric=y_tpPerGpu&i_best=0&i_optimal=0&i_xmode=interactivity&g_runid=31141585420&g_rundate=2026-08-08)。** 该点位于绿色前沿之外，关闭筛选后可以点击。面板读到单节点、8 芯片、TP8、并发 16、x=10.155、y=2602.395。详情链接含 `/agentic/439242`，来源指向 [31141585420](https://github.com/SemiAnalysisAI/InferenceX/actions/runs/31141585420)。页面标题将 GLM-5.2 与 GLM-5.3 合并展示，身份由具体点 ID 和运行号确认。截图没有嵌入工件字段，`false` 的证据需从同 ID 对应的原始摘要读取。

![关闭最优点筛选后，选中历史曲线之外的 #439242](visibility/browser/chart-439242.png)

**证据边界。** 这是今天的生产站对历史快照的重放，不能复原 2026 年 8 月当日网页逐像素外观。无效标记来自工件，图表只提供发布可见性。单凭点在前沿不能确定曾被哪些用户看到，也不能据此计算对实际采购决策的影响。

## 3. 复算入口

```bash
# 在案例目录执行，校验归档响应哈希并按 ID 重建四种视图
python3 visibility/capture.py visibility/api --offline

# 另建目录重新在线采集，并实际点选两个案例
out=$(mktemp -d)
python3 visibility/capture.py "$out/api"
python3 visibility/browser.py "$out/browser" --api-dir "$out/api"
```

浏览器取证使用 Playwright 1.60.0 与 Chromium，脚本验证详情链接、来源运行与面板坐标。七点端点核验和两点浏览器核验均已实际执行。若未来界面调整，优先检查定位器以及点 ID 是否仍在指定快照，再比较可见性。
