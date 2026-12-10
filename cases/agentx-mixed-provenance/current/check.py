"""Check both what broke and the precise scope of the guard. Build point and event ledgers."""
import csv,io,json,sys
from pathlib import Path
HERE=Path(__file__).resolve().parent
IDS=('439242','440062','445010')
# Triples are in the order metrics, profile, primary log. '-' is no attached data.
EXPECTED={'fresh':('BBB','BBB'), 'existing-invalid':('BAA','AAA'),
          'existing-invalid-batch':('BAA','AAA'),'late-unknown':('ABB','BBB'),
          'late-invalid':('BBB','BBB'),'repeat':('BBB','BBB'),
          'upgrade-repeat':('BBB','BBB'),'already-mixed':('BBB','ABB'),
          'missing-links':('BBB','BBB'),'unknown-to-complete':('BBB','A--'),
          'rollup-only':('ABB','BBB')}
DENIED={'existing-invalid','existing-invalid-batch','late-unknown','upgrade-repeat','already-mixed','unknown-to-complete','rollup-only'}
def load(p):return json.loads(p.read_bytes())
def triple(state):return ''.join(v or '-' for v in state['sources']) if state else '---'
def csvbytes(rows):
    f=io.StringIO(newline='')
    w=csv.DictWriter(f,list(rows[0]));w.writeheader();w.writerows(rows)
    return f.getvalue().encode()
def verify(path,record=False):
    rows=[];events=[];neighbors={};metric_changes={};counters={}
    for idx,version in enumerate(['previous','fixed']):
        d=path/version
        count=mixed=target_conflicts=cli=0
        for scenario,result in EXPECTED.items():
            for p in IDS if scenario!='rollup-only' else ['445010']:
                case=load(d/f'{p}-{scenario}.json')
                stages=case['stages']
                assert (case['point'],case['scenario'])==(p,scenario)
                assert [item['valid'] for item in case['catalog'].values()]==[False,True]
                last=stages[-1]
                expected=result[idx]
                result3=triple(last['state'])
                assert result3==expected,(version,p,scenario,expected,result3)
                if scenario=='already-mixed':assert triple(stages[-2]['state'])=='ABB'
                for n,s in enumerate(stages):
                    assert not any(s['exit_codes'].values()) and not s['receipt']['errors'],(p,version,scenario)
                    cli+=1
                    for event in s['events']:
                        before=event['old_state'];after=event['new_state']
                        if version=='fixed' and s['implementation']=='app':
                            assert not after['mixed'],(p,scenario,event)
                        events.append(dict(version=version,point=p,case=scenario,stage=n+1,
                           input=s['input'],implementation=s['implementation'],seq=event['seq'],tx=event['tx'],
                           kind=event['op'],old=triple(before),new=triple(after),mixed=after['mixed'],
                           completed=after['completed'],tput=after['throughput'],sql=event['query'].strip()))
                    if s['input']=='batch':
                        data=(s['row_count'],s['neighbors_sha256'])
                        assert data[0]=={'439242':5,'440062':7,'445010':9}[p]
                        if p in neighbors:assert neighbors[p]==data,(p,version,scenario)
                        else:neighbors[p]=data
                conflicts=[e for e in last['receipt']['agenticSubmissions'] if e['decision']=='source_conflict']
                assert bool(conflicts)==(idx==1 and scenario in DENIED),(p,scenario,version)
                if conflicts:
                    assert last['receipt']['warnings']
                    assert not last['events'],(p,scenario)
                    assert last['db_provenance']==stages[-2]['db_provenance']
                    assert last['state']==stages[-2]['state']
                    target_conflicts+=1
                if idx==1 and scenario in ('fresh','repeat','missing-links'):
                    assert len(last['db_provenance']['source_sha256'])==64
                if scenario=='repeat':
                    assert all(last['state'][k]==stages[0]['state'][k] for k in ('point_id','trace_id','log_id'))
                    diff=last['metrics_changed']
                    if p in metric_changes:assert diff==metric_changes[p]
                    else:metric_changes[p]=diff
                if scenario=='missing-links':
                    assert last['state']['trace_id']!=stages[0]['state']['trace_id']
                    assert last['state']['log_id']!=stages[0]['state']['log_id']
                first=next((e for e in last['events'] if e['new_state']['mixed']),None)
                mixed+=int(bool(first))
                rows.append(dict(version=version,point=p,scenario=scenario,
                  prior=triple(stages[-2]['state'] if len(stages)>1 else None) if scenario!='missing-links' else 'B--',
                  final=result3,first_mixed_in_last_write=first['seq'] if first else '',
                  completed=last['state']['completed'],tput=last['state']['throughput'],
                  warnings=len(last['receipt']['warnings']),source_conflict=bool(conflicts),
                  postcheck=last['exit_codes']['check-writes'],rows=last['row_count']))
                count+=1
        race=load(d/'race.json')
        assert 'insert into benchmark_results' in race['blocked_statement'].lower()
        assert triple(race['final'])==('BBB' if idx else 'ABB')
        assert any(e['new_state']['mixed'] for e in race['events'])==(idx==0)
        if idx:assert race['writers'][1]['receipt']['agenticSubmissions'][0]['decision']=='source_conflict'
        assert count==31 and mixed==(0 if idx else 10)
        counters[version]=dict(cases=count,cli_runs=cli,final_write_produced_mix=mixed,
                refused_cases=target_conflicts,competing_writers=2,race=triple(race['final']))
    summary=dict(counts=counters,neighbor_counts={k:v[0]-1 for k,v in neighbors.items()},
                 same_source_metric_changes=metric_changes)
    if record:
        (path/'summary.json').write_text(json.dumps(summary,indent=2)+'\n')
        (path/'matrix.csv').write_bytes(csvbytes(rows))
        (path/'events.csv').write_bytes(csvbytes(events))
    elif path==HERE:
        assert load(path/'summary.json')==summary
        assert (path/'matrix.csv').read_bytes()==csvbytes(rows)
        assert (path/'events.csv').read_bytes()==csvbytes(events)
    print(json.dumps(counters))
    return summary
if __name__=='__main__':
    if not __debug__:raise SystemExit('Run with assertions enabled')
    v=verify(HERE,'--write' in sys.argv)
    if '--compare' in sys.argv:assert verify(Path(sys.argv[-1]))==v

