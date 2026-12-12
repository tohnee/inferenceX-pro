"""Extract exact lines and integrity rows from read-only GitHub Actions downloads."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import zipfile
from inputs import CASE, MANIFEST

INGEST=("39651139355","39651212140")
INTEGRITY="46673668773"
APP="SemiAnalysisAI/InferenceX-app"
def run(work,out,wire,refetch=False):
    logs=work/"receipts";logs.mkdir(parents=True,exist_ok=True)
    hashes=json.loads(wire.read_text()); entries={}; archive_hashes={}
    for job in INGEST:
        f=logs/(job+".zip")
        if not f.exists():
            if not refetch:
                raise FileNotFoundError(f"Missing {f}. Restore the Release or explicitly use --refetch.")
            with f.open("wb") as dst:
                subprocess.run(["gh","api",f"repos/{APP}/actions/runs/{job}/logs"],stdout=dst,check=True)
        archive_hashes[job]=hashlib.sha256(f.read_bytes()).hexdigest()
        with zipfile.ZipFile(f) as z:
            name="0_Ingest benchmark results.txt"
            lines=z.read(name).decode("utf-8-sig").splitlines()
        for point,refs in MANIFEST.items():
            # Select the aggregate log block whose filename matches the frozen artifact.
            fingerprint=refs["aggregate"]["artifact_name"]
            indexes=[n for n,l in enumerate(lines) if fingerprint+"/" in l and l.endswith("KiB)")]
            assert len(indexes)==1,(job,point,indexes)
            start=indexes[0]
            # Trace upload workers run concurrently. A shared log index range is insufficient.
            matchkey=fingerprint.removeprefix("bmk_agentic_")
            related=[]
            for n,l in enumerate(lines):
                if n==start or (start<n<start+8 and "benchmark rows:" in l):
                    related.append([n+1,l])
                elif matchkey in l and any(t in l for t in ("linking trace_replay_id=", "linked benchmark rows", "updated cache-hit", "already linked", "already have", "no unlinked", "found 0 unlinked", "skipping")):
                    related.append([n+1,l])
                elif f'"benchmarkResultId": {point},' in l:
                    related.append([n+1,l])
            marker="updated cache-hit" if job==INGEST[0] else "found 0 unlinked"
            assert any(marker in text for _,text in related), (point, job, marker)
            entries.setdefault(point,{"receipts":{}})["receipts"][job]={"member":name,"lines":related}
    pf=work/"postflight"
    if not list(pf.rglob("*.json")):
        if not refetch:
            raise FileNotFoundError(f"Missing {pf}. Restore the Release or explicitly use --refetch.")
        subprocess.run(["gh","run","download",INTEGRITY,"-R",APP,"-p","agentx-integrity-*","-D",str(pf)],check=True)
    for f in pf.rglob("*.json"):
        raw=f.read_bytes()
        for r in json.loads(raw)["rows"]:
            i=str(r["id"])
            if i not in entries:continue
            for k,v in hashes[i].items():assert r[k]==v,(i,k,r[k],v)
            entries[i]["postflight"]={"run":INTEGRITY,"member":str(f.relative_to(pf)),
                                      "member_sha256":hashlib.sha256(raw).hexdigest(),"row":r}
    assert all("postflight" in v for v in entries.values()) and len(entries)==4
    data={"ingest_log_zip_sha256":archive_hashes,"points":entries,
          "run_urls":{i:f"https://github.com/{APP}/actions/runs/{i}" for i in (*INGEST,INTEGRITY)}}
    out.write_text(json.dumps(data,indent=2,ensure_ascii=False)+"\n")

if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("work",type=Path);p.add_argument("wire",type=Path);p.add_argument("out",type=Path)
    p.add_argument("--refetch",action="store_true")
    a=p.parse_args();run(a.work,a.out,a.wire,a.refetch)
