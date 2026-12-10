"""Selective public ZIP member acquisition via GCS generations and GitHub Actions redirects."""
import argparse, collections, concurrent.futures, gzip, hashlib, io, json, os, struct, sys, threading, time, zipfile, zlib
from pathlib import Path
import requests
HERE=Path(__file__).resolve().parent
ROOT=HERE.parent
H=ROOT.parent/'agentx-validity-history'
sys.path.insert(0,str(H/'acquisition'))
import github as gh

def lines(p):
    if not p.exists(): return []
    with (gzip.open if p.suffix=='.gz' else open)(p,'rt') as f:
        return list(map(json.loads,f))

def enc(v):return json.dumps(v,separators=(',',':'),ensure_ascii=False).encode()
def sha(b):return hashlib.sha256(b).hexdigest()
def catalog():
    cat={}
    for f in sorted((H/'acquisition/runs').glob('*.gz'))+sorted(HERE.glob('*run*.json.gz')):
        for r in json.load(gzip.open(f)):
            cat[r['id']]=dict(artifact_id=r['id'],artifact_name=r['name'],run_id=r['workflow_run']['id'],
                              source='github',size=r['size_in_bytes'],url=r['archive_download_url'],digest=r.get('digest'))
    for f in ('backup/artifacts.jsonl.gz','supplemental/gcs.jsonl.gz'):
        for r in lines(H/f):cat[r['artifact_id']]=r
    return cat

_tls=threading.local()
auth=None
def get(url,headers):
    if not hasattr(_tls,'client'):_tls.client=requests.Session()
    for i in range(3):
        try:
            r=_tls.client.get(url,headers=headers,timeout=(12,60),allow_redirects=False)
            if r.status_code<400:return r
            if r.status_code in (404,410,403,401):break
            err="http_"+str(r.status_code)
        except requests.RequestException as e:
            err=type(e).__name__
        time.sleep(.35*(i+1))
    else:raise ValueError(err)
    raise ValueError('http_'+str(r.status_code))

def direct(a):
    global auth
    if a['source']=='gcs':return a['url']
    if auth is None:auth=gh.headers()
    url='https://api.github.com/repos/SemiAnalysisAI/InferenceX/actions/artifacts/'+str(int(a['artifact_id']))+'/zip'
    res=get(url,auth)
    assert res.status_code==302 and res.headers['Location'].startswith('https://')
    return res.headers['Location']

def span(url,size,start,n):
    n=min(n,size-start)
    r=get(url,{'Range':f'bytes={start}-{start+n-1}','Accept-Encoding':'identity'})
    assert r.status_code==206 and r.headers.get('Content-Range')==f'bytes {start}-{start+n-1}/{size}' and len(r.content)==n
    return r.content

def directory(url,size):
    n=min(4096,size)
    while True:
        body=span(url,size,size-n,n)
        try:
            z=zipfile.ZipFile(io.BytesIO(body))
            return {i.filename:[size-n+i.header_offset,i.compress_size,i.file_size,i.CRC,i.compress_type] for i in z.infolist()}
        except (zipfile.BadZipFile,OSError):
            if n>=size or n>=2**22:raise
            n=min(size,n*4)

def member(url,size,name,meta,compressed=False):
    start,n,length,crc,mode=meta
    payload=span(url,size,start,30+len(name.encode())+64+n)
    assert payload[:4]==b'PK\x03\x04'
    l,x=struct.unpack_from('<HH',payload,26)
    off=30+l+x
    assert payload[30:30+l].decode()==name
    if off+n>len(payload):payload+=span(url,size,start+len(payload),off+n-len(payload))
    z=payload[off:off+n]
    b=zlib.decompress(z,-15) if mode==8 else z
    assert len(b)==length and zlib.crc32(b)==crc
    if compressed and mode==8:
        return bytes.fromhex('1f8b0800000000000003')+z+struct.pack('<II',crc,length%2**32)
    return gzip.compress(b,mtime=0) if compressed else b

def inspect(a):
    id=a['artifact_id']
    size=a['size']
    url=direct(a)
    if a['artifact_name'].startswith('bmk_'):
        body=span(url,size,0,size)
        with zipfile.ZipFile(io.BytesIO(body)) as z:
            name,=[f for f in z.namelist() if f.endswith('.json')]
            b=z.read(name)
        return dict(id=id,zip_sha=sha(body),name=name,sha=sha(b),agg=json.loads(b))
    files=directory(url,size)
    names=('server_metrics_export.csv','profile_export.jsonl','server_metrics_export.json','profile_export_aiperf.json')
    result=dict(id=id,members={k:v for k,v in files.items() if k.split('/')[-1] in names})
    for name,v in result['members'].items():
        if name.endswith('/server_metrics_export.csv'):
            b=member(url,size,name,v)
            result.update(csv_sha=sha(b),csv=b.decode('utf8'))
        if a['run_id']==47467230529 and name.endswith('profile_export_aiperf.json'):
            b=member(url,size,name,v)
            result.update(summary=json.loads(b),summary_sha=sha(b))
    return result

def collect(out,jobs,func,workers):
    batch=[]
    counts=collections.Counter()
    def do(j):
        try:return func(j)
        except Exception as e:return dict(id=j['artifact_id'],error=str(e) if type(e)==ValueError and str(e).startswith('http_') else type(e).__name__)
    def flush():
        if batch:
            with out.open('ab') as f:f.write(gzip.compress(b''.join(enc(x)+b'\n' for x in batch),compresslevel=2,mtime=0))
            batch.clear()
    print('queued',len(jobs),flush=True)
    # bound retained responses
    with concurrent.futures.ThreadPoolExecutor(workers) as pool:
        fs=set(pool.submit(do,j) for j in jobs)
        for i,f in enumerate(concurrent.futures.as_completed(fs),1):
            r=f.result()
            fs.remove(f)
            counts[r.get('error','ok')]+=1
            batch.append(r)
            if i%24==0:flush()
            if i%200==0:print(i,counts,flush=True)
    flush()
    print(counts,flush=True)

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('out',type=Path)
    parser.add_argument('--workers',type=int,default=28)
    args=parser.parse_args()
    wanted={int(x['github_run_id']) for x in lines(H/'matching/points.jsonl.gz') if x.get('artifact_id')}|{47467230529}
    cat=catalog()
    known={r['artifact_id'] for f in ('backup/summaries.jsonl.gz','acquisition/summaries.jsonl.gz') for r in lines(H/f) if r['status']=='ok'}
    jobs=[a for a in cat.values() if a['run_id'] in wanted and (a['artifact_name'].startswith('bmk_agentic_') or
           (a['artifact_name'].startswith('agentic_') and (a['artifact_id'] in known or a['run_id']==47467230529)))]
    done={r['id'] for r in lines(args.out) if not r.get('error')}
    jobs=sorted((a for a in jobs if a['artifact_id'] not in done),key=lambda a:(a['run_id'],a['artifact_id']))
    collect(args.out,jobs,inspect,args.workers)

if __name__=='__main__':main()
