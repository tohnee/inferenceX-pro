"""Additional counter verification, in increasing compressed-byte order."""
import csv,gzip,json,sys
from pathlib import Path
from native import PIN
from model import *
if __name__=='__main__':
    t=Path(sys.argv[1])
    pts,cat,idx,by=build()
    todo=json.load(open(t/'native.json'))
    present={r['id'] for r in todo}
    options=[]
    for p in pts:
        i=p['raw']
        if not i or i in present:continue
        calc=p['calc']['rates']
        if calc and all(close(p['actual'].get(k),v) for k,v in calc.items()):continue
        for k,v in idx[i]['members'].items():
            if not k.endswith('server_metrics_export.json'):continue
            options.append((v[1],i,dict(id=i,point=p['id'],sha=None,context={k:p[k] for k in ('framework','disagg','hardware','model')})))
    pick=sorted(options)[:int(sys.argv[2]) if len(sys.argv)>2 else None]
    todo.extend(x[2] for x in pick)
    json.dump(todo,open(t/'native.json','w'));json.dump([x[1] for x in pick],open(t/'more.json','w'))
    print(len(pick),sum(x[0] for x in pick)/1e9)
