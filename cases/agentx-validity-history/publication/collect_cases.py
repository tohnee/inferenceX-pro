"""Re-download representative public evidence with digest checks and selected job logs. No write API."""
from pathlib import Path
import gzip,json,subprocess,base64,hashlib,requests,sys,zipfile,re
from concurrent.futures import ThreadPoolExecutor
here=Path(__file__).resolve().parent
catalog={r['artifact_id']:r for r in (json.loads(s) for s in gzip.open(here.parent/'backup/artifacts.jsonl.gz','rt'))}
population={int(r['id']):r for r in (json.loads(s) for s in (here.parent/'population/points.jsonl').open())}
cases=[(439242,8983565236,8983562945,31141585420,31232842323,31232878647,2448,93040000897,None),
       (445010,11868038479,11868197219,38451594384,38788276037,38788334369,3951,116606047684,11999465519)]
REPO='repos/SemiAnalysisAI/InferenceX'; APP=REPO+'-app'
def gh_raw(path):
    r=subprocess.run(['gh','api',path],capture_output=True)
    if r.returncode:raise ValueError(r.stderr.decode().strip())
    return r.stdout
def gh(path):return json.loads(gh_raw(path))
def select(o,keys):return {k:o[k] for k in keys.split(' ') if k in o}
def write(path,data):path.write_text(json.dumps(data,indent=2,ensure_ascii=False)+'\n')
def download(d,aid):
    a=catalog[aid];target=d/(str(aid)+'.zip')
    if target.exists():buf=target.read_bytes()
    else:
        r=requests.get(a['url'],timeout=180);r.raise_for_status();buf=r.content
    assert len(buf)==a['size'] and base64.b64encode(hashlib.md5(buf).digest()).decode()==a['md5Hash']
    digest=hashlib.sha256(buf).hexdigest()
    try:
        info=gh(f'{REPO}/actions/artifacts/{aid}')
        assert info['digest']=='sha256:'+digest
        a['github']=select(info,'id name size_in_bytes created_at expires_at digest workflow_run')
    except ValueError as e:a['github_error']=str(e)
    target.write_bytes(buf)
    return {**a,'sha256':digest}
def collect(c):
    point,raw,bmk,run,merge,app,prid,job,power=c
    d=here/str(point);d.mkdir(exist_ok=True)
    pr=gh(f'{REPO}/pulls/{prid}')
    docs={'pr':select(pr,'number html_url state merged merged_at merge_commit_sha title')}
    docs['reuse_comments']=[select(c,'id body created_at html_url') for c in gh(f'{REPO}/issues/{prid}/comments?per_page=100') if re.match('^/(stage-results|use|reuse)',c['body'])]
    for key,repo,id in [('source',REPO,run),('merge',REPO,merge),('app',APP,app)]:
        docs[key]=select(gh(f'{repo}/actions/runs/{id}'),'id path event run_attempt conclusion head_sha created_at updated_at html_url display_title')
    docs['app_job']=select(gh(f'{APP}/actions/jobs/{job}'),'id run_id html_url name conclusion')
    try:
        ls=gh_raw(f'{APP}/actions/jobs/{job}/logs').decode().splitlines()
        excerpts=[l for l in ls if '\x1b' not in l and re.search(f'Selected ingest target:|Source run:|Merge run:|Benchmark results:|{point}',l)]
        (d/'app-job.txt').write_text('\n'.join(excerpts)+'\n')
    except ValueError as e:docs['app_job']['log_error']=str(e)
    if power:
        docs['power']=gh(f'{APP}/actions/artifacts/{power}');z=d/'power.zip'
        if not z.is_file():z.write_bytes(gh_raw(f'{APP}/actions/artifacts/{power}/zip'))
        assert 'sha256:'+hashlib.sha256(z.read_bytes()).hexdigest()==docs['power']['digest']
    docs['raw']=download(d,raw);docs['bmk']=download(d,bmk)
    write(d/'point.json',population[point]);write(d/'chain.json',docs)
if __name__=='__main__':
    with ThreadPoolExecutor(max_workers=2) as pool:list(pool.map(collect,cases))
