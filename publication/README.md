# inferenceX-pro 研究快照

2026-12-10 封包。三份源码和两个子模块按研究时的提交展开，十个案例保留报告、证据、补丁与复现脚本。案例涉及多个历史版本，目录中的源码快照和实验使用的历史提交分别列在 [sources.json](sources.json) 及各案例报告中。[项目索引](../README.md) · [GitHub Release](https://github.com/tohnee/inferenceX-pro/releases/tag/2026-12-10)

修复分支与原始封包分开校验。此分支的 `--checkout` 会核验 2026-12-10 的清单散列，再逐项应用 [修复文件清单](checkout-delta.jsonl)。每项保留原散列和新散列，新增文件的原散列为 null。两份清单均不列出自身。清单用于比对文件内容，真实性依赖你信任的 Git 版本。直接校验 ZIP 或完整解压目录时仍只使用原清单。变更范围与升级顺序见[修复说明](../AGENTX_FIXES.md)。

## 下载与校验

在 Release 下载 `inferenceX-pro-2026-12-10.zip` 和旁边的 `.sha256` 文件。ZIP 包含所有交付文件，包括原始工件。Git 仓库直接展示代码、文档、补丁及多数证据。案例中达到 1 MiB 的 ZIP 和 GZIP 工件随完整包提供。逐项大小、SHA-256、符号链接及 Git 收录状态见 [文件清单](files.jsonl)。

```bash
shasum -a 256 -c inferenceX-pro-2026-12-10.zip.sha256
unzip -q inferenceX-pro-2026-12-10.zip
cd inferenceX-pro
python3 publication/verify.py
```

在 Git 克隆中运行 `python3 publication/verify.py --checkout` 可核验仓库文件。在解压后的目录中运行 `python3 publication/verify.py --zip ../inferenceX-pro-2026-12-10.zip` 可直接逐项验证 ZIP 的路径、类型、权限及内容。清单不含自身，ZIP 的整体摘要覆盖清单。建议在支持 Unix 符号链接的文件系统上解压。

## 恢复需要历史 Git 对象的复现实验

阅读报告及查看源代码可直接使用解压目录。部分重放脚本会运行 `git archive <历史提交>`。可在项目目录执行下列命令，从公开上游取得提交历史，并将包内的四个本地修复分支一并接入。

```bash
python3 publication/restore-git.py
```

脚本只在对应目录下建立 Git 元数据，保留工作文件及其排列。本地已有五份上游仓库时，可传 `--source-cache /path/to/original/inferenceX-pro`，布局见 [sources.json](sources.json)。[两个增量 Git bundle](git/) 保存本地提交，应用时需要清单中的上游父提交。案例 agentx-ingest-idempotence 原来通过本机绝对路径引用工作树，完整包和 Git 仓库均已将其展开为对应提交的源码目录。各实验的 Python、Bun 和 PostgreSQL 版本及依赖仍以各案例的复现说明为准。

原项目的许可证保留在各自目录。封包清理了本机 Git 管理目录、安装依赖、编译器缓存与 macOS Finder 元数据。
