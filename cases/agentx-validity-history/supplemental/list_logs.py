"""从 GCS 官方公开备份枚举日志 ZIP，参数与 backup/list_gcs.py 相同。"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backup"))
import list_gcs

list_gcs.GLOB = "**/artifacts/{multinode_server_logs_,server_logs_}*.zip"
list_gcs.main()
