"""Replay repeated CI ingests on one slot; attribute every committed row transition to ZIP members."""
import argparse,concurrent.futures,functools,gzip,json,os,subprocess,sys,tempfile,threading,zipfile
from pathlib import Path
from urllib.parse import urlsplit
HERE=Path(__file__).resolve().parent
ROOT=HERE.parent
sys.path.insert(0,str(ROOT.parent/'agentx-current-replay/pipeline'))
import replay as r
from replay import W,sha,save,load,encode
CAT=load(r.D/'provenance.json')
IDS=['439242','440062','445010']
# base = default branch prior to validity patch, previous = with validity patch,
# app = version under test. A = original invalid, B = valid replacement.
TESTS={
 'fresh':[('app','batch')],
 'existing-invalid':[('base','A'),('app','B')],
 'existing-invalid-batch':[('base','A'),('app','batch')],
 'late-unknown':[('app','B'),('app','A-metrics')],
 'late-invalid':[('app','B'),('app','A')],
 'repeat':[('app','B'),('app','B')],
 'upgrade-repeat':[('previous','B'),('app','B')],
 'already-mixed':[('previous','B'),('previous','A-metrics'),('app','B')],
 'missing-links':[('app','B'),('app','B')],
 'unknown-to-complete':[('previous','A-metrics'),('app','B')],
 'rollup-only':[('app','B'),('app','rollup')],
}
lock=threading.Lock()
@functools.lru_cache(None)
def catalog(point):
    case=CAT[point]; arts=r.inventory[str(case['run'])]['artifacts']
    by_id={a['id']:a for a in arts}
    data={}
    for role,c in zip(('A','B'),[case['candidates'][0],case['candidates'][-1]]):
        raw,bmk=[c[k]['id'] for k in ('raw','aggregate')]
        log,=[a['id'] for a in arts if a['name']=='server_logs_'+c['raw']['name'][8:]]
        with zipfile.ZipFile(r.original(by_id[raw])) as z:
            ph=sha(z.read('aiperf_artifacts/profile_export.jsonl'))
        with zipfile.ZipFile(r.original(by_id[log])) as z:
            member='results/server.log' if 'results/server.log' in z.namelist() else 'results/benchmark.log'
            lh=sha(z.read(member))
        data[role]=dict(raw=raw,bmk=bmk,log=log,profile_sha256=ph,main_log_sha256=lh,
                        completed=c['completed'],tput=c['tput_per_gpu'],ttft=c['stats']['median_ttft'],
                        valid=c['submission_valid'])
    return data

def inputs(point,which,fixture):
    source=str(CAT[point]['run'])
    merge=r.merge[source]
    if which=='batch':keep=None
    elif which=='rollup':keep={11881350124}
    else:
        c=catalog(point)[which[0]]
        keep={c['bmk']} if which.endswith('-metrics') else {c[k] for k in ('bmk','raw','log')}
    chosen=[]
    for run in (source,merge):
        inv=r.inventory[run]
        save(fixture/(run+'.json'),inv['metadata'])
        arts=[a for a in inv['artifacts'] if run!=source or keep is None or a['id'] in keep]
        (fixture/(run+'.list')).write_bytes(b'\n'.join(map(encode,arts))+b'\n')
        for a in arts:
            (fixture/(str(a['id'])+'.zip')).symlink_to(r.original(a))
            if run==source:chosen.append(a['id'])
    assert keep is None or set(chosen)==keep
    return source,merge,chosen

def run(db,point,which,version,path):
    d=path
    fixture=d/'fixture';fixture.mkdir()
    source,merge,chosen=inputs(point,which,fixture)
    artifacts=d/'artifacts'
    local=os.environ['LOCAL_URL']
    env={**os.environ,'DATABASE_WRITE_URL':local+'/'+db,'DATABASE_SSL':'false','GITHUB_TOKEN':'offline-fixture',
         'FIXTURE':str(fixture),'SOURCE_RUN_ID':source,'MERGE_RUN_ID':merge,'INGEST_RUN_ID':merge,
         'INGEST_RUN_ATTEMPT':str(r.inventory[merge]['metadata']['run_attempt']),'INGEST_REPO':r.REPO,
         'ARTIFACTS_PATH':str(artifacts),'INGEST_ARTIFACTS_PATH':str(artifacts),
         'INGEST_REQUIRE_POWER':'false','INGEST_TRACE_WORKERS':'1','INGEST_DATABASE_TARGET':'production',
         'GPU_SAMPLE_BLOBS':'1','SERVER_LOG_BLOCKS':'1','SERVER_LOG_MAX_FILE_BYTES':'33554432',
         'DATABASE_WRITE_RECEIPT':'writes.json','INGEST_REPORT_OUTPUT':'report.json'}
    codes={}
    for step in ('prepare-ci-artifacts','ingest-ci-run','check-writes'):
        if step=='check-writes':
            cmd=['bash',str(W/version/'.github/scripts/check-database-writes.sh'),'writes.json']
        else:cmd=['bun','--no-install','--preload',str(W/'offline.ts'),str(W/version/'packages/db/src'/(step+'.ts'))]
        p=subprocess.run(cmd,cwd=d,env=env,text=True,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,timeout=200)
        codes[step]=p.returncode
        if p.returncode and (step=='prepare-ci-artifacts' or not (d/'writes.json').exists()):
            raise RuntimeError(p.stdout.replace(local,'$LOCAL')[-1500:])
    assert not (d/'unexpected-fetch.txt').exists()
    receipt=load(d/'writes.json')
    return dict(input=which,implementation=version,zip_ids=chosen,exit_codes=codes,receipt=receipt)

def query(db,s):
    return subprocess.check_output(['psql','-XAtq','-d',db,'-v','ON_ERROR_STOP=1'],input=s.encode()).strip()
def j(db,s):return json.loads(query(db,s))
def classify(row,db,ref,cache):
    if not row:return None
    m=row['metrics'];k=row['profile_gz_sha256'];lh=row['server_log_sha256']
    if k and k not in cache:
        blob=bytes.fromhex(query(db,"select encode(data,'hex') from ixobs.payloads where gz_sha='"+k+"'").decode())
        assert sha(blob)==k
        cache[k]=sha(gzip.decompress(blob))
    ph=cache.get(k)
    def find(field,val):
        return next((key for key,r in ref.items() if val==r[field]),None if val is None else '?')
    metrics=find('tput',m['tput_per_gpu'])
    if metrics!='?':
        assert ref[metrics]['completed']==m['total_requests_completed']
        assert ref[metrics]['ttft']==m['median_ttft']
    t=find('profile_sha256',ph)
    l=find('main_log_sha256',lh)
    assert '?' not in (metrics,t,l), (metrics,t,l,row['conc'])
    return dict(sources=[metrics,t,l],mixed=len(set((metrics,t,l))-{None})>1,
       completed=m['total_requests_completed'],throughput=m['tput_per_gpu'],metrics_sha256=sha(encode(m)),
       profile_sha256=ph,main_log_sha256=lh,point_id=row['id'],trace_id=row['trace_replay_id'],log_id=row['server_log_id'])

def migrate(db):
    subprocess.run(['bun','--no-install',str(W/'app/packages/db/src/migrate.ts'),'--yes','--no-ssl'],
         env={**os.environ,'DATABASE_WRITE_URL':os.environ['LOCAL_URL']+'/'+db},
         stdout=subprocess.DEVNULL,check=True)

def trial(job):
    i,point,name=job
    ref=catalog(point)
    db=f't{i}'
    with lock:subprocess.run(['createdb','-T','seed',db],check=True)
    conc=CAT[point]['slot']['conc']
    query(db,(ROOT/'history/observe.sql').read_text()+f'\nupdate ixobs.settings set conc={int(conc)};')
    stage=[];start=0;cache={};prior_metrics={}
    migrated=False
    for version,which in TESTS[name]:
        if version=='app' and not migrated and os.environ['VERSION']=='fixed':
            migrate(db)
            migrated=True
        if name=='missing-links' and stage:
            query(db,"UPDATE benchmark_results SET trace_replay_id=NULL,server_log_id=NULL;")
            start=int(query(db,"select max(seq) from ixobs.events;"))
        with tempfile.TemporaryDirectory(dir=W) as folder:
            item=run(db,point,which,version,Path(folder))
        events=j(db,f"select coalesce(json_agg(x order by seq),'[]') from ixobs.events x where seq>{start}")
        rows=j(db,f"select json_agg(ixobs.stamp(br)) from benchmark_results br where conc={int(conc)}")
        target,=[row for row in rows if row['metrics']['tput_per_gpu'] in [v['tput'] for v in ref.values()]]
        item['state']=classify(target,db,ref,cache)
        m=target['metrics']
        if name=='repeat' and prior_metrics:
            item['metrics_changed']={k:[prior_metrics.get(k),m.get(k)] for k in m.keys()|prior_metrics.keys() if m.get(k)!=prior_metrics.get(k)}
        prior_metrics=m
        for e in events:
            start=e['seq']
            if e['point_id']!=target['id']:continue
            e['old_state']=classify(e['old_state'],db,ref,cache)
            e['new_state']=classify(e['new_state'],db,ref,cache)
            item.setdefault('events',[]).append(e)
        item.setdefault('events',[])
        item['row_count']=int(query(db,'select count(*) from benchmark_results'))
        neighbors=j(db, f"""select coalesce(json_agg(json_build_object(
          'config',to_jsonb(c)-'id'-'created_at','conc',br.conc,'recipe',br.recipe_fingerprint,
          'metrics',br.metrics,'offload',br.offload_mode,'trace',br.trace_replay_id is not null,'server',br.server_log_id is not null)),'[]')
          from configs c join benchmark_results br on c.id=br.config_id where br.id<>{int(target['id'])}""")
        item['neighbors_sha256']=sha(encode(sorted(neighbors,key=encode)))
        item['db_provenance']=j(db,f"""select json_build_object('source_sha256',to_jsonb(t)->'agentx_source_sha256',
             'xmin',t.xmin::text,'ctid',t.ctid::text) from benchmark_results t where id={int(target['id'])}""")
        stage.append(item)
    subprocess.run(['dropdb',db],check=True)
    state=stage[-1]['state']
    print(point,name,state['sources'],stage[-1]['exit_codes'],flush=True)
    return dict(point=point,scenario=name,catalog=ref,stages=stage)
def main():
    ap=argparse.ArgumentParser()
    ap.add_argument('--out',type=Path,required=True);ap.add_argument('--jobs',type=int,default=2)
    ap.add_argument('--point',choices=IDS);ap.add_argument('--scenario')
    ap.add_argument('--race',action='store_true')
    args=ap.parse_args()
    local=urlsplit(os.environ['LOCAL_URL'])
    assert local.hostname=='127.0.0.1' and local.port==int(os.environ['PGPORT'])
    assert W==Path(os.environ['PGHOST']) and W.parent==Path('/tmp') and (W/'pg/postmaster.pid').exists()
    args.out.mkdir(exist_ok=True,parents=True)
    if args.race:
        from race import race
        return race(sys.modules[__name__],args.out)
    jobs=[]
    for name in (args.scenario.split(',') if args.scenario else TESTS):
        for point in ([args.point] if args.point else IDS):
            if name=='rollup-only' and point!='445010':continue
            jobs.append((len(jobs),point,name))
    args.out.mkdir(exist_ok=True,parents=True)
    with concurrent.futures.ThreadPoolExecutor(args.jobs) as pool:
        tasks=[pool.submit(trial,job) for job in jobs]
        for future in concurrent.futures.as_completed(tasks):
            try:result=future.result()
            except Exception:
                for t in tasks:t.cancel()
                raise
            save(args.out/(result['point']+'-'+result['scenario']+'.json'),result)
if __name__=='__main__':main()
