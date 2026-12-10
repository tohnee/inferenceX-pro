"""Export the exact set inspected in depth, or request all members instead."""
from members import *
sys.path.insert(0,str(ROOT/'scan'))
from model import build
def plan(full=False):
    obj=dict(profile=sorted(r['id'] for r in lines(HERE/'requests.jsonl.gz')),
             server=[{k:r[k] for k in ('id','point','context','sha')} for r in lines(HERE/'native.jsonl.gz')])
    if full:
        pts,cat,idx,by=build()
        done={r['id'] for r in obj['server']}
        obj['profile']=sorted(r['id'] for r in idx.values() if 'members' in r)
        for p in pts:
            i=p['raw']
            if i not in done and i and any(k.endswith('server_metrics_export.json') for k in idx[i]['members']):
                obj['server'].append(dict(id=i,point=p['id'],sha=None,context={k:p[k] for k in ('framework','hardware','disagg','model')}))
                done.add(i)
    print(json.dumps(obj))
if __name__=='__main__':plan('--full' in sys.argv)
