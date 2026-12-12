"""Read the original SGLang worker log and reproduce the second-resolution batch ledger."""
import argparse
import base64
from collections import Counter, defaultdict
from datetime import datetime, timezone
import hashlib
import io
import json
from pathlib import Path
import re
import tarfile
import urllib.request
import zipfile
from inputs import CASE

PREFILL=re.compile(r'^\[([\d :-]{19}) TP0\] Prefill batch, #new-seq: \d+, #new-token: (\d+), #cached-token: (\d+)')
def run(directory, out, refresh, ledger):
    manifest=json.loads((CASE/"evidence/server-log-artifacts.json").read_text())
    recomputed=json.loads(ledger.read_text())
    results={}
    for point,info in manifest.items():
        f=CASE/"inputs"/(point+"-logs.zip")
        if not refresh and not f.is_file():
            raise FileNotFoundError(f"Missing {f}. Restore the Release or explicitly use --refetch.")
        if refresh:
            with urllib.request.urlopen(info["url"],timeout=180) as response: data=response.read()
        else:data=f.read_bytes()
        assert len(data)==info["size"] and base64.b64encode(hashlib.md5(data).digest()).decode()==info["md5Hash"]
        if refresh: f.write_bytes(data)
        with zipfile.ZipFile(io.BytesIO(data)) as zip_:
            def member(name):return zip_.read(next(n for n in zip_.namelist() if n.endswith(name)))
            assert member("/benchmark.log")== (directory/point/"benchmark.log").read_bytes()
            job=json.loads(member("srt-single-node-submission.json"))["slurm_job_id"]
            slurm=member("srt-slurm-sha.txt").decode().strip()
            kept={}
            with tarfile.open(fileobj=io.BytesIO(member("logs.tar.gz")),mode="r|gz") as tar:
                for a in tar:
                    if a.isfile() and (a.name.endswith("_agg_w0.out") or "clock_sync" in a.name or a.name=="./config.yaml"):
                        kept[a.name]=tar.extractfile(a).read()
        host=next(k for k in kept if k.endswith("_agg_w0.out"))
        r=recomputed[point]
        b={k:t//10**9 for k,t in r["ranges"]["profiling"].items()}
        w=r["ranges"]["warmup"]["start_ns"]//10**9
        tally=defaultdict(Counter); lifecycle=[]; boundary=[]; completed=0
        for lineno,line in enumerate(kept[host].decode().splitlines(),1):
            if re.search(r'INFO:\s+(Started server process|Uvicorn running|Received SIGTERM|Stopping parent process)',line):
                lifecycle.append(dict(line=lineno,text=line))
            m=PREFILL.match(line)
            if m is None:continue
            completed+=1
            t=int(datetime.fromisoformat(m[1]).replace(tzinfo=timezone.utc).timestamp())
            if t<w:zone="before_warmup"
            elif t==w:zone="warmup_start_second"
            elif t<b["start_ns"]:zone="warmup_interior"
            elif t==b["start_ns"]:zone="profiling_start_second"
            elif t<b["end_ns"]:zone="profiling_interior"
            else:zone="end_second_or_later"
            tally[zone].update(batches=1,new_tokens=int(m[2]),cached_tokens=int(m[3]))
            if zone=="profiling_start_second":boundary.append(dict(line=lineno,text=m[0]))
        assert completed==len([s for s in kept[host].splitlines() if b'TP0] Prefill batch,' in s])
        assert tally["profiling_interior"]["cached_tokens"]==r["requests"]["profiling"]["observed_hits"]
        assert (sum(tally[k]["cached_tokens"] for k in ("warmup_start_second","warmup_interior","profiling_start_second"))
                ==r["requests"]["warmup"]["observed_hits"])
        events_in_window=[e for e in lifecycle if w <= int(datetime.fromisoformat(e["text"][1:20]).replace(tzinfo=timezone.utc).timestamp()) <= b["end_ns"]]
        results[point]=dict(slurm_job_id=job,slurm_revision=slurm,worker=host,source_sha256=hashlib.sha256(data).hexdigest(),
                            worker_sha256=hashlib.sha256(kept[host]).hexdigest(),ntp=kept[next(k for k in kept if "clock_sync" in k)].decode().strip(),
                            config_lines=[l.strip() for l in kept["./config.yaml"].decode().splitlines() if any(k in l for k in ("enable-cache-report:","enable-metrics:","tokenizer-worker-num:"))],
                            tally=tally,boundary=boundary,lifecycle=lifecycle,start_or_stop_events_in_window=events_in_window)
    out.write_text(json.dumps(results,indent=2)+"\n")

if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("input",type=Path);p.add_argument("out",type=Path);p.add_argument("--refetch",action="store_true")
    p.add_argument("--ledger", type=Path, default=CASE/"evidence/recomputed.json", help="Independent request/counter reconstruction")
    a=p.parse_args();run(a.input,a.out,a.refetch,a.ledger)
