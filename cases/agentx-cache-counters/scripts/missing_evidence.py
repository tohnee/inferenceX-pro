"""Negative control: remove one warmup miss statistic. Preserve every timestamp and request."""
import mmap
from pathlib import Path
import shutil
import sys

for point in ("445708", "445709"):
    d=Path(sys.argv[1])/point
    out=d/"missing-warm-evidence.json"
    shutil.copyfile(d/"server_metrics_export.json",out)
    with out.open("r+b") as fd, mmap.mmap(fd.fileno(),0) as doc:
        w=doc.find(b'\n  "warmup_metrics":')
        k=doc.find(b'\n    "sglang:realtime_tokens":',w)
        stop=doc.find(b'\n    }',k)
        mode=doc.find(b'"mode": "prefill_compute"',k,stop)
        stats=doc.find(b'"stats": {',mode,stop)
        val=doc.find(b'"total":',stats,doc.find(b'"timeslices"',stats,stop))
        assert 0<w<k<mode<stats<val<stop
        doc[val:val+7]=b'"xotal"'
