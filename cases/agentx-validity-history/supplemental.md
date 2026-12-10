# 辅助服务日志能否补齐原始摘要

[返回总报告](README.md) · [补查统计和邻近运行逐点对照](supplemental/summary.json) · [GCS 辅助包目录](supplemental/gcs.jsonl.gz) · [逐日数量](supplemental/daily-counts.txt)

**【已证实事实】284 个未匹配点中，0 个能在已核查的同源运行找到可下载的 `multinode_server_logs_` 或 `server_logs_` 备份。** 因此没有可针对缺失点下载并展开的同运行 TAR。作为原始佐证的主摘要由独立匹配流程读取，此处只查辅助日志包目录与点身份。工件不可得不能计入“字段缺失”。

| 入口 | 检索范围 | 发现量 |
|---|---|---:|
| [公开 GCS 桶](https://storage.googleapis.com/storage/v1/b/inferencemax-gha-backup/o) | 2026-07-25 至 12-05 共 134 个日期前缀，按天分页枚举 `**/artifacts/{multinode_server_logs_,server_logs_}*.zip`。匹配到对象的日期范围为 07-26 至 11-11 | 8,383 个 ZIP，642 个运行 |
| [GitHub 公开仓](https://github.com/SemiAnalysisAI/InferenceX/actions) | 从 613 个来源运行的[存档清单](acquisition/runs/)中选取同前缀未过期项 | 6,682 个 ZIP |
| 两边合并 | 按 GitHub artifact ID 去重，再与[未匹配点](matching/unavailable.jsonl.gz)的来源运行 ID 对齐 | 9,775 个不同 ZIP，未匹配点无同运行候选 |

**最易误配的 13 个点。** [来源运行 32180077157](https://github.com/SemiAnalysisAI/InferenceX/actions/runs/32180077157) 的 GitHub 工件列表为空，GCS 主摘要与辅助日志目录没有同运行记录。这 13 个公开点的两个配方指纹前 16 位在主工件目录中也出现在 [运行 32424103771](https://github.com/SemiAnalysisAI/InferenceX/actions/runs/32424103771)。后者也有 13 个 Kimi K3 GB200 点，日期晚两天。8 对点的完整配方指纹与并发相同，但全部 8 对的 P90 TTFT 不同，另外 5 个点没有同指纹同并发的配对。例如 #440101 的 P90 TTFT 为 88.26077 s，另一运行的 #440180 为 94.54635 s。第二次运行的布尔值不能用于填补第一次运行。GitHub 运行结论也不能还原 `metadata.submission_valid`。

**边界。** 其余 271 点的来源仓缺失、为其他仓或属于负号快照，未能从上述两处公开目录追到同源工件。此结论仅说明查询时的公开可获取性。无法判断历史存在但已到期、未公开或从未上传的情况。若日后拿到补充归档，应先校验原运行、尝试及统计指纹，再读取原字段。

```bash
# 在案例目录重算，纯 Python 3.9+ 标准库
python3 supplemental/verify.py | diff -u supplemental/summary.json -

# 重新拉取 GCS 目录另存，需 requests
out=$(mktemp -d)
python3 supplemental/list_logs.py --start 2026-07-25 --end 2026-12-05 --out "$out/catalog" > "$out/daily-counts.txt"
python3 backup/catalog.py "$out/catalog" "$out/gcs.jsonl.gz"
```
