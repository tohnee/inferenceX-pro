"""GET the public benchmark cohort and view for each counterfactual panel."""
import sys,json,datetime
from pathlib import Path
from urllib.parse import urlencode
F=Path(__file__).resolve().parent
sys.path.insert(0,str(F.parent/'scan'))
from order import *
from timeline import BASE
def pull(a):
    path=a['artifact_id']
    r=m.get(BASE+path,{})
    if r.status_code==307:r=m.get(r.headers['Location'],{})
    raw=r.content
    if raw[:2]==b'\x1f\x8b':raw=gzip.decompress(raw)
    data=json.loads(raw)
    if isinstance(data,list):body=[p for p in data if p.get('benchmark_type')=='agentic_traces']
    else:
        def slim(x):
            return {k:x[k] for k in ('id','x','y','frontier','bestPerSku')}
        body=dict(x=data['xAxis']['field'],rows=[slim(x) for s in data['series'] for x in s['points']])
    return dict(id=path,utc=datetime.datetime.now(datetime.timezone.utc).isoformat(),sha=sha(raw),body=body)
if __name__=='__main__':
    pts,cat,idx,by=build()
    o=orders(pts,cat,idx)
    panels={}
    targets=set()
    for p in pts:
        if not o.get(p['id'],{}).get('ordered') and not 438848<=int(p['id'])<=438861 and p['id'] not in ('442141','442150'):continue
        targets.add(p['id'])
        for tag,scope in [('run',dict(runId=p['run'])),('day',dict(date=p['date'])),('latest',{})]:
            params=dict(model=p['model'],**scope)
            source='benchmarks?'+urlencode(params)+('&exactRun=true' if tag=='run' else '')
            for pct in ('p75','p90'):
                for best in (False,True):
                    b=str(best).lower()
                    v=dict(**params,gpus=p['hardware'],precisions=p['precision'],scenario='agentic-traces',
                           metric='y_tpPerGpu',xmode='interactivity',percentile=pct,best=b,optimal=b)
                    key='views/inference?'+urlencode(v)
                    s=panels.setdefault(key,dict(source=source,tag=tag,opts=v,targets=[]))
                    s['targets'].append(p['id'])
    print(len(panels),len(targets),flush=True)
    (F/'panels.json').write_text(json.dumps(panels,ensure_ascii=False,indent=1))
    tasks=set(panels).union(s['source'] for s in panels.values())
    out=F/'http.jsonl.gz';done={r['id'] for r in lines(out) if 'body' in r}
    m.collect(out,[dict(artifact_id=k) for k in sorted(tasks-done)],pull,10)
