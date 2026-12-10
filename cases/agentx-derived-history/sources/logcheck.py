"""Second pass for primary logs in tarballs and public sanitized logs."""
from logs import *
import subprocess
sys.path.insert(0,str(ROOT/'scan'))
from order import build,orders
def clean(data):
    return subprocess.check_output(['bun','--no-install',reader],input=data)
def payload(a):
    i=a['raw'];wanted=a['name']
    k=wanted.rsplit('/',1)[-1]
    x=i if wanted.startswith('agentic/') else logid(cat,by,i)
    if not x:return dict(id=a['artifact_id'],files={})
    ref=cat[x]
    url=direct(ref);size=ref['size'];members=directory(url,size)
    hits={}
    def add(n,b,length):
        v=clean(b.replace(b'\x00',b'')).decode('utf8','replace')[:8192].encode()
        hits[n]=[length,sha(v)]
    for n,meta in members.items():
        if n.rsplit('/',1)[-1]==k:add(n,prefix(url,size,n,meta,32768),meta[2])
    if not hits:
        for n,meta in members.items():
            if n.endswith('.tar.gz') and meta[2]<=16*1024**2:
                with tarfile.open(fileobj=io.BytesIO(member(url,size,n,meta)),mode='r|gz') as f:
                    for part in f:
                        if part.isfile() and part.name.rsplit('/',1)[-1]==k:
                            add(part.name,f.extractfile(part).read(20000),part.size)
    return dict(id=a['artifact_id'],files=hits)
if __name__=='__main__':
    t=Path(sys.argv[1]);reader=t/'readapp/packages/db/logread.ts'
    reader.write_text("import {redactText} from './src/etl/log-redaction';process.stdout.write(redactText(await Bun.stdin.text()));")
    pts,cat,idx,by=build()
    pub={r['id']:r for r in lines(HERE/'log-public.jsonl.gz')}
    src=[{r['id']:r.get('files',{}) for r in lines(HERE/('log-'+name+'.jsonl.gz'))} for name in ('source','extra')]
    tasks={}
    for p in pts:
        j=pub.get(p['id'],{});i=p.get('raw');name=j.get('name')
        if not i or not name:continue
        def match(x):
            return any(v[1]==j['sha'] for s in src for h in (x,logid(cat,by,x)) for v in s.get(h,{}).values())
        if any(match(x) for x in p['other']):continue
        # Compare same-concurrency candidates if available, including the primary itself.
        for x in p['other']:
            if x==i or '_conc'+str(p['conc'])+'_' in cat[x]['artifact_name']:
                tasks[x]=dict(artifact_id=x,raw=x,name=name)
    collect(HERE/'log-redacted.jsonl.gz',list(tasks.values()),payload,6)
