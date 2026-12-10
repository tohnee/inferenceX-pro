"""Retain the per-ID public postflight checksum records from maintenance artifacts."""
from pathlib import Path
import sys,subprocess,gzip,json,hashlib
ROOT=Path(__file__).resolve().parent
RUNS=[45241134760,45275071260,45527722261,46512004127,46673668773]
keep='id trace_id benchmark_hash profile_hash server_hash timeline_format timeline_hash chart_version stats_version timeline_version timeline_requests'.split()
if __name__=='__main__':
 work=Path(sys.argv[1])
 index=[]; all={}
 for rid in RUNS:
    p=work/('integrity' if rid==RUNS[0] else f'integrity-{rid}')
    if not p.exists():
        subprocess.run(['gh','run','download',str(rid),'-R','SemiAnalysisAI/InferenceX-app','-p','agentx-integrity-*','-D',p],check=True)
    files=sorted(p.rglob('*.json'))
    assert len(files)==16,(rid,len(files))
    rows={}
    for f in files:
        b=f.read_bytes()
        shard=json.loads(b)
        index.append(dict(run=rid,file=str(f.relative_to(p)),sha=hashlib.sha256(b).hexdigest(),rows=len(shard['rows'])))
        for r in shard['rows']:
            id=r['id']
            assert id not in rows
            rows[id]={k:r[k] for k in keep if k in r}
    for id,r in rows.items():
        prev=all.setdefault(id,[])
        if prev and prev[-1]['row']==r:prev[-1]['runs'].append(rid)
        else:prev.append(dict(row=r,runs=[rid]))
 with gzip.open(ROOT/'integrity.jsonl.gz','wt') as out:
    for k,v in sorted(all.items()):out.write(json.dumps(dict(id=k,states=v),separators=(',',':'))+'\n')
 (ROOT/'shards.json').write_text(json.dumps(index,indent=1)+'\n')
