# AgentX 公开历史派生指标核查

2026 年 12 月 6 日 · 6,462 个历史点 · 原件、生产回执、历史代码和公开 API 交叉验证

[完整报告](report.html) · [Markdown](report.md) · [逐点检索和交互图](explore.html) · [全部测点](results/points.csv) · [两项纠正预演](results/dry-run.csv)

**142 个正式发布点有同源重入覆盖证据，涉及 180 个缓存率字段。** 140 点现在符合现行计算。#445708 和 #445709 仍返回二次写入后的值，两者按现行计数均触发一致性保护。预演列出了恢复首次发布口径的候选值。历史口径迁移单独列出 14 点与 448 项字段。所有外部读取均为 GET。没有提供生产写入或自动应用工具。

## 三种复现方式

在本目录执行以下命令。[版本记录](versions.json)列出本次使用的工具和三个本地仓库提交。基础环境为 Python 3.11+ 与 requests，使用旁边的 `agentx-validity-history` 档案进行源目录和初始身份联接。完整复验还使用本地 `InferenceX-app` Git 对象、Bun 1.4.4 离线依赖缓存及 PostgreSQL 17。需要由普通用户执行 `initdb`。生产凭据不参与本地数据库重放。浏览检查使用 Python Playwright 与 Chrome，文档生成使用 markdown-it-py。

```bash
bash verify.sh --light
bash verify.sh
bash recompute.sh 445709 > /tmp/point-445709.json
```

| 命令 | 验证范围 |
|---|---|
| `verify.sh --light` | 不联网。校验 SHA-256、从公开响应重建 ID 普查、重解析生产回执、重建全部逐点结论、逐项比较 CSV/JSON 和字段预演。使用已归档的数值提取结果。不会重新下载原件 |
| `verify.sh` | 在上述基础上从历史 Git 对象重跑官方映射、从两份完整原件重放 PostgreSQL 的首次回填及第二次 upsert，对 268 个公开基线与四种预演逐项比对。自动销毁临时库。需要 `../agentx-mixed-provenance/history/lock/445010` 中归档的依赖锁，包含与历史版本一致的 postgres 3.4.9 |
| `recompute.sh ID` | 对冻结目录中的一个测点重取原件、完整请求和服务器 JSON，再读精确运行 API 和公开轨迹，输出数值及可对照的附件哈希。无原件时列出原因。部分原件很大。依赖 requests、Bun、已有 Git 对象、邻近幂等实验的依赖目录。GitHub 工件需要已配置只读访问的 gh，GCS 公开备份无需凭据 |
| `python3 -B check_browser.py` | 离线检查检索、翻页、三来源示例、前沿切换与移动端布局 |
| `bash refetch.sh` | 按本次 ID 和深查工件列表在新的临时目录重新采集原始证据，另外枚举最新普查供对比。依赖 gh、curl、requests、httpx、ijson、Bun。网络量达数十 GB，运行时间取决于带宽、缓存、工件可得性。脚本打印产物目录，保留结果供检查 |
| `bash refetch.sh --full` | 额外下载固定目录下全部请求文件和可得的服务器时间片，网络量可达数百 GB，解压处理量可达 TB 级。按批次回收已处理的临时文件。属于扩展检验，本报告的采样范围以原归档清单为准 |

在线抓取涉及公开 API、GitHub Actions 和 GCS。若所在环境需要代理，沿用终端 HTTP(S) 代理配置。原件到期、网络或权限改变、视图版本更新都可能导致在线重采无法匹配归档。网络重采沿用本次冻结的仓库目录与源运行号。未来新增模型、运行和工件需先更新目录并重做身份联接。本次实际运行的是各采集组件、单点在线复核、离线全链验证，未另跑一次全量网络重采或 `--full` 模式。

## 证据导航

| 路径 | 内容 |
|---|---|
| [测点总体与来源](population/summary.json)、[HTTP 清单](population/responses/http.json) | 去重后的看板总体，原始模型查询的响应时间和哈希 |
| [逐点 CSV](results/points.csv)、[数值及来源](results/evidence.jsonl.gz) | 分类、判据、复算深度、附件归属、精确运行 API、原始候选与聚合下载定位。CSV 空白代表无可报告值，使用存在标记区分缺失和零 |
| [写入顺序](results/write-sequences.jsonl.gz)、[作业原文摘行](receipts/logs.jsonl.gz)、[生产校验和](receipts/integrity.jsonl.gz) | 以点 ID、作业号/尝试号、日志成员和原行号联接。维护分片中的 MD5 对应数据库压缩附件，SHA-256 对应原始字节 |
| [历史覆盖](results/historical-fields.csv)、[留存纠正](results/dry-run.csv)、[迁移](results/migration.csv)、[暂缓](results/hold.csv) | 分开处理已发生的覆盖、恢复历史定义、口径统一和身份/附件异常 |
| [完整案例输入](witness/inputs/)、[事务序列](witness/transaction.json) | 两个留存点的聚合、请求、服务器 CSV 与 JSON，以及历史 App 事务的本地执行结果 |
| [面板](frontier/panels.csv)、[投影](frontier/projections.jsonl.gz)、[变化](frontier/changes.csv) | 三种时间范围、两种分位数、两种显示选项下的图表对照 |
| [全部证据的 SHA-256](SHA256SUMS)、[验证脚本](verify.sh) | 冻结结果的完整性校验与复现入口 |

`sources/` 存放 ZIP 成员定位、原始汇总投影、独立计算和附件哈希，`receipts/` 存放生产日志摘行、维护分片投影与历史提交定位。其余大文件保留可定位的下载源及其测量结果，两例留存原件可完全离线重放。来源签名规则沿用前案，在本次新取的原件上重验。`scan/audit.py` 仅读取证据生成文件。`bash witness/run.sh /tmp/transactions.json` 可单独启动一次临时数据库重放。

