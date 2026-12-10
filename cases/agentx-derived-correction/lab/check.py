"""Cross-check the plan against raw recomputation, SQL writes and eight committed DB states."""
import argparse
import csv
import io
from pathlib import Path
from plan import csv_text
from state import CASE, STAGES, POINTS, delta, load, check as check_state, save

BASE=CASE/"evidence"
MISSING="<absent>"
GOOD={"pristine","after","repeat","reingest"}


def verify(out):
    state=check_state(out)
    assert not state["rollback_diff"]
    assert not state["stages"]["reingest"]["logical"]
    for s in ("after","rollback"):
        assert state["stages"][s]["physical"]==["benchmark_results"]
    plan=load(out/'plan.json')
    assert csv_text(plan)==(out/'dry-run.csv').read_text()
    expected=load(CASE/'identity/expected.json')
    oracle=load(CASE.parent/'agentx-ingest-idempotence/oracle/values.json')
    identities=load(out/"identity.json")
    rows={s:load(out/"state"/f"{s}-rows.json") for s in STAGES}
    operations=load(out/'events.json')
    assert {str(op['id']) for op in operations}==POINTS
    assert {str(e["point_id"]) for e in plan["entries"]}==POINTS
    assert len(plan['entries'])==3
    fields,points=[],[]
    for entry in plan['entries']:
        key=str(entry["point_id"])
        before=rows['before'][key]
        target=rows['pristine'][key]
        source=expected[key]
        binding=entry['binding']
        for prop in ('source_sha256','profile_sha256','server_metrics_sha256','primary_log_sha256'):
            assert binding[prop]==identities[key][prop]==source[prop]
        assert target['agentx_source_sha256']==source['source_sha256']
        assert identities[key]['fields']==source['fields']
        for prop in ("trace_replay_id","server_log_id"):
            assert binding[prop]==identities[key][prop]==target[prop]
        wanted=delta(before['metrics'],target['metrics'])
        assert set(wanted)==set(source["fields"])=={f["field"] for f in entry["fields"]}
        assert len(wanted)==len(entry["fields"])
        for s in STAGES:
            actual=rows[s][key]['metrics']
            bad=sorted(k for k,v in oracle[key].items() if actual.get(k,MISSING)!=v['value'])
            assert bad==([] if s in GOOD else wanted)
        records=[op for op in operations if op['id']==int(key)]
        for s in STAGES[1:]:
            writes=[op for op in records if op['phase']==s]
            if s in ('dry-run','repeat','rollback-repeat'):
                assert not writes
            else:
                op,=writes
                assert op['op']=='UPDATE' and op['same_other_columns']
                assert op['fields']==([] if s=='reingest' else wanted)
        for stage in ('pristine','before','reingest'):
            ingest=load(out/'ingest'/f'{stage}-{key}.json')
            assert ingest['row']==rows[stage][key]
            decision,=ingest['receipt']['agenticSubmissions']
            assert decision['agentx_source_sha256']==source['source_sha256']
            assert decision['decision']=='written' and decision['submission_valid'] is True
            assert set(ingest['zip_ids'])=={source[k] for k in ('raw_artifact_id','aggregate_artifact_id','log_artifact_id')}
            assert not any(ingest['exit_codes'].values())
        for f in entry["fields"]:
            k=f['field']
            assert f["before_present"]==(k in before['metrics'])
            assert f['before']==before['metrics'].get(k)
            assert f['after_present'] and f['after']==target['metrics'][k]==source['fields'][k]==oracle[key][k]['value']
            fields.append(dict(point_id=key,field=k,action="replace" if f['before_present'] else 'add',
                 before_present=f['before_present'],plan_before=f["before"] if f['before_present'] else MISSING,
                 plan_after=f['after'],oracle=oracle[key][k]['value'],policy=oracle[key][k]['policy'],
                 **{s:rows[s][key]['metrics'].get(k,MISSING) for s in STAGES}))
        ref=load(CASE.parent/'agentx-ingest-idempotence/replay/before'/f'{key}-repeat.json')['aggregate_ref']
        points.append(dict(point_id=key,source_run_id=source['source_run_id'],
                           upload_attempt=ref['upload']['attempt'],workflow_attempt=source['run_attempt'],
                           raw=source['raw_artifact_id'],aggregate=source['aggregate_artifact_id'],
                           log=source['log_artifact_id'],trace_replay_id=binding['trace_replay_id'],
                           server_log_id=binding['server_log_id'],source_sha256=source['source_sha256'],
                           added=sum(not f['before_present'] for f in entry["fields"]),
                           replaced=sum(f['before_present'] for f in entry["fields"]),
                           fields_before=len(before['metrics']),fields_after=len(target['metrics']),
                           oracle_count=len(oracle[key])))
    assert len(fields)==37 and sum(r['action']=='add' for r in fields)==20
    for s in ("after","rollback"):
        writes=[op for op in operations if op["phase"]==s]
        assert len(writes)==3 and len({op['tx'] for op in writes})==1
    journal=load(out/'journal.json')
    assert [ev['operation'] for ev in journal['events']]==['apply','rollback']
    assert journal['state']=='before'
    for stage in ('apply','repeat','rollback','rollback-repeat'):
        op=load(out/(stage+'.json'))
        assert op['plan_sha256']==journal['plan_sha256']
        expected=(0,0,'noop') if 'repeat' in stage else (3,37,'changed')
        assert (op["changed_rows"],op["changed_fields"],op['status'])==expected
    return {"fields":fields,"points":points}


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('directory',type=Path,nargs='?',default=BASE)
    parser.add_argument('--write',action='store_true')
    args=parser.parse_args()
    out=args.directory
    for name,rows in verify(out).items():
        buf=io.StringIO()
        writer=csv.DictWriter(buf,fieldnames=list(rows[0]),lineterminator='\n')
        writer.writeheader()
        writer.writerows(rows)
        path=(out if args.write else BASE)/(name+'.csv')
        if args.write:
            path.write_text(buf.getvalue())
        else:
            assert path.read_text()==buf.getvalue()
    print('Verified planned delta, 8 actual states, 241 independently computed values and all committed target writes')


if __name__=='__main__':
    if not __debug__:
        raise ValueError("Assertions required")
    main()
