"""Compare independently rerun queries, write receipts and chart projections with saved evidence."""
import gzip
import json
from pathlib import Path
import sys
ROOT=Path(__file__).resolve().parents[1]
def ordered(rows):
    return sorted(rows,key=lambda x:(x['mode'],x['id'],x['state']))
def read(p):
    if p.name=='receipts.jsonl.gz':
        return ordered(list(map(json.loads,gzip.open(p))))
    data=json.loads(gzip.decompress(p.read_bytes()) if p.name.endswith('.gz') else p.read_bytes())
    return ordered(data) if p.name=='trials.json' else data

def verify_populated(v,r):
    a,b=r['first'],r['second']
    assert r['id']==439301 and r['version']==v
    assert r['tuple_updated']==(v=='before')
    assert a['local_id']==b['local_id'] and a['completed']==b['completed']==130 and a['throughput']==b['throughput']==778.46172
    assert r['second_receipt']['errors']==[]
    if v=='before':
        assert (a['transaction'],a['tuple'])!=(b['transaction'],b['tuple'])
    else:
        assert a==b
        orig,batch=r['second_receipt']['agenticSubmissions']
        assert orig['submission_valid'] is False and orig['decision']=='submission_invalid'
        assert orig['submission_invalid_reasons']==['insufficient_profile_metric_coverage']
        assert batch['submission_valid'] is None and batch['decision']=='covered_by_per_job'
        assert orig['sha256']==batch['sha256']

def compare(tmp):
    for version in ('before','after'):
        name=f'populated-{version}.json'
        verify_populated(version,read(ROOT/'checks'/name))
        if tmp:
            check=read(tmp/name)
            verify_populated(version,check)
            assert check['second_receipt']==read(ROOT/'checks'/name)['second_receipt']
            expected=ROOT/'regression'/version
            names=sorted(p.name for p in (tmp/version).glob('*') if p.name.endswith(('.json','.gz')))
            assert 'receipts.jsonl.gz' in names and 'trials.json' in names
            for name in names:
                assert read(tmp/version/name)==read(expected/name),(version,name)
            print(version, len(read(expected/'trials.json')),'point-level comparisons, matched',len(names),'result/receipt files')
    print('Nonempty database assertions passed')
    if tmp:
        for name in ('outcomes.json','projections.json.gz','sets.json.gz'):
            assert read(tmp/'frontier'/name)==read(ROOT/'frontier'/name),name
        assert read(tmp/'gcs/outcomes.json')==read(ROOT/'optional-gcs/outcomes.json')
        print('All chart projections and GCS outcomes matched')
if __name__=='__main__':compare(Path(sys.argv[1]) if len(sys.argv)>1 else None)
