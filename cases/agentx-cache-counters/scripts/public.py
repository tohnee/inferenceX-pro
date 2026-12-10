"""Read-only public HTTP captures. Keep point metadata and actual Pareto coordinates."""
import argparse
import concurrent.futures
import datetime
import gzip
import hashlib
import json
from pathlib import Path
import urllib.request
from inputs import MANIFEST

BASE="https://inferencex.semianalysis.com/api/v1/"
QUERY="model=qwen3.5&runId=38580932618"

def get(path):
    with urllib.request.urlopen(BASE+path, timeout=80) as response:
        body=response.read()
        if body[:2]==b'\x1f\x8b': body=gzip.decompress(body)
        return body,dict(url=response.url,status=response.status,
                         retrieved_utc=datetime.datetime.now(datetime.timezone.utc).isoformat(),
                         sha256=hashlib.sha256(body).hexdigest())

def run(out):
    tasks={"benchmarks":"benchmarks?"+QUERY+"&exactRun=true"}
    for i in MANIFEST: tasks[i]="trace-server-metrics?id="+i
    for pct in ("p75","p90"):
        for metric in ("y_tpPerGpu","y_tokenRevenuePerGpuHour"):
            for best in ("false","true"):
                k="-".join((pct,metric,"front" if best=="true" else "all"))
                tasks[k]="views/inference?"+QUERY+"&gpus=b200&precisions=fp8&scenario=agentic-traces&xmode=interactivity&priceSource=normalized&metric="+metric+"&percentile="+pct+"&best="+best+"&optimal="+best
    out.mkdir(exist_ok=True,parents=True)
    sources,panels,meta={}, {}, {}
    with concurrent.futures.ThreadPoolExecutor(4) as pool:
        for k,result in {k:pool.submit(get,p) for k,p in tasks.items()}.items():
            body,info=result.result();data=json.loads(body);sources[k]=info
            if k=="benchmarks": (out/"public-benchmarks.json.gz").write_bytes(gzip.compress(body,mtime=0))
            elif k in MANIFEST: meta[k]=data["meta"]
            else:
                panels[k]=sorted([{a:(int(p[a]) if a=="id" else p[a]) for a in ("id","x","y","frontier","bestPerSku")}
                                 for s in data["series"] for p in s["points"]],key=lambda p:p["id"])
    (out/"public-views.json").write_text(json.dumps(dict(sources=sources,point_meta=meta,panels=panels),indent=2)+"\n")

if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("out",type=Path);run(parser.parse_args().out)
