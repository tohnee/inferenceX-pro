# 原始工件检索与复现

## 两处下载源覆盖了哪些工件

2026 年 12 月 5 日查询两处公开存储。第一处是 InferenceX-app [内置的 GCS 备份桶](https://github.com/SemiAnalysisAI/InferenceX-app/blob/3aa13aded9b8636c8c1ef3594f8a75303415ee7f/packages/db/src/lib/gcs-artifacts.ts#L1-L19)，可匿名读取，按 7 月 1 日至 12 月 5 日共 158 个日期前缀分页列举 `agentic_*` 和 `bmk_agentic_*` ZIP，实际对象日期为 7 月 28 日至 11 月 11 日。[目录](backup/artifacts.jsonl.gz)含 12,037 条，下载地址固定到对象的 generation。第二处是 [GitHub Actions 工件接口](https://docs.github.com/en/rest/actions/artifacts#list-workflow-run-artifacts)，按来源运行分页列出，下载使用具有公开仓库读取权限的 gh。[613 份目录](acquisition/runs/)对应总体中全部明确指向公开 InferenceX 的运行。不同来源的可用期互补。

|枚举或读取步骤|数量|单位|
|---|---:|---|
|GCS 原始 `agentic_*`|6,323|ZIP|
|GitHub 可用原始 `agentic_*`|5,472|ZIP|
|两个目录的交集|4,605|工件 ID|
|GitHub 额外补充|867|ZIP|
|合并去重，全部已检查|7,190|ZIP|
|含有可读 `profile_export_aiperf.json`|6,483|ZIP，本批各含 1 份|
|可读 ZIP 内无此成员|707|ZIP|
|未完成读取或下载出错|0|ZIP|

[检索覆盖校验](acquisition/check.json)逐 ID 对比应读取和实读的集合。GCS 目录包括没有正式点的源运行，可以用于反向查找失败工件。GitHub 的范围限于正式点指向的公开仓库运行。707 个无摘要的 ZIP 是工件数，其中包括未生成结果的尝试，不能当作看板缺字段点。另见[同源辅助日志补查](supplemental.md)。两处都读过的 5 个工件按 ID、成员路径和摘要 SHA-256 核对后合并。

**对来源不明确或其他仓库的补查。** 对两个外部仓库的 5 个运行，按看板给出的仓库和运行号请求 GitHub 工件接口。另有 29 个运行仅有正数 ID，没有仓库名，额外按公开 InferenceX 仓库检索。34 次请求均返回 HTTP 404，见[逐次请求和时间](acquisition/other-runs.json)与[补查脚本](acquisition/other_runs.py)。这 34 个运行覆盖 263 点。404 限定于给定仓库、路径和读取权限，无法判断工件是否曾存在。另 8 个点没有可用于 Actions 查询的正数运行号。

**字节级验证范围。** 大批量检查使用 HTTP Range 读取 ZIP 末尾目录与所需成员，验证范围、成员长度、CRC32，记录解压后成员的 SHA-256。使用原件解析布尔值，GCS 批量快照保留匹配所需字段，GitHub 批量快照保留解析后的摘要。未对 7,190 个大包逐一下载全包或验证全包 SHA-256。七个反例额外保留[原始摘要字节和配套的完整聚合 ZIP](matching/siblings/)，两个深查案例保留[完整原始 ZIP 和接收端证据](publication/)。六个覆盖率反例的原始请求成员也已保留。压缩 JSONL 每行一条，使用支持串联 gzip 的读取器（如 Python gzip 或 gzip -dc）。

## 在已有快照上离线复查

从案例目录执行以下命令。基本验证使用 Python 3.11+ 标准库、Bash 与常见命令行工具。完整验证还需要项目中的三仓 Git 历史、支持 `merge-tree --write-tree` 的 Git、Bun 与本机已缓存的锁定 npm 依赖、Playwright 及浏览器。报告渲染依赖 markdown-it-py 和 beautifulsoup4，见[版本表](../../reports/tools/reader-requirements.txt)。无需 GPU、云凭据或生产数据库。

```bash
bash verify.sh
bash verify.sh --full
```

[证据校验和](SHA256SUMS)固定交付快照。基本验证从已归档的 API 和原始工件提取物重建总体、7 对证据、四类数量和排除清单，复算时间覆盖率，再检查派发、接收回执、历史与当前图表。完整验证另重建代码摘录，用历史 SQL 和本地 PGlite 重放真实重试记录，检查报告及逐点清单的离线可读性。若首次使用 Bun 且本机无依赖缓存，可先运行 `bash publication/replay_order.sh` 获取锁定依赖。看板在线访问无需认证，GitHub 重新拉取需正常登录的 gh。依赖网络的步骤与离线核验分开。

## 重新采集一轮

从案例目录执行 `bash acquire.sh`。脚本会在新建的临时工作目录保存数据，结束时打印目录名，原快照不变。需 curl、gh、Python 的 requests 与 httpx，本次版本分别为 2.34.2 和 0.28.1。默认 GCS 枚举终点为本次采证日期，可设 `END_DATE` 更新。看板返回的是重采时的历史集合，日期上界只用于 GCS 列举。采集脚本优先读取 GCS，另从 GitHub 补充，接口限额、过期或网络错误可能改变实际可得性。执行各子命令可在中断后复用已有目录。新增其他仓库、命名约定或稀疏点时，需要先审阅新候选，脚本对无法充分核验的身份保留未知或报错。

|阶段|脚本及输出|
|---|---|
|历史总体|[census.py](population/census.py) → [归档响应](population/responses/http.json)、[唯一点](population/points.jsonl)、[来源](population/runs.jsonl)|
|GCS|[列举](backup/list_gcs.py) → [合并目录](backup/catalog.py) → [读取成员](backup/downloader.py) → [摘要](backup/summaries.jsonl.gz)|
|GitHub|[目录和下载](acquisition/github.py) + [差集](acquisition/plan_missing.py) → [摘要](acquisition/summaries.jsonl.gz)|
|身份匹配|[核对反例配套工件](matching/counterexamples.py) → [逐点匹配](matching/match.py) → [逐点清单](matching/points.csv)|
|发布与原因|[生产派发](audit/trace.py)、[历史源码](audit/code.py)、[覆盖率](audit/recompute.py)、[生产回执](publication/collect_cases.py)、[真实重试记录](publication/collect_retry.py)|
|可见性|[图表响应](visibility/capture.py)与[浏览器](visibility/browser.py)，具体命令见[图表复核](visibility.md)|

在线脚本 `acquire.sh` 聚焦总体重建及四类计数，回执、浏览器与代码复查按独立章节执行。七份反例的配套工件在本次均来自 GCS，配套核对脚本的联网下载按该来源实现。若新发现只有 GitHub 来源的反例，需额外获取配套 ZIP 并校验，不能仅靠同名工件归属。
