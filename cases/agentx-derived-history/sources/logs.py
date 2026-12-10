"""Primary log identity via a fixed prefix read at both ends (API and ZIP)."""
from members import *
from heads import prefix
from timeline import BASE
import tarfile
LIMIT=8192
def probe(a):
    id=a['artifact_id']
    r=get(f'{BASE}server-log?id={id}&offset=0&limit={LIMIT}',{})
    if r.status_code==307:r=get(r.headers['Location'],{})
    b=r.content
    if b[:2]==b'\x1f\x8b':b=gzip.decompress(b)
    obj=json.loads(b)
    data=obj['serverLog'].encode()
    return dict(id=id,name=obj.get('fileName'),size=len(data),sha=sha(data),complete=obj.get('nextOffset')==None)

def local(a):
    url=direct(a);size=a['size']
    names=directory(url,size)
    files={}
    def match(k):
        return k.lower().endswith(('server.log','benchmark.log')) or k in a.get('wanted',[])
    def store(k,data,length):
        if len(data)>=min(length,LIMIT):files[k]=[length,sha(data[:LIMIT])]
    for k,meta in names.items():
        if match(k):store(k,prefix(url,size,k,meta),meta[2])
    if not files:
        for k,meta in names.items():
            if k.endswith('.tar.gz'):
                pack=prefix(url,size,k,meta,65536)
                try:
                    with tarfile.open(fileobj=io.BytesIO(pack),mode='r|gz') as tar:
                        for f in tar:
                            if f.isfile() and match(f.name):
                                store(f.name,tar.extractfile(f).read(LIMIT),f.size)
                except (OSError,EOFError,tarfile.TarError):pass
    return dict(id=a['artifact_id'],files=files)
def logid(cat,by,raw):
    a=cat[raw]
    for pre in ('server_logs_','multinode_server_logs_'):
        id=by.get((a['run_id'],pre+a['artifact_name'][8:]))
        if id:return id
if __name__=='__main__':
    mode=sys.argv[1];out=Path(sys.argv[2])
    done={j['id'] for j in lines(out) if not j.get('error') or j.get('error')=='http_404'}
    if mode=='public':
        collect(out,[dict(artifact_id=p['id']) for p in lines(ROOT/'population/points.jsonl') if p['id'] not in done],probe,12)
    else:
        cat=catalog()
        by={(a['run_id'],a['artifact_name']):id for id,a in cat.items()}
        ids={logid(cat,by,r['id']) for r in lines(HERE/'index.jsonl.gz') if 'members' in r}
        tasks=sorted((cat[id] for id in ids if id and id not in done),key=lambda a:(a['source']!='gcs',a['artifact_id']))
        collect(out,tasks,local,23)
