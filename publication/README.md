# inferenceX-pro 研究快照

2026-12-13 封包。三份源码和两个子模块按本次冻结提交展开，已叠加 Pro 修复，十个案例保留报告、证据、补丁与复现脚本。案例涉及多个历史版本，目录中的源码快照和实验使用的历史提交分别列在 [sources.json](sources.json) 及各案例报告中。[项目索引](../README.md) · [GitHub Release](https://github.com/tohnee/inferenceX-pro/releases/tag/2026-12-13)

Git 和 ZIP 共同使用 [文件清单](files.jsonl)。清单逐项记录大小、类型、权限、SHA-256 和 Git 收录状态，清单本身由 Git 提交和整包摘要校验。旧版本及其增量清单可在旧提交中查看。[本版报告与复现步骤](sync-2026-12-13/README.md) · [上一版完整包](https://github.com/tohnee/inferenceX-pro/releases/tag/2026-12-10)

## 下载与校验

在 Release 下载 `inferenceX-pro-2026-12-13.zip` 和旁边的 `.sha256` 文件。ZIP 包含所有交付文件，包括原始工件。Git 仓库直接展示代码、文档、补丁及多数证据。案例中达到 1 MiB 的 ZIP 和 GZIP 工件随完整包提供。逐项大小、SHA-256、符号链接及 Git 收录状态见 [文件清单](files.jsonl)。

```bash
shasum -a 256 -c inferenceX-pro-2026-12-13.zip.sha256
unzip -q inferenceX-pro-2026-12-13.zip
cd inferenceX-pro
python3 publication/verify.py
```

在 Git 克隆中运行 `python3 publication/verify.py --checkout` 可核验仓库文件。在解压后的目录中运行 `python3 publication/verify.py --zip ../inferenceX-pro-2026-12-13.zip` 可直接逐项验证 ZIP 的路径、类型、权限及内容。清单不含自身，ZIP 的整体摘要覆盖清单。建议在支持 Unix 符号链接的文件系统上解压。

## 恢复需要历史 Git 对象的复现实验

阅读报告及查看源代码可直接使用解压目录。部分重放脚本会运行 `git archive <历史提交>`。可在项目目录执行下列命令，从公开上游取得提交历史，并将包内的四个本地修复分支一并接入。

```bash
python3 publication/restore-git.py
```

脚本只在对应目录下建立 Git 元数据，保留工作文件及其排列。本地已有五份上游仓库时，可传 `--source-cache /path/to/original/inferenceX-pro`，布局见 [sources.json](sources.json)。[两个增量 Git bundle](git/) 保存本地提交，应用时需要清单中的上游父提交。案例 agentx-ingest-idempotence 原来通过本机绝对路径引用工作树，完整包和 Git 仓库均已将其展开为对应提交的源码目录。各实验的 Python、Bun 和 PostgreSQL 版本及依赖仍以各案例的复现说明为准。

原项目的许可证保留在各自目录。封包清理了本机 Git 管理目录、安装依赖、编译器缓存与 macOS Finder 元数据。

恢复 Git 历史时，主目录的 HEAD 指向所列官方快照，Pro 修复作为工作目录差异保留。缓存需包含清单中的新旧提交。如缺少新提交，可不传缓存参数，由脚本从公开仓库获取历史。请在独立解压目录中运行，避免影响已有开发目录。

## 从 Git 和工件重建完整包

检出本版 Git，保留完整包的解压目录作为输入。Python 3.11 或更高版本可运行下列命令。打包器只收录 Git 索引文件与清单中锁定的 90 个工件，检查 Git 对象与内容一致，拒绝外部链接。输出文件须在仓库之外且尚不存在。不同 zlib 版本可能产生不同的压缩字节，可用逐项摘要复核。

```bash
python3 publication/package.py --inputs /path/to/extracted/inferenceX-pro --out ../rebuild.zip
python3 publication/verify.py --zip ../rebuild.zip
```
