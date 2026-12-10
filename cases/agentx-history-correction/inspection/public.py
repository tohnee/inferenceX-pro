"""Optional public, GET-only capture to an empty directory. Verification reads frozen files offline."""
import concurrent.futures,datetime,gzip,hashlib,json,subprocess,sys,tempfile
from pathlib import Path
HOST='https://inferencex.semianalysis.com'
TARGETS={'439242':('glm5.2','31141585420'),'439301':('glm5.2','31229823255'),
         **{p:('minimaxm3','31558297538') for p in ('439555','439560','439567')},
         '440062':('glm5.2','31765309673'),'445010':('kimik3','38451594384')}
HERE=Path(__file__).resolve().parent
def urls(p):
    model,run=TARGETS[p]
    path='/api/v1/'
    return [f'{path}benchmarks?model={model}&runId={run}&exactRun=true',
            path+'request-timeline?id='+p,path+'request-chart-data?id='+p]
def sha(b):return hashlib.sha256(b).hexdigest()
def dump(p,r):p.write_text(json.dumps(r,sort_keys=True,indent=2)+'\n')
def retrieve(d):
    d.mkdir()
    def one(path):
        with tempfile.NamedTemporaryFile() as f:
            status=int(subprocess.check_output(['curl','-q','-sS','--compressed','--max-time','40',
                  '--retry','2','-o',f.name,'-w','%{http_code}',HOST+path]))
            data=Path(f.name).read_bytes()
        h=sha(data)
        (d/(h+'.gz')).write_bytes(gzip.compress(data,mtime=0))
        print(status,path,len(data),flush=True)
        return path,dict(url=HOST+path,status=status,bytes=len(data),sha256=h,
                         fetched_utc=datetime.datetime.now(datetime.timezone.utc).isoformat())
    with concurrent.futures.ThreadPoolExecutor(4) as pool:
        result=dict(pool.map(one,sorted({u for p in TARGETS for u in urls(p)})))
    dump(d/'http.json',result)
def compare(root):
    d=HERE/'public'
    manifest=json.loads((d/'http.json').read_bytes())
    local=json.loads((root/'api/before.json').read_bytes())['responses']
    def get(path):
        m=manifest[path]
        raw=gzip.decompress((d/(m['sha256']+'.gz')).read_bytes())
        assert sha(raw)==m['sha256'] and m['status']==200
        h=local[path]['sha256']
        b=gzip.decompress((root/'api/objects'/(h+'.json.gz')).read_bytes())
        assert sha(b)==h and local[path]['status']==200
        # JSON clients represent JS numbers as binary64. Compare at the API precision.
        return [json.loads(x,parse_int=float) for x in (raw,b)]
    out={}
    for p in TARGETS:
        bench,timeline,chart=urls(p)
        a,b=[next(r for r in arr if r['id']==p) for arr in get(bench)]
        t,u=get(timeline)
        c,e=get(chart)
        out[p]=dict(timeline_equal=(t==u),chart_equal=(c==e),public_requests=len(t['requests']),
          local_requests=len(u['requests']),
          top_level_differences=sorted(x for x in a.keys()|b.keys() if a.get(x)!=b.get(x)),
          identical_metrics=(a['metrics']==b['metrics']),
          metric_differences=sorted(x for x in a['metrics'].keys()|b['metrics'].keys() if a['metrics'].get(x)!=b['metrics'].get(x)))
    return out
if __name__=='__main__':
    action=sys.argv[1];root=Path(sys.argv[2])
    if action=='collect':retrieve(root)
    else:
        r=compare(root)
        if action=='record':dump(root/'public-comparison.json',r)
        else:assert json.loads((root/'public-comparison.json').read_bytes())==r
        print(json.dumps(r['445010']))

