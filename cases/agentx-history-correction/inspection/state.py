"""Independent observation of public tables, sequences and benchmark rows.
Use record_send to fingerprint every field (including bytea), plus xmin and ctid
to detect same-value rewrites in this short-lived cluster.
"""
import gzip,hashlib,json,os,re,subprocess,sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
IDS={'439242','439301','439555','439560','439567','440062','445010'}
REPLACED={'439242','440062','445010'}
NEW={str(9000000+int(x)) for x in REPLACED}
STAGES=['before','dry-run','controls','after','idempotent','rollback','rollback-idempotent']
DERIVED={'benchmark_curve_run_lines','benchmark_presence_runs','latest_benchmark_points',
         'published_availability','published_availability_dates'}
DIRTY={'benchmark_presence_dirty_ids','published_benchmark_pending',
       'latest_benchmark_dirty_scopes','published_availability_dirty_keys'}
def digest(b):return hashlib.sha256(b).hexdigest()
def encode(r):return json.dumps(r,sort_keys=True,separators=(',',':')).encode()
def save(file,r):file.write_text(json.dumps(r,indent=2,sort_keys=True)+'\n')
def load(file):return json.loads(file.read_bytes())
def sql(s):
    env={k:os.environ[k] for k in ('PATH','PGHOST','PGDATABASE','PGPORT','PGUSER')}
    return subprocess.check_output(['psql','-XAtq','-v','ON_ERROR_STOP=1','-w'],input=s.encode(),env=env).decode().strip()
def guard():
    w=Path(os.environ['WORK'])
    token=(w/'run-token').read_text()
    if not (str(w).startswith('/tmp/ixhist.') and (w/'pg/postmaster.pid').exists() and
            os.environ['PGHOST']==str(w) and os.environ['PGDATABASE']=='history_lab' and
            re.fullmatch('[a-f0-9]{48}',token)):
        raise RuntimeError('Not an isolated local cluster')
    if sql("select current_setting('data_directory'), token from lab.guard")!=str(w/'pg')+'|'+token:
        raise RuntimeError('Invalid cluster identity')
    return w
def neighbors(a,b):
    old={k:v for k,v in a.items() if k not in IDS|NEW}
    new={k:v for k,v in b.items() if k not in IDS|NEW}
    assert old==new,'Unrelated row content, membership or tuple version changed'
    return len(old)

def fingerprints(names):
    stmts=[]
    for name in names:
        assert re.fullmatch('[a-z0-9_]+',name)
        stmts.append(f"""with r as materialized (
        select encode(sha256(record_send(t)),'hex') as h, t.xmin::text||':'||t.ctid::text as version
        from public.{name} t)
        select json_build_array('tables','{name}',json_build_object(
        'rows',count(*),
        'bytes',encode(sha256(coalesce(string_agg(h,'' order by h),'')::bytea),'hex'),
        'versions',encode(sha256(coalesce(string_agg(h||':'||version,'|' order by h,version),'')::bytea),'hex')))
        from r;""")
    return '\n'.join(stmts)

def aggregate(lines):
    rows={}
    for s in lines.splitlines():
        if not s.strip():continue
        group,id,value=json.loads(s)
        rows.setdefault(group,{})[str(id)]=value
    return rows
def snapshot():
    guard()
    tables=sql("select tablename from pg_tables where schemaname='public' order by 1").splitlines()
    seqs=sql("select sequencename from pg_sequences where schemaname='public' order by 1").splitlines()
    assert len(tables)==33 and len(seqs)==12
    s='begin isolation level repeatable read read only;\n'+fingerprints(tables)+'\n'
    for seq in seqs:
        assert re.fullmatch('[a-z0-9_]+',seq)
        s+=f"select json_build_array('sequences','{seq}',json_build_array(last_value,is_called)) from public.{seq};\n"
    s+="""select json_build_array('points',t.id,json_build_object(
        'bytes',encode(sha256(record_send(t)),'hex'),'version',t.xmin::text||':'||t.ctid::text))
        from public.benchmark_results t;
        select json_build_array('gpu',benchmark_result_id,json_agg(encode(sha256(record_send(t)),'hex') order by encode(sha256(record_send(t)),'hex')))
        from public.benchmark_result_gpu_metrics t group by benchmark_result_id;
        commit;"""
    return aggregate(sql(s))
def logical(data):
    return {k:(v['rows'],v['bytes']) for k,v in data['tables'].items()}
def rebuild(reference):
    # Compare incremental maintenance with the complete projection inside a transaction
    # that is always rolled back. This is independent of the correction transactions.
    migrations=guard()/'app/packages/db/migrations'
    latest=(migrations/'028_published_benchmark_state.sql').read_text()
    latest=latest[latest.index('truncate latest_benchmark_points, published_availability,'):].split('do $$')[0]
    presence=(migrations/'029_benchmark_presence_runs.sql').read_text()
    presence=presence[presence.rindex('truncate benchmark_presence_runs, benchmark_presence_dirty_ids;'):]
    s="""begin;
        select refresh_benchmark_curve_run_lines(array(select id from workflow_runs));
        set constraints all immediate;
    """+latest+'\n'+presence+'\n'+fingerprints(sorted(DERIVED|DIRTY))+'\nrollback;'
    actual=logical(aggregate(sql(s)))
    assert len(actual)==9
    for k in actual:assert actual[k]==logical(reference)[k],k
    return actual
def capture(stage):
    assert stage in STAGES
    out=Path(os.environ['OUTPUT'])/'state'
    out.mkdir(parents=True,exist_ok=True)
    r=snapshot()
    data=encode(r)
    (out/(digest(data)+'.json.gz')).write_bytes(gzip.compress(data,mtime=0))
    manifest={'state_sha256':digest(data)}
    if stage in ('before','after','rollback'):
        manifest['rebuilt']=rebuild(r)
        assert snapshot()==r,'Projection check must leave all data unchanged'
    save(out/(stage+'.json'),manifest)
    print('captured',stage,len(r['points']))
def read(out,stage):
    manifest=load(out/(stage+'.json'))
    sha=manifest['state_sha256']
    data=gzip.decompress((out/(sha+'.json.gz')).read_bytes())
    assert digest(data)==sha
    res=json.loads(data)
    if stage in ('before','after','rollback'):
        expected={k:list(v) for k,v in logical(res).items() if k in DERIVED|DIRTY}
        assert expected==manifest['rebuilt']
    return res
def check(out):
    states={k:read(out/'state',k) for k in STAGES}
    base=states['before']
    after=states['after']
    end=states['rollback']
    assert len(base['points'])==575 and base['tables']['workflow_runs']['rows']==77
    assert len(base['tables'])==33 and len(base['sequences'])==12
    assert IDS<=base['points'].keys() and not NEW & base['points'].keys()
    assert set(after['points'])==(set(base['points'])-IDS)|NEW
    assert base==states['dry-run']==states['controls']
    assert after==states['idempotent']
    assert end==states['rollback-idempotent']
    assert logical(base)==logical(end)
    for r in states.values():
        assert r['sequences']==base['sequences']
        assert neighbors(base['points'],r['points'])==568
        neighbors(base.get('gpu',{}),r.get('gpu',{}))
        for k in DIRTY:assert r['tables'][k]['rows']==0,k
        for k in base['tables'].keys()-DERIVED-{'benchmark_results','benchmark_result_gpu_metrics'}:
            assert r['tables'][k]==base['tables'][k],k
    return dict(stage_rows={k:len(v['points']) for k,v in states.items()},
      tables=33,sequences=12,unchanged_non_target_rows_and_tuple_versions=568,
      all_public_data_restored=True,
      dry_run_and_repeat_preserve_versions=True,
      projections_verified=sorted(DERIVED), verified_empty_queues=sorted(DIRTY),
      changed_tables=sorted(k for k,v in logical(base).items() if logical(after)[k]!=v),
      restored_original_ids=sorted(IDS),
      table_counts={k:[v['rows'],after['tables'][k]['rows'],end['tables'][k]['rows']] for k,v in base['tables'].items()})
if __name__=='__main__':
    if not __debug__:raise SystemExit('Run with assertions enabled')
    if sys.argv[1]=='capture':capture(sys.argv[2])
    else:
        out=Path(sys.argv[2]);result=check(out);f=out/'state/summary.json'
        if '--write' in sys.argv:save(f,result)
        else:assert load(f)==result
        print('Verified public rows, tuple versions, sequences and projections')

