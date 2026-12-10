"""Archive exact-run benchmark metrics. Retain decoded-body hash plus the fields used."""
from members import *
from timeline import BASE
import re
def fetch(a):
    url=BASE+'benchmarks?model='+a['model']+'&runId='+a['run']+'&exactRun=true'
    res=get(url,{})
    if res.status_code==307:res=get(res.headers['location'],{})
    b=res.content
    if b[:2]==b'\x1f\x8b':b=gzip.decompress(b)
    return dict(id=a['artifact_id'],url=url,sha=sha(b),rows={str(p['id']):p['metrics'] for p in json.loads(b) if p.get('benchmark_type')=='agentic_traces'})
if __name__=='__main__':
    runs={str(r['workflow_run_id']):str(r['github_run_id']) for r in lines(ROOT/'population/runs.jsonl')}
    keys={(runs[str(p['workflow_run_id'])],p['model']) for p in lines(ROOT/'population/points.jsonl') if runs[str(p['workflow_run_id'])].isdigit()}
    out=Path(sys.argv[1])
    done={r['id'] for r in lines(out) if 'rows' in r}
    collect(out,[dict(artifact_id=r+'/'+k,run=r,model=k) for r,k in sorted(keys) if r+'/'+k not in done],fetch,9)
