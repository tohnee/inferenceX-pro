# 复现 #445708、#445709 的 GPU 缓存计数核查

[案例报告](report.md) · [离线阅读版](report.html) · [App 补丁](patches/InferenceX-app.patch) · [实验账本](evidence/lab/points.csv) · [前沿变化](evidence/lab/frontiers.csv)

## 离线核验与临时库实验

在本目录、普通用户下运行。工具为 Python 3.11、Git、Bash、Bun 1.4.4、PostgreSQL 17（本次 17.11，需要 `initdb`、`pg_ctl`、`psql`、`createdb` 在 PATH）。服务器工件解压和多次数据库建库需要数 GB 临时空间。若本机已有 `~/.cache/inferencex-replay/bun-1.4.4/bun`，脚本优先使用它。下面的输出目录由调用者保留。

```bash
out=$(mktemp -d)
bash scripts/verify.sh "$out" --db
```

不带 `--db` 时，只解包验证十份压缩工件、复算请求与时间片、核对 TP0 日志、历史 App 输出和生产回执。该模式仍需要历史 App 依赖；若只需用 Python 复算，以下三个命令仅使用标准库。

```bash
out=$(mktemp -d)
python3 scripts/inputs.py "$out/input" --out "$out/hashes.json"
python3 scripts/recompute.py "$out/input" --out "$out/recomputed.json"
python3 scripts/server_log.py "$out/input" "$out/worker.json" --ledger "$out/recomputed.json"
```

数据库部分也可单独执行 `bash scripts/replay.sh "$out/lab"`。它从兄弟目录 `../../InferenceX-app` 的固定提交导出干净副本，校验并应用补丁，生成只监听 `127.0.0.1` 的临时 PostgreSQL 和只读 API 角色。连接串固定指向本地实验库。结束时停止并移除临时集群；可保留比较用的 JSON、CSV 和日志。离线模式依赖 Bun 本地包缓存。新机器可先在独立目录为当前锁文件与附带的历史锁文件填充一次缓存：

```bash
dep=$(mktemp -d)
mkdir "$dep/app" "$dep/oct"
git -C ../../InferenceX-app archive 8514965d7c1dcac54bc890a73543f50806058f4e | tar -xf - -C "$dep/app"
cp ../agentx-mixed-provenance/history/lock/445010/{package.json,bun.lock} "$dep/oct/"
(cd "$dep/app" && bun install --frozen-lockfile --ignore-scripts)
(cd "$dep/oct" && bun install --frozen-lockfile --ignore-scripts)
```

若只需验证交付文件完整性，在案例目录运行 `shasum -a 256 -c SHA256SUMS`。清单覆盖原 ZIP、回执、证据、补丁、脚本和报告。[文件摘要](SHA256SUMS)

## 固定版本

| 组件 | 核查的默认分支提交（2026-12-07） | 历史运行所用 |
|---|---|---|
| InferenceX | [8a4bef40012d](https://github.com/SemiAnalysisAI/InferenceX/commit/8a4bef40012d6f4fc906eb8dced7771e3728d31f) | [10 月 14 日运行，7ee38eaa51fb](https://github.com/SemiAnalysisAI/InferenceX/commit/7ee38eaa51fbde61fab6337417d373f82f0e0e67) |
| agentx-harness | [18015a2d77a6](https://github.com/SemiAnalysisAI/agentx-harness/commit/18015a2d77a6077bee9750c6929a889d52c7df54) | [agentx-v1.0.7，0f885254c305](https://github.com/SemiAnalysisAI/agentx-harness/commit/0f885254c30522e58b601848ca70d5bed1662694) |
| InferenceX-app | [8514965d7c1d](https://github.com/SemiAnalysisAI/InferenceX-app/commit/8514965d7c1dcac54bc890a73543f50806058f4e) | [10 月 21 日入库，3ea11c8a407b](https://github.com/SemiAnalysisAI/InferenceX-app/commit/3ea11c8a407b093a84cd82f403322e7e9cd87812) |

补丁以表中的 App 默认分支提交为基底。工作日志内 `srt-slurm-sha.txt` 给出执行端 `545233a0d36e7d21cf74bb01a4365475c9214003`。它指向 Slurm 部署代码。申请的 GPU、镜像、recipe 指纹和并发记录在各自原件和查验结果中。[工件目录](evidence/artifacts.json) · [执行端记录](evidence/worker.json)

## 应观察到的结果

| 检验 | 输出 |
|---|---|
| 两个真实原件 | #445708 得 404,856,320／424,614,996；#445709 得 477,813,760／500,759,422。各自的预热、正式请求与两种直方图同时闭合。见 [独立总账](evidence/recomputed.json)。 |
| 原库与修复库 | `base` 是固定的默认分支。`fixed` 使用完整原件与补丁。`unknown` 保留原件副本中所有请求和时间片，仅移除异常点预热 `prefill_compute` 的 `stats.total` 旁证。见 [改动脚本](scripts/missing_evidence.py) 和 [60 行结果](evidence/lab/points.csv)。 |
| 正常点与幂等性 | 修复后并发 16／28 两个对照保留完整精度。两次重复导入与强制回填后，四点的行内指标、两个 API 的测点字段、图表坐标与成员均与首次挂载后相同。见 [数据库事务结果](evidence/lab/fixed/transactions.json)。 |
| 既有历史行升级 | `upgrade` 从已有四点和 29 个同群点的 v23 库开始，实际运行迁移和未带 `--force` 的官方过期回填。两轮候选数为 4、0，再整批导入 4 个重复点。见 [升级前后](evidence/lab/upgrade/transactions.json)。 |
| 前沿 | `frontiers.csv` 每行给出公开基线和实验分支的坐标、前沿标记／计数、增删 ID。`all` 中的 33 是全体点数，`front` 是筛选后的前沿数。空单元格表示点没有出现在该张筛选后的图中。见 [逐图结果](evidence/lab/frontiers.csv)。 |
| 回归 | 五个数据库测试文件 49 项通过，两个 API 契约文件 23 项通过。仓库规定的 `bun run typecheck` 和 API 文档完整性检查均纳入重放。见 [数据库测试](evidence/lab/tests.log)、[API 契约](evidence/api-contract-tests.log) 与 [官方类型检查](evidence/typecheck.log)。 |

补充核查中，单独使用 `tsc --noEmit -p packages/db/tsconfig.json` 在原提交和补丁上同报 `telemetry-receipt.ts` 的 5 个既有类型错误。为该独立命令指定 `--lib ESNext,DOM,DOM.Iterable` 后通过。仓库自身的类型检查通过。[独立 tsc 诊断](evidence/standalone-tsc.log) · [含实验驱动的最终类型检查](evidence/lab/typecheck.log)

## 文件与来源

- [原件清单](evidence/artifacts.json) 保留 4 个原始归档和 4 个聚合归档的 GCS 对象版本、大小、服务端校验值与地址。[服务器日志清单](evidence/server-log-artifacts.json) 保留另外 2 个服务器端归档。`inputs/` 内留存这 10 份完整原件。[SHA-256 清单](evidence/hashes.json) 给出主工件和所选成员的指纹。`inputs.py` 在读取和重取时校验字节数与 GCS MD5。
- [两份生产入库日志和四个相关的完整性回执分片](inputs/production/) 已随案例归档。[摘取脚本](scripts/receipts.py) 逐点核对两批入库动作，以及服务端导出／请求轨迹的 8 个线上压缩 MD5。[公开 HTTP 快照](evidence/public-views.json) 保留 13 个 GET 的 URL、时刻和完整响应摘要，另保存 [33 点列表原文](evidence/public-benchmarks.json.gz)。
- [实验脚本](scripts/lab.ts) 调用官方聚合映射、整批入库、待挂附件筛选、轨迹预计算及写入入口。[API 取数](scripts/capture.ts) 直接调用实际 GET handler；[最终断言](scripts/compare.py) 比较四点、29 个旁观行、两个读 API 和八组看板视图。
- 公开数据会变化。要另存新的只读快照，可运行 `python3 scripts/public.py "$out/public"`。要重新下载上游原件，可对 `inputs.py` 和 `server_log.py` 使用 `--refetch`；固定对象版本和校验值均须吻合。用 `python3 scripts/receipts.py "$out/fresh" "$out/wire-md5.json" "$out/new-receipts.json"` 可从 GitHub 重取生产回执，需已登录的只读 `gh` 且 Actions 仍提供该工件。
- [图形脚本](scripts/figure.py) 使用 Matplotlib 从复算 JSON 绘制 token 总账。若修改报告，可用带 `markdown-it-py` 的 Python 运行 `python3 scripts/render.py` 更新本地 HTML。

