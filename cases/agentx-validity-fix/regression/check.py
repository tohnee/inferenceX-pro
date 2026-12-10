"""Assert release decisions, receipts, retry measurements and unchanged neighbors for each case."""
from __future__ import annotations
import argparse
import csv
import gzip
import json
from pathlib import Path

HERE=Path(__file__).resolve().parent
OLD=HERE.parents[1]/'agentx-validity-history'
REPLAY=HERE.parents[1]/'agentx-current-replay'
AGG=HERE.parent/'upstream/aggregates.json'
def load(p):return json.loads(p.read_bytes())
def enc(v):return json.dumps(v,sort_keys=True,ensure_ascii=False,separators=(',',':'))
def save(p,v):p.write_text(json.dumps(v,indent=2,ensure_ascii=False,sort_keys=True)+'\n')
def key(v):return v['mode'],v['id'],v['state']
def csvout(path,rows):
    with path.open('w',newline='',encoding='utf8') as f:
        fields=csv.DictWriter(f,fieldnames=rows[0].keys());fields.writeheader();fields.writerows(rows)
CASES={c['id']:c for c in load(OLD/'matching/siblings/manifest.json')}
IDS=sorted(CASES)
SINGLE=('database','regenerated','modern-only','legacy-only')
BOTH_INVALID={'both-false','modern-both-false'}
SWAPS={'swap-times','modern-swap','modern-same-name'}
SPECIAL=SWAPS|BOTH_INVALID|{'invert-flags'}
FULL=SPECIAL|{'selected'}
STATES={'false':False,'true':True,'missing':None}
REPLACED={'439242','440062','445010'}
TS=('439301','440062')
TARGETS={p:rows['false']['request_metrics']['throughput']['per_gpu']['total_tput_tps'] for p,rows in load(AGG).items()}
REPLACEMENT={'439242':2977.1751,'440062':9651.09687,'445010':11984.78628}
RUN_COUNTS={'439242':(5,5),'439301':(7,6),'439555':(17,14),'439560':(17,14),'439567':(17,14),'440062':(7,7),'445010':(9,9)}
def tp(t):return t.get('compared',{}).get('tput_per_gpu')
def reason(p):return 'run_cancelled' if p=='445010' else 'insufficient_profile_metric_coverage'
def identity(row):
    # Local primary IDs may shift when a neighboring insert is omitted.
    return enc({f:v for f,v in row.items() if f not in {'id','config_id','workflow_run_id'}})
def validate(folder,after):
    rows=load(folder/'trials.json');data={key(r):r for r in rows}
    rec={key(r):r['receipt']for r in map(json.loads,gzip.open(folder/'receipts.jsonl.gz'))}
    assert rec.keys()==data.keys() and len(data)==len(rows)
    expected={(m,p,s)for m in SINGLE[:3] for p in IDS for s in STATES}
    expected|={('legacy-only',p,'missing')for p in IDS}|{(m,'445010','false')for m in SPECIAL}
    expected|={('selected',p,s)for p in IDS for s in (STATES if p in TS else ['false'])}
    assert data.keys()==expected,(data.keys()-expected,expected-data.keys())
    projections={}
    for m in set(x[0] for x in expected):
        objects=load(folder/(m+'.json'))
        for p,states in objects.items():
            for state,r in states.items():
                t=data[m,p,state]
                assert (r is not None)==t['match']
                if r:assert r['metrics']['tput_per_gpu']==tp(t)
        if m in FULL:
            for p,states in load(folder/(m+'Runs.json')).items():
                for state,rs in states.items():
                    assert len(rs)==data[m,p,state]['stored']
                    projections[m,p,state]=rs
    for k,t in data.items():
        m,p,state=k
        assert t['write_errors']==0 and t['write_warnings']==0
        assert all(v==0 for v in t['stages'].values()),(k,t['stages'])
        assert t['ingest_status']=='succeeded'
        assert t['match']==t['visible_history']==t['visible_latest']
        assert t['rows']==t['stored']
        dec=t['agenticSubmissions']
        assert dec==rec[k].get('agenticSubmissions')
        if after:
            assert dec
            assert not any(x['decision']=='written' and x['submission_valid'] is False for x in dec),k
            assert sum(x['decision']=='written' for x in dec)==t['rows'],k
        else:assert dec is None
        if m in SINGLE:
            included=not after or state!='false'
            assert t['stored']==(1 if included else 0) and t['match']==included
            assert bool(t.get('matches_historical_values'))==included
            assert tp(t)==(TARGETS[p] if included else None)
            if after:
                [v]=dec
                assert v['decision']==('written' if included else 'submission_invalid')
                assert v['source']==('unknown' if state=='missing' else {'database':'raw','regenerated':'both','modern-only':'aggregate'}[m])
                assert v['submission_valid'] is STATES[state]
                assert v['submission_invalid_reasons']==([] if m=='legacy-only' else [reason(p)])
                assert bool(v['raw_summary'])==(m in ('database','regenerated'))
        elif m=='selected':
            n0,n1=RUN_COUNTS[p]
            assert t['stored']==(n1 if after and state=='false' else n0)
            wanted=REPLACEMENT.get(p) if (p in REPLACED or after and state=='false') else TARGETS[p]
            assert tp(t)==wanted,(m,p,state,tp(t),wanted)
            assert bool(t.get('matches_historical_values'))==(wanted==TARGETS[p])
            if after and state=='false':
                [target]=[v for v in dec if v['path'].startswith(CASES[p]['sibling']['artifact_name']+'/')]
                assert target['decision']=='submission_invalid' and target['submission_valid'] is False and target['submission_invalid_reasons']==[reason(p)]
                assert target['sha256']==CASES[p]['sibling']['member_sha256']
        else:
            assert p=='445010' and m in SPECIAL
            wanted=(None if m in BOTH_INVALID else (0 if m=='invert-flags' else REPLACEMENT[p])) if after else (0 if m in SWAPS else REPLACEMENT[p])
            assert tp(t)==wanted,(k,tp(t),wanted)
            assert t['rows']==(8 if wanted is None else 9)
            assert t['stale_batches'] and all(v['unmodified'] for v in t['stale_batches'])
            if after:
                focus=[s for s in dec if s['concurrency']==24]
                invalid=[s for s in focus if s['decision']=='submission_invalid']
                written=[s for s in focus if s['decision']=='written']
                assert len(invalid)==(2 if m in BOTH_INVALID else 1)
                assert len(written)==(0 if m in BOTH_INVALID else 1)
                assert all(s['submission_valid'] is False for s in invalid)
                assert all(s['submission_valid'] is True for s in written)
                cover=[s for s in focus if s['path'].startswith('results_bmk/')]
                assert len(cover)==2 and all(s['decision']=='covered_by_per_job' for s in cover)
                assert all(s['source']==('aggregate' if m=='modern-same-name' else 'both' if m.startswith('modern-') else 'raw')for s in invalid+written)
    for p in IDS:
        for m in ('database','regenerated'):
            tri=[data[m,p,s] for s in STATES]
            assert len(set(t['summary_sha256'] for t in tri))==3
            assert len(set(t['summary_except_flag_sha256'] for t in tri))==1
    return data,projections

def compare(before,after):
    old,a=validate(before,False);new,b=validate(after,True)
    assert old.keys()==new.keys()
    experiments=[]
    for k in sorted(old):
        mode,p,state=k;t,u=old[k],new[k]
        # Exact identical input files in both versions.
        assert t['overrides']==u['overrides'] and t['stale_batches']==u['stale_batches']
        if mode in SPECIAL:
            def neighbors(rows):return sorted(identity(r) for r in rows if r['conc']!=24)
            assert neighbors(a[k])==neighbors(b[k]),k
        if mode=='selected':
            keep=set(identity(r)for r in b[k]);prev=set(identity(r)for r in a[k])
            assert keep<=prev,k
            assert len(keep)==len(b[k])
            rejected={r['metrics']['tput_per_gpu']for r in a[k] if identity(r) not in keep}
            wanted=set() if state!='false' else {TARGETS[id] for id in IDS if CASES[id]['source_run']==CASES[p]['source_run'] and id not in REPLACED}
            assert rejected==wanted,(k,rejected,wanted)
        if mode in SINGLE and u['match']:
            metrics=load(before/(mode+'.json'))[p][state]['metrics']
            metrics.pop('submission_valid',None)
            assert metrics==load(after/(mode+'.json'))[p][state]['metrics'],k
        experiments.append(dict(id=p,mode=mode,input_state=state if mode not in SPECIAL else 'pair',
          before_rows=t['stored'],after_rows=u['stored'],
          before_matches_original=bool(t.get('matches_historical_values')),after_matches_original=bool(u.get('matches_historical_values')),
          before_tput_per_gpu=tp(t),after_tput_per_gpu=tp(u),explicit_rejections=sum(s['decision']=='submission_invalid'for s in u['agenticSubmissions']),
          stale_covered=sum(s['decision']=='covered_by_per_job'for s in u['agenticSubmissions'])))
    points=[]
    for p in IDS:
        t=old['selected',p,'false'];u=new['selected',p,'false']
        points.append(dict(id=p,source_run=CASES[p]['source_run'],raw_artifact=CASES[p]['raw']['artifact_id'],bmk_artifact=CASES[p]['sibling']['artifact_id'],
           submission_valid=False,reason=reason(p),isolated_before=old['database',p,'false']['stored'],isolated_after=new['database',p,'false']['stored'],
           before_native='replacement'if p in REPLACED else 'original',after_native='replacement'if u['match'] else 'absent',
           native_before_run_rows=t['rows'],native_after_run_rows=u['rows'],original_tput=TARGETS[p],before_tput=tp(t),after_tput=tp(u),
           original_receipt_decision='submission_invalid'))
    # Do not count 3 different target measurements from run 31558297538 as 3 independent replays.
    primary={x['source_run']:x for x in points}.values()
    summary=dict(points=len(IDS),versions=2,comparisons=len(old),pg_trials_per_version=sum('derived_from_trial' not in t for t in new.values()),
        independent_source_runs=len(primary),native_rows_before=sum(x['native_before_run_rows']for x in primary),
        native_rows_after=sum(x['native_after_run_rows']for x in primary),
        native_original_before=sum(x['before_native']=='original'for x in points),native_original_after=0,
        native_replacements=sorted(REPLACED),whole_runs_unchanged_neighbors=True,
        isolated_true_written=len(IDS),isolated_false_written=0,isolated_unknown_written=len(IDS),
        receipt_counts_checked=True,
        retry={r['mode']:r for r in experiments if r['mode'] in SPECIAL})
    return points,experiments,summary

if __name__=='__main__':
    ap=argparse.ArgumentParser()
    for v in ['before','after']:ap.add_argument('--'+v,type=Path,default=HERE/v)
    ap.add_argument('--record',action='store_true')
    opts=ap.parse_args()
    pts,exps,summary=compare(opts.before,opts.after)
    if opts.record:
        csvout(HERE/'points.csv',pts);csvout(HERE/'experiments.csv',exps)
        save(HERE/'summary.json',summary)
    else:
        assert load(HERE/'summary.json')==summary
        for f,rs in [('points',pts),('experiments',exps)]:
            import io
            text=io.StringIO(newline='');w=csv.DictWriter(text,fieldnames=rs[0].keys());w.writeheader();w.writerows(rs)
            assert text.getvalue().encode()==(HERE/(f+'.csv')).read_bytes()
    print(json.dumps(summary,indent=2))
