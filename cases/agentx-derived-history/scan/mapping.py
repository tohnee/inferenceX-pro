"""Exact archived mapper projections and code anchors, using Git objects and local dependencies."""
from order import *
from native import APP,PIN
import subprocess,shutil
def run(t,dest=None):
 if dest:dest.mkdir(exist_ok=True,parents=True)
 pts,cat,idx,by=build()
 writes=orders(pts,cat,idx)
 sets=collections.defaultdict(dict)
 for p in pts:
    if not p['raw']:continue
    ag=p['agg'];payload=[ag,p['run'],idx[ag]['agg']]
    sets[PIN][ag]=payload
    for r in writes[p['id']].get('ordered') or []:sets[r['sha']][ag]=payload
 evidence=[]
 with gzip.open((dest or S)/'mapper.jsonl.gz','wb') as fp:
    for commit,x in sets.items():
        work=t/'mapping'/commit
        work.mkdir(exist_ok=True,parents=True)
        db=work/'packages/db'
        if not (db/'src').exists():
            data=subprocess.check_output(['git','-C',APP,'archive',commit,'packages/db/src','packages/constants'])
            subprocess.run(['tar','-xf','-','-C',work],input=data,check=True)
            d=db/'node_modules/@semianalysisai';d.mkdir(parents=True)
            (d/'inferencex-constants').symlink_to(work/'packages/constants')
        if not (work/'node_modules').exists(): (work/'node_modules').symlink_to(t/'readapp/packages/db/node_modules')
        shutil.copy(Path(__file__).with_name('map.ts'),db/'map.ts')
        f=work/'payload'
        f.write_bytes(enc(list(x.values())))
        val=json.loads(subprocess.check_output(['bun','--no-install',db/'map.ts',f]))
        f.unlink()
        for r in val:fp.write(enc(dict(commit=commit,**r))+b'\n')
        keys={'benchmark-ingest':['do update set','metrics = excluded.metrics','returning (xmax'],
              'trace-replay-ingest':['function cacheHitRatesFrom','if (unlinked.length === 0)','updated cache-hit','median_full_response_itl','inserted trace_replay payload'],
              'benchmark-mapper':['flattenAgenticAggRow(row)','preferFullResponseMetrics(metrics)'],
              'compute-trace-derived':['computeChartSeriesFromMetricPhases(','computeChartDataFromMetricPhases(']}
        files={}
        for n,search in keys.items():
            path=db/f'src/etl/{n}.ts'
            if not path.exists():continue
            raw=path.read_bytes(); code=raw.decode().splitlines()
            anchors={s:[ln for ln,line in enumerate(code,1) if s in line] for s in search}
            files[n]=dict(sha256=sha(raw),lines=anchors)
        evidence.append(dict(commit=commit,count=len(val),files=files))
 ((dest or R)/'revisions.json').write_text(json.dumps(evidence,indent=1)+'\n')
if __name__=='__main__':run(Path(sys.argv[1]),Path(sys.argv[2]) if len(sys.argv)>2 else None)
