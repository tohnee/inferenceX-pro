"""Fetch specific real profile/server-JSON members for deeper analysis."""
import profiles as p
from members import *
if __name__=='__main__':
    mode,ids,dest=sys.argv[1:4]
    wanted=set(json.load(open(ids)))
    suffix={'server':'server_metrics_export.json','profile':'profile_export.jsonl'}[mode]
    p.out=Path(dest);p.out.mkdir(exist_ok=True,parents=True)
    cat=catalog()
    tasks=[dict(cat[r['id']],member=k,meta=v) for r in lines(HERE/'index.jsonl.gz') if r['id'] in wanted
           for k,v in r.get('members',{}).items() if k.endswith(suffix)]
    with concurrent.futures.ThreadPoolExecutor(9) as pool:
        fs={pool.submit(p.task,r):r for r in sorted(tasks,key=lambda r:r['meta'][1])}
        for f in concurrent.futures.as_completed(fs):
            print(fs[f]['artifact_id'],f.result(),flush=True)
