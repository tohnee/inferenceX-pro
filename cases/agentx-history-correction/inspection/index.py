"""Compile a per-point correction ledger from the verified plan and four DB snapshots."""
import csv,io,json,sys
from pathlib import Path
import state
from state import read,load,IDS,REPLACED,ROOT
from public import compare as public
sys.path.insert(0,str(ROOT/'correction'))
from identity import verify_plan

def verify(folder,write=False):
    def get(name):return load(folder/(name+'.json'))
    report=state.check(folder)
    assert report==get('state/summary')
    pub=public(folder)
    assert pub==get('public-comparison') and set(pub)==IDS
    for r in pub.values():
        assert r['timeline_equal'] and r['chart_equal'] and not r['top_level_differences'] and r['identical_metrics']
    plan=get('plan')
    assert plan==get('dry-run')
    verify_plan(plan)
    apply=get('apply')
    links=get('journal')['mapping']
    assert links==plan['entries']
    target=apply['plan_sha256']
    for name,expected in [('apply',('applied',7,3)),('rollback',('rolled_back',3,7)),
                           ('apply-repeat',('noop',0,0)),('rollback-repeat',('noop',0,0))]:
        r=get(name)
        assert (r['status'],r['deleted'],r['inserted'])==expected and r['plan_sha256']==target
    for name,commands,phase in [('journal-after',['apply'],'after'),
                                ('journal',['apply','rollback'],'before'),
                                ('journal-concurrency',['apply','rollback']*2,'before')]:
        j=get(name)
        assert j['state']==phase and j['mapping']==links and j['plan_sha256']==target
        assert [e['command'] for e in j['events']]==commands
        assert all(e['plan_sha256']==target for e in j['events'])
    race=get('race')
    for cmd in ['apply','rollback']:
        r=race[cmd]
        assert r['blocked_at_barrier']==2 and r['matched_sequential_state'] and r['unchanged_neighbors']==568
        assert r['results']==[get(cmd+'-repeat'),get(cmd)]
    controls=get('controls')
    assert controls['passed']==len(controls['trials'])>=15 and controls['before']==controls['after']
    baseline=get('seed-bindings')
    assert baseline==load(ROOT/'seed/expected.json')
    bindings={v['local_id']:v for v in baseline}
    entries={str(r['point_id']):r for r in links}
    assert set(entries)==IDS
    stages={s:read(folder/'state',s)['points'] for s in ('before','after','idempotent','rollback')}
    items=[]
    for point,r in sorted(entries.items()):
        a=r['original'];b=r['replacement']
        assert bool(b)==(point in REPLACED)
        assert a['binding']==bindings[a['id']] and (not b or b['binding']==bindings[b['id']])
        item=dict(historical_id=point,action=r['action'],source_run=a['github_run_id'],
                  invalid_reason='|'.join(a['binding']['submission_invalid_reasons']),
                  replacement_id=b['id'] if b else None)
        for label,v in [('old',a),('new',b)]:
            for field in ('raw_artifact_id','bmk_artifact_id','profile_artifact_id','server_logs_artifact_id',
                          'profile_requests','total_requests_completed','tput_per_gpu','submission_valid'):
                item[label+'_'+field]=v['binding'][field] if v else None
        for s,rows in stages.items():
            matches=[v for v in (point,str(b['id']) if b else '-') if v in rows]
            assert len(matches)<=1
            item[s+'_id']=matches[0] if matches else None
        assert item['before_id']==item['rollback_id']==point
        assert item['after_id']==item['idempotent_id']==(str(b['id']) if b else None)
        items.append(item)
    buf=io.StringIO(newline='')
    writer=csv.DictWriter(buf,list(items[0]))
    writer.writeheader();writer.writerows(items)
    data=buf.getvalue().encode()
    csvfile=folder/'points.csv'
    if write:csvfile.write_bytes(data)
    else:assert csvfile.read_bytes()==data
    stages=['before','dry-run','after','idempotent','rollback','rollback-idempotent']
    responses={}
    for s in stages:
        obj=get('api/'+s)
        assert obj['context']['reader']=='lab_reader' and obj['context']['can_write'] is False
        responses[s]=obj['responses']
    assert responses['before']==responses['dry-run']==responses['rollback']==responses['rollback-idempotent']
    assert responses['after']==responses['idempotent']
    total=sum(len(x) for x in responses.values())
    print(f'7 mapped originals, 3 replacements, 4 withdrawals, 568 untouched neighbors, {total} GETs, {controls["passed"]} negative cases, parallel idempotence OK')
    return {'mapping':data,'summary':report,'responses':responses,'seed':baseline,'public':pub}

if __name__=='__main__':
    if not __debug__:raise SystemExit('Run with assertions enabled')
    a=verify(Path(sys.argv[1]),'--write' in sys.argv)
    if '--compare' in sys.argv:
        b=verify(Path(sys.argv[-1]))
        for key,val in a.items():assert val==b[key],key
        assert load(Path(sys.argv[1])/'plan.json')['instance']!=load(Path(sys.argv[-1])/'plan.json')['instance']
        print('Independent cluster reproduced mapping, all GETs, artifact bindings and state comparisons.')

