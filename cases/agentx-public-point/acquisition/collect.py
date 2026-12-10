"""Collect public evidence into a new directory. Requires gh with normal GitHub Actions read access.
python3 acquisition/collect.py /path/to/new-directory
"""
from pathlib import Path
import json,datetime as dt,hashlib,subprocess,sys,re,urllib.request
R='repos/SemiAnalysisAI/InferenceX'
RUN='47192298516'
COMMIT='1ab14727142865d5b1315fc278fdbed1f7d5dae6'
API='https://inferencex.semianalysis.com/api/v1/benchmarks?model=glm5.3'
IDS=[15774731626,15774796380,15775578673,15776120695,15776205621,15776674279,15776675691,15781777656,15782761887,15783052658]
def write(path,obj):
    path.write_text(json.dumps(obj,indent=2,ensure_ascii=False)+'\n')
def sha(b):return hashlib.sha256(b).hexdigest()
def collect(out,seed=None):
    def download(endpoint,filename):
        if seed:return (seed/filename).read_bytes()
        return subprocess.check_output(['gh','api',R+'/'+endpoint],timeout=150)
    out.mkdir(parents=True,exist_ok=seed is not None)
    ar=out/'archives';ar.mkdir(exist_ok=True)
    paths=[('run','actions/runs/'+RUN+'/attempts/1','run-'+RUN+'.json'),('commit','commits/'+COMMIT,'commit.json'),('artifacts','actions/runs/'+RUN+'/artifacts?per_page=100','art-'+RUN+'.json'),('job','actions/jobs/144562129702','jobs.json')]
    gh={}
    for key,endpoint,f in paths:
        d=json.loads(download(endpoint,f))
        if isinstance(d,list):
            d=next(j for p in d for j in p['jobs'] if j['id']==144562129702) if key=='job' else d[0]
        if key=='commit':d={k:d[k] for k in ('sha','html_url','parents','commit')}
        write(out/('github-'+key+'.json'),d);gh[key]=d
    listing=gh['artifacts']
    assert listing['total_count']==len(listing['artifacts'])
    golden=json.loads(download('actions/artifacts/13016875583','golden-artifact.json')) if not seed else json.loads((out/'golden-artifact.json').read_text())
    write(out/'golden-artifact.json',golden)
    for ident in IDS+[golden['id']]:
        a=next(x for x in [*listing['artifacts'],golden] if x['id']==ident)
        path=ar/(str(ident)+'.zip')
        if not path.exists():
            data=download('actions/artifacts/'+str(ident)+'/zip','')
            assert 'sha256:'+sha(data)==a['digest'];path.write_bytes(data)
        assert 'sha256:'+sha(path.read_bytes())==a['digest']
    body=(seed/'api.json').read_bytes() if seed else urllib.request.urlopen(API,timeout=45).read()
    actual_api=API
    matching=[x for x in json.loads(body) if '/47192298516/attempts/1' in (x.get('run_url') or '')]
    if len(matching)!=10 and not seed:
        actual_api='https://inferencex.semianalysis.com/api/v1/benchmarks?model=GLM-5.3&runId=47192298516&exactRun=true'
        body=urllib.request.urlopen(actual_api,timeout=45).read()
    (out/'benchmarks-response.json').write_bytes(body)
    for name,num in [('point',448824),('contrast-point',448827)]:
        rows=[r for r in json.loads(body) if int(r['id'])==num]
        if not rows:
            raise ValueError('Point no longer visible in current curve. Use archived evidence or exact run query in dashboard/capture_api.py')
        assert len(rows)==1 and RUN in rows[0]['run_url'];write(out/(name+'.json'),rows[0])
    logs=download('actions/jobs/144562129702/logs','joblog')
    pattern=r'Uses: .*benchmark-tmpl|git checkout --progress|HEAD is now at|\+ agentx-harness==|Validated aiperf request error rate|Validated required AIPerf server metrics|Finalizing artifact upload|Artifact .*successfully uploaded'
    picked=[f'L{i}  {line}' for i,line in enumerate(logs.decode().splitlines(),1) if re.search(pattern,line)]
    (out/'job-excerpts.txt').write_text('\n'.join(picked)+'\n')
    import check_peers
    if not seed:
        import concurrent.futures
        with concurrent.futures.ThreadPoolExecutor(3) as pool:write(out/'peer-summaries.json',list(pool.map(check_peers.inspect,check_peers.artifacts(RUN))))
    write(out/'capture.json',dict(snapshot_assembled_utc=dt.datetime.now(dt.timezone.utc).isoformat(),public_api=actual_api,api_sha256=sha(body),job_log_url='https://api.github.com/'+R+'/actions/jobs/144562129702/logs',job_log_sha256=sha(logs),github_api={k:'https://api.github.com/'+R+'/'+e for k,e,_ in paths},archives=IDS+[golden['id']]))
if __name__=='__main__':collect(Path(sys.argv[1]).resolve())
