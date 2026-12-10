"""Offline regression through the production artifact preparation and ingestion CLIs.
Use run.sh before|after to create a private database and set up the frozen transports.
"""
import argparse
import os
import re
import json
import sys
import subprocess
import zipfile
import threading
import shutil
import gzip
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
HERE=Path(__file__).resolve().parent
FIX=HERE.parent
D=FIX.parent/'agentx-current-replay/pipeline'
sys.path.insert(0,str(D))
from replay import W, DB, APP, REPO, cases, pop, inventory, merge, original, load, save, encode, sha, flags
MODERN=load(FIX/'upstream/aggregates.json')
RETRY=load(FIX/'upstream/retry-aggregates.json')
R0=11868038479
R1=11874120780
B0=11868197219
B1=11874035970
SPECIAL={'swap-times','both-false','modern-swap','modern-both-false','invert-flags','modern-same-name'}
FULL=SPECIAL|{'selected'}
STATES={'true':True,'false':False,'missing':None}

def modify(src,dst,name,transform):
    with zipfile.ZipFile(src) as zi, zipfile.ZipFile(dst,'w') as zo:
        assert zi.namelist().count(name)==1
        for m in zi.infolist():
            if m.filename==name:zo.writestr(m,transform(zi.read(m)),compresslevel=1)
            else:
                m._compresslevel=1
                with zi.open(m) as r,zo.open(m,'w') as w:
                    shutil.copyfileobj(r,w,1024**2)

def raw_change(blob,state):
    v=json.loads(blob)
    m=v['metadata']
    if state=='missing':
        m.pop('submission_valid')
        s=rb'"submission_valid"\s*:\s*(?:false|true)'
        b,n=re.subn(s+rb'\s*,',b'',blob)
        if not n:b,n=re.subn(rb',\s*'+s,b'',blob)
    else:
        m['submission_valid']=STATES[state]
        b,n=re.subn(rb'("submission_valid"\s*:\s*)(?:false|true)',rb'\1'+state.encode(),blob)
    assert n==1 and json.loads(b)==v
    return b

def prepare_inputs(c,state,mode,dir):
    run=str(c['source_run']);mr=merge[run];point=c['id']
    aid=c['raw']['artifact_id'];bid=c['sibling']['artifact_id']
    sibling='server_logs_'+c['raw']['artifact_name'][len('agentic_'):]
    targets={aid:state}
    replace={}
    if mode in ('regenerated','modern-only'):
        replace[bid]=MODERN[point][state]
    if mode in SPECIAL:
        assert point=='445010'
        targets[R0]='true' if mode=='invert-flags' else 'false'
        targets[R1]='true' if mode in ('swap-times','modern-swap','modern-same-name') else 'false'
        if mode.startswith('modern-'):
            replace[B0]=dict(MODERN[point][targets[R0]])
            replace[B1]=dict(RETRY[targets[R1]])
            # Modern retry selection orders by run_attempt when available.
            if mode in ('modern-swap','modern-same-name'):
                replace[B0]['run_attempt']=2
                replace[B1]['run_attempt']=1
    source_merges={a['id']:a for a in inventory[run]['artifacts']}
    meta=dict(aggregate_zip_id=bid,overrides={},stale_batches=[])
    for r in [run,mr]:
        obj=inventory[r]
        save(dir/(r+'.json'),obj['metadata'])
        arts=[]
        for orig in obj['artifacts']:
            a=orig.copy();id=a['id']
            if r==run and mode not in FULL and id not in (aid,bid) and a['name']!=sibling:continue
            if mode in ('modern-only','legacy-only') and id==aid:continue
            if mode in ('swap-times','modern-swap','modern-same-name') and id in (B0,B1):
                a['created_at']=source_merges[B0 if id==B1 else B1]['created_at']
            if mode=='modern-same-name' and id in (R1,B1):
                a['name']=source_merges[R0 if id==R1 else B0]['name']
            src=original(a);dst=dir/(str(id)+'.zip')
            if id in targets:
                name=c['raw']['member']
                with zipfile.ZipFile(src) as z:b=z.read(name)
                new=raw_change(b,targets[id])
                if b!=new:modify(src,dst,name,lambda _:new)
                else:dst.symlink_to(src)
                val=json.loads(new);val['metadata'].pop('submission_valid',None)
                info=dict(state=targets[id],summary_sha256=sha(new),summary_except_flag_sha256=sha(encode(val)))
                if id==aid:meta.update({k:v for k,v in info.items() if k!='state'})
                meta['overrides'][str(id)]=info
            elif id in replace:
                with zipfile.ZipFile(src) as z:name=z.namelist()[0]
                modify(src,dst,name,lambda b:encode(replace[id]))
            else:dst.symlink_to(src)
            if not dst.is_symlink():a.update(size_in_bytes=dst.stat().st_size,digest='sha256:'+sha(dst.read_bytes()))
            if a['name']=='results_bmk':meta['stale_batches'].append(dict(artifact_id=id,unmodified=a['digest']==orig['digest']))
            arts.append(a)
        (dir/(r+'.list')).write_bytes(b'\n'.join(map(encode,arts))+b'\n')
    return meta
lock = threading.Lock()


def trial(inputs):
    i, c, state, mode = inputs
    point = c["id"]
    run = str(c["source_run"])
    mr = merge[run]
    ind = "t" + str(i)
    dir = W / ind
    dir.mkdir()
    fixture = dir / "fixture"
    fixture.mkdir()
    meta = prepare_inputs(c, state, mode, fixture)
    output = dir / "artifacts"
    env = {
        **os.environ,
        "DATABASE_WRITE_URL": os.environ["LOCAL_URL"] + "/" + ind,
        "DATABASE_SSL": "false",
        "GITHUB_TOKEN": "offline-fixture",
        "FIXTURE": str(fixture),
        "SOURCE_RUN_ID": run,
        "MERGE_RUN_ID": mr,
        "INGEST_RUN_ID": mr,
        "INGEST_RUN_ATTEMPT": str(inventory[mr]["metadata"]["run_attempt"]),
        "INGEST_REPO": REPO,
        "ARTIFACTS_PATH": str(output),
        "INGEST_ARTIFACTS_PATH": str(output),
        "INGEST_REQUIRE_POWER": "true" if mode == "require-power" else "false",
        "INGEST_DATABASE_TARGET": "production",
        "INGEST_TRACE_WORKERS": "1",
        "GPU_SAMPLE_BLOBS": "1",
        "SERVER_LOG_BLOCKS": "1",
        "POWER_PUBLICATION_MANIFEST": "power.json",
        "DATABASE_WRITE_RECEIPT": "writes.json",
        "INGEST_REPORT_OUTPUT": "report.json",
    }
    with lock:
        subprocess.run(["createdb", "-T", "seed", ind], check=True)
    stages = {}
    result = dict(
        id=point, source=run, trigger=mr, state=state, mode=mode, stages=stages, **meta
    )

    def act(step, *args, allow=False):
        if step == "check-writes":
            cmd = [
                "bash",
                str(APP / ".github/scripts/check-database-writes.sh"),
                "writes.json",
            ]
        else:
            f = DB / "read.ts" if step == "read" else DB / "src" / (step + ".ts")
            cmd = [
                "bun",
                "--no-install",
                "--preload",
                str(D / "offline.ts"),
                str(f),
                *args,
            ]
        p = subprocess.run(
            cmd,
            cwd=dir,
            env=env,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            timeout=200,
        )
        text = (
            p.stdout.decode(errors="replace")
            .replace(str(W), "$WORK")
            .replace(os.environ["LOCAL_URL"], "$LOCAL_DB")
        )
        stages[step] = p.returncode
        if p.returncode:
            result[step + "_error"] = text.strip()[-500:]
            if not allow:
                raise RuntimeError(f"{point} {state} {mode} {step}: " + text[-1300:])
        return p.returncode == 0

    act("check-migrations")
    ok = act("prepare-ci-artifacts", allow=mode == "require-power")
    result["target_bmk_prepared"] = (output / c["sibling"]["artifact_name"]).is_dir()
    result["target_raw_prepared"] = (output / c["raw"]["artifact_name"]).is_dir()
    if ok:
        act("ingest-ci-run")
        act("apply-overrides", "--run-id", mr, "--allow-unregistered-run", "--yes")
        report = load(dir / "report.json")
        receipt = load(dir / "writes.json")
        if os.environ['VERSION']=='after':
            assert 'agenticSubmissions' in receipt, 'patched receipt missing'
        result["agenticSubmissions"]=receipt.get("agenticSubmissions")
        result["receipt"]=receipt
        result.update(
            write_errors=len(receipt["errors"]),
            write_warnings=len(receipt["warnings"]),
            ingest_status=report.get("status"),
        )
    act("read")
    snap = load(dir / "snapshot.json")
    if ok:
        act(
            "verify-power-publication",
            "power.json",
            "http://replay.local.invalid",
            allow=True,
        )
        act("verify-db")
        act("check-writes", allow=True)
        result["power_points"] = len(load(dir / "power.json")["points"])
    assert not (dir / "unexpected-fetch.txt").exists()
    output_records=[]
    targets=[c]
    if mode=='selected' and point=='439555' and state=='false':
        targets.extend(x for x in cases if x['id'] in ('439560','439567'))
    for case in targets:
        rec=result.copy()
        if case is not c:
            pid=case['id'];rec['derived_from_trial']=point;rec['id']=pid
            bid=case['sibling']['artifact_id'];aid=case['raw']['artifact_id']
            rec['aggregate_zip_id']=bid
            rec['target_bmk_prepared']=(output/case['sibling']['artifact_name']).is_dir()
            rec['target_raw_prepared']=(output/case['raw']['artifact_name']).is_dir()
            with zipfile.ZipFile(fixture/f'{aid}.zip') as z:data=z.read(case['raw']['member'])
            obj=json.loads(data);assert obj['metadata'].pop('submission_valid') is False
            rec['summary_sha256']=sha(data);rec['summary_except_flag_sha256']=sha(encode(obj))
            rec['overrides']={str(aid):dict(state=state,summary_sha256=rec['summary_sha256'],summary_except_flag_sha256=rec['summary_except_flag_sha256'])}
        output_records.append(describe(case,rec,snap))
    subprocess.run(["dropdb", ind], check=True)
    shutil.rmtree(dir)
    print(i, point, state, mode, "rows",len(snap['stored']),flush=True)
    return output_records

def describe(c,result,snap):
    point=c['id'];target=pop[point]
    keys = [
        "model",
        "hardware",
        "framework",
        "precision",
        "conc",
        "spec_method",
        "prefill_tp",
        "offload_mode",
    ]
    rows = sorted(snap["exact"], key=lambda x: int(x["id"]))
    hit = [r for r in rows if all(target[k] == r[k] for k in keys)]
    assert len(hit) <= 1, (point, keys, hit)
    row = hit[0] if hit else None
    result.update(
        rows=len(rows),
        stored=len(snap["stored"]),
        match=bool(row),
        visible_history=bool(row and str(row["id"]) in snap["history"]),
        visible_latest=bool(row and str(row["id"]) in snap["latest"]),
    )
    if row:
        metrics = row["metrics"]
        fields = [
            "median_ttft",
            "p75_ttft",
            "p90_ttft",
            "p95_ttft",
            "median_e2el",
            "p75_e2el",
            "p90_e2el",
            "p95_e2el",
            "tput_per_gpu",
            "total_requests_completed",
        ]
        result.update(
            local_id=row["id"],
            metrics_sha256=sha(encode(metrics)),
            flag_in_metrics="submission_valid" in metrics,
            compared={k: metrics.get(k) for k in fields},
            matches_historical_values=all(
                metrics.get(k) == target["metrics"].get(k) for k in fields
            ),
        )
    return result, row, rows


def main():
    p=argparse.ArgumentParser()
    p.add_argument('--out',type=Path,required=True)
    p.add_argument('--point',help='comma-separated historical point IDs')
    p.add_argument('--mode',default='database,regenerated,selected,modern-only,legacy-only,swap-times,both-false,modern-swap,modern-both-false,invert-flags,modern-same-name')
    p.add_argument('--state',choices=flags)
    p.add_argument('--jobs',type=int,default=1)
    opt=p.parse_args()
    from urllib.parse import urlsplit
    u=urlsplit(os.environ['LOCAL_URL'])
    assert u.hostname=='127.0.0.1' and u.port==int(os.environ['PGPORT'])
    assert Path(os.environ['PGHOST'])==W and (W/'pg/postmaster.pid').exists()
    jobs=[]
    for mode in opt.mode.split(','):
        assert mode in FULL | {'database','regenerated','modern-only','legacy-only'},mode
        for c in cases:
            id=c['id']
            if opt.point and id not in opt.point.split(','):continue
            if mode=='selected' and id in ('439560','439567') and (not opt.point or '439555' in opt.point.split(',')):continue
            if mode in SPECIAL and id!='445010':continue
            states=[opt.state] if opt.state else flags
            if mode in SPECIAL or (mode=='selected' and id not in ('439301','440062')):states=['false']
            if mode=='legacy-only':states=['missing']
            for state in states:jobs.append((len(jobs),c,state,mode))
    assert jobs
    stats=[];out={};receipts=[]
    opt.out.mkdir(exist_ok=True,parents=True)
    with ThreadPoolExecutor(opt.jobs) as pool:
        for res,row,rows in (record for records in pool.map(trial,jobs) for record in records):
            mode=res['mode'];point=res['id'];state=res['state']
            receipt=res.pop('receipt',None)
            receipts.append(dict(mode=mode,id=point,state=state,receipt=receipt))
            stats.append(res)
            out.setdefault(mode,{}).setdefault(point,{})[state]=row
            if mode in FULL:
                out.setdefault(mode+'Runs',{}).setdefault(point,{})[state]=rows
                save(opt.out/(mode+'Runs.json'),out[mode+'Runs'])
            save(opt.out/(mode+'.json'),out[mode])
            save(opt.out/'trials.json',stats)
            (opt.out/'receipts.jsonl.gz').write_bytes(gzip.compress(b'\n'.join(map(encode,receipts))+b'\n',mtime=0))
if __name__=='__main__':main()
