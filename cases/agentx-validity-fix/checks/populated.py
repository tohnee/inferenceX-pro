"""Re-ingest #439301 into the same nonempty, local PostgreSQL database.
Launched by regression/run.sh before|after --populated --out file.json.
"""
import argparse, json, os, shutil, subprocess, sys
from pathlib import Path
from urllib.parse import urlsplit

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
PIN = '3aa13aded9b8636c8c1ef3594f8a75303415ee7f'
sys.path.insert(0, str(ROOT / 'cases/agentx-current-replay/pipeline'))
import replay as r

def main():
    ap=argparse.ArgumentParser()
    ap.add_argument('--out', type=Path, required=True)
    args=ap.parse_args()
    W=r.W
    url=os.environ['LOCAL_URL']
    parsed=urlsplit(url)
    assert parsed.hostname=='127.0.0.1' and parsed.port==int(os.environ['PGPORT'])
    assert Path(os.environ['PGHOST'])==W and (W/'pg/postmaster.pid').exists()
    version=os.environ['VERSION']
    d=W/'populated'
    d.mkdir()
    base=W/'before'
    base.mkdir()
    data=subprocess.check_output(['git','-C',str(ROOT/'InferenceX-app'),'archive',PIN,'packages/db'])
    subprocess.run(['tar','-xf','-','-C',str(base)], input=data, check=True)
    (base/'node_modules').symlink_to(W/'app/node_modules')
    c=next(c for c in r.cases if c['id']=='439301')
    fixture=d/'fixture'
    fixture.mkdir()
    original=r.prepare_inputs(c,'false','database',fixture)
    src=str(c['source_run'])
    merge=r.merge[src]
    artifacts=d/'artifacts'
    env={**os.environ,'GITHUB_TOKEN':'offline-fixture', 'DATABASE_SSL':'false',
         'FIXTURE':str(fixture),'SOURCE_RUN_ID':src,'MERGE_RUN_ID':merge,
         'INGEST_RUN_ID':merge,'INGEST_REPO':r.REPO,
         'INGEST_RUN_ATTEMPT':str(r.inventory[merge]['metadata']['run_attempt']),
         'ARTIFACTS_PATH':str(artifacts), 'INGEST_ARTIFACTS_PATH':str(artifacts),
         'INGEST_REQUIRE_POWER':'false', 'INGEST_TRACE_WORKERS':'1',
         'INGEST_DATABASE_TARGET':'production',
         'DATABASE_WRITE_URL':url+'/seed', 'DATABASE_WRITE_RECEIPT':'writes.json',
         'SERVER_LOG_MAX_FILE_BYTES':'65536', 'SERVER_LOG_BLOCKS':'1'}
    def cli(app,step):
        proc=subprocess.run(['bun','--no-install','--preload',str(r.D/'offline.ts'),
               str(app/'packages/db/src'/f'{step}.ts')],env=env,cwd=d,text=True,
               stdout=subprocess.PIPE,stderr=subprocess.STDOUT,timeout=120)
        if proc.returncode:
            raise RuntimeError(proc.stdout[-900:].replace(url,'$LOCAL_DB'))
    def query():
        cmd="""select json_build_object('local_id',id,'tuple',ctid::text,'transaction',xmin::text,
        'throughput',metrics->'tput_per_gpu','completed',metrics->'total_requests_completed',
        'metrics_hash',md5(metrics::text),'trace',trace_replay_id) from benchmark_results"""
        return json.loads(subprocess.check_output(['psql','-XAt','-d','seed','-c',cmd],env=env))
    cli(base,'prepare-ci-artifacts')
    cli(base,'ingest-ci-run')
    first=query()
    assert first['completed']==130 and first['throughput']==778.46172
    # Exact unmarked copy in this control, as a synthetic legacy rollup.
    copied=artifacts/'results_bmk'/'stale.json'
    copied.parent.mkdir(exist_ok=True)
    member, = (artifacts / c['sibling']['artifact_name']).glob('*.json')
    shutil.copyfile(member,copied)
    cli(W/'app','ingest-ci-run')
    second=query()
    receipt=r.load(d/'writes.json')
    assert receipt['errors']==[]
    assert not (d/'unexpected-fetch.txt').exists()
    updated=(first['tuple'],first['transaction'])!=(second['tuple'],second['transaction'])
    assert first['completed']==second['completed'] and first['throughput']==second['throughput']
    assert first['local_id']==second['local_id']
    assert updated==(version=='before'), (version,first,second)
    if version=='after':
        assert first==second
        assert [v['decision'] for v in receipt['agenticSubmissions']]==['submission_invalid','covered_by_per_job']
    r.save(args.out,dict(id=439301,version=version,inputs=original,first=first,
              second=second,tuple_updated=updated,second_receipt=receipt))
    print(f'{version} populated #439301: updated={updated}, remains stored')

if __name__=='__main__': main()
