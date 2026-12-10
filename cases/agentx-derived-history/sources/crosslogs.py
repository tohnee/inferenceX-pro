from logs import *
sys.path.insert(0,str(ROOT/'scan'))
from model import build
def download(a):
    id=a['artifact_id']
    name=a['name']
    r=get(f'{BASE}server-log?id={id}&download=1',{})
    if r.status_code==307:r=get(r.headers['location'],{})
    payload=r.content
    if payload[:2]==b'\x1f\x8b':payload=gzip.decompress(payload)
    if payload.startswith(b'{"fileName"'):payload=json.loads(payload)['serverLog'].encode()
    check={}
    for i in a['candidates']:
        artifact=i if name.startswith('agentic/') else logid(cat,by,i)
        if not artifact:continue
        ref=cat[artifact]
        u=direct(ref);size=ref['size'];keys=directory(u,size)
        k=name[8:] if name.startswith('agentic/') else name
        if k not in keys:continue
        if keys[k][2]>80_000_000:continue
        text=member(u,size,k,keys[k])
        check[i]=dict(artifact=artifact,name=k,sha=sha(text),size=len(text))
    return dict(id=id,size=len(payload),sha=sha(payload),copies=check)
if __name__=='__main__':
    pts,cat,idx,by=build()
    pub={r['id']:r for r in lines(HERE/'log-public.jsonl.gz')}
    bind={r['id']:r for r in lines(HERE/'bound.jsonl.gz')}
    queue=[]
    old={r['id']:r for r in lines(HERE/'log-full.jsonl.gz')}
    for p in pts:
        i=p['raw'];id=p['id'];log=pub.get(id,{});xs=list(map(int,bind.get(id,{}).get('matches',{})))
        if id in old and (id!='444916' or '11005360460' in old[id].get('copies',{})):continue
        if id=='444916':xs.append(11005360460)
        if i and log.get('name') and (xs and i not in xs or id in ('445708','445709','438848')):
            queue.append(dict(artifact_id=id,candidates=list(set([i]+xs)),name=log['name']))
    collect(HERE/'log-full.jsonl.gz',queue,download,5)
