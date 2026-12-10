"""Collect public action attempts and retain the lines needed to audit writes. Redact by inclusion."""
import argparse,datetime,gzip,io,json,re,sys,zipfile,collections
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'sources'))
import members as m
BASE='https://api.github.com/repos/SemiAnalysisAI/InferenceX-app/actions/'
headers=m.gh.headers()
def call(path):
    r=m.get(BASE+path,headers)
    if r.status_code==302:return m.get(r.headers['Location'],{})
    return r
def runs(workflow,start,end):
    arr=[]
    for page in range(1,11):
        r=call(f'workflows/{workflow}/runs?created={start}..{end}&per_page=100&page={page}').json()
        arr.extend(r['workflow_runs'])
        if len(arr)>=r['total_count']:break
    assert len(arr)==r['total_count']
    return [{k:a[k] for k in ('id','run_attempt','workflow_id','display_title','name','event','created_at','head_sha','conclusion','html_url')} for a in arr]
pattern=re.compile(r'^(?:\s*(?:(?:INGEST_DATABASE_TARGET|DATABASE_TARGET|REQUESTED_DATABASE_TARGET|SOURCE_RUN_ID|INGEST_RUN_ID|INGEST_RUN_ATTEMPT|MERGE_RUN_ID):|\[\d+/\d+\]|benchmark rows:|processing .*bmk|\[\d+\] \d{4}-\d\d-\d\d|trace_replay .+?: (?:checking|found |skipping|no unlinked|already |updat|filled |link|assembled trace_replay_id|finished|total|persist|done|completed|inserted)|finished (?:results_bmk|bmk_agentic)|(?:file|artifact).*bmk_agentic|\s*"(?:benchmarkResultId|artifactId|databaseTarget|inserted|duplicate|sourceRunId)"|.*(?:row\(s\) written|new,.*dup|already linked|server log.*linked|Downloading artifact: (?:agentic_|bmk_agentic_|results_bmk))))',re.I)

def job(a):
    raw=call(f"runs/{a['run']}/attempts/{a['attempt']}/logs").content
    parts={}
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        for n in z.namelist():
            if '/' in n or not n.endswith('.txt'):continue
            keep=[]
            body=z.read(n)
            for ix,line in enumerate(body.decode('utf-8-sig','replace').splitlines(),1):
                t,_,txt=line.partition(' ')
                if pattern.search(txt) and '://' not in txt and len(txt)<1600:
                    keep.append([ix,t,txt.strip()])
            if keep:parts[n]=dict(sha=m.sha(body),lines=keep)
    return dict(id=a['artifact_id'],zip_sha=m.sha(raw),parts=parts)

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('out',type=Path);p.add_argument('--end',default='2026-12-06');a=p.parse_args()
    catalog=[]
    for w in (248194720,306320337,348517519):
        for start,end in (('2026-07-01','2026-09-30'),('2026-10-01',a.end)):
            catalog+=runs(w,start,end)
    a.out.mkdir(exist_ok=True,parents=True)
    with gzip.open(a.out/'runs.gz','wb') as f:f.write(m.enc(catalog))
    f=a.out/'logs.jsonl.gz'
    done={r['id'] for r in m.lines(f) if r.get('error') in (None,'http_410')}
    jobs=[dict(artifact_id=str(r['id'])+'/'+str(k),run=r['id'],attempt=k) for r in catalog if r['workflow_id']!=348517519
          for k in range(1,r['run_attempt']+1) if str(r['id'])+'/'+str(k) not in done]
    m.collect(f,jobs,job,10)
