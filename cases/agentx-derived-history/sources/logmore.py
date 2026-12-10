"""Match the API's 8192 *characters* including UTF-8 logs embedded in agentic/."""
from logs import *
def payload(a):
    url=direct(a);size=a['size'];folder=directory(url,size)
    files={}
    def take(name,b,length):
        chars=b.decode('utf-8','replace').replace('\x00','')[:8192]
        if len(b)>=length or len(chars)>=8192:files[name]=[length,sha(chars.encode())]
    for k,v in folder.items():
        if k.endswith(('.log','.txt','.out','.err')) and any(f==k or f=='agentic/'+k or f.split('/')[-1]==k.split('/')[-1] for f in a['wanted']):
            take(k,prefix(url,size,k,v,32768),v[2])
    return dict(id=a['artifact_id'],files=files)
if __name__=='__main__':
    sys.path.insert(0,str(ROOT/'scan'))
    from model import build
    pts,cat,idx,by=build()
    pub={r['id']:r for r in lines(HERE/'log-public.jsonl.gz')}
    src={r['id']:r for r in lines(HERE/'log-source.jsonl.gz')}
    todo=collections.defaultdict(set)
    for p in pts:
        sig=pub.get(p['id'],{})
        if not sig.get('name') or not p['raw']:continue
        for i in p['other']:
            l=logid(cat,by,i)
            if sig['name'].startswith('agentic/'):todo[i].add(sig['name'])
            elif l and not any(s[1]==sig.get('sha') for s in src.get(l,{}).get('files',{}).values()):todo[l].add(sig['name'])
    out=HERE/'log-extra.jsonl.gz';done={r['id'] for r in lines(out) if 'files' in r}
    jobs=[dict(cat[i],wanted=v) for i,v in todo.items() if i not in done]
    del pts,cat,idx,by
    collect(out,jobs,payload,24)
