"""Offline proof for two representative cases. Python stdlib only."""
import json,hashlib,zipfile,base64,gzip
from pathlib import Path
here=Path(__file__).resolve().parent
def read(p):return json.loads(p.read_text())
def bmk(d,aid):
    with zipfile.ZipFile(d/(str(aid)+'.zip')) as z:return json.loads(z.read(z.namelist()[0]))
out=[]
for pt in (439242,445010):
    d=here/str(pt);ptrow=read(d/'point.json');c=read(d/'chain.json');jobs=read(d/'jobs.json')
    assert int(ptrow['id'])==pt and c['source']['id']==c['raw']['run_id']==c['bmk']['run_id']
    assert c['source']['html_url']+'/attempts/3'==ptrow['run_url']
    assert jobs[0]['conclusion']=='failure' and jobs[-1]['conclusion']=='success'
    assert c['pr']['merge_commit_sha']==c['merge']['head_sha'] and c['app']['conclusion']=='success'
    assert 'bmk_'+c['raw']['artifact_name']==c['bmk']['artifact_name']
    for kind in ('raw','bmk'):
        item=c[kind];buf=(d/(str(item['artifact_id'])+'.zip')).read_bytes()
        assert hashlib.sha256(buf).hexdigest()==item['sha256']
        assert base64.b64encode(hashlib.md5(buf).digest()).decode()==item['md5Hash']
        if 'github' in item:assert item['github']['digest']=='sha256:'+item['sha256']
        with zipfile.ZipFile(d/(str(item['artifact_id'])+'.zip')) as z:assert z.testzip()==None
    rawid=c['raw']['artifact_id']
    with zipfile.ZipFile(d/(str(rawid)+'.zip')) as z:
        file=z.read('aiperf_artifacts/profile_export_aiperf.json');s=json.loads(file)
        log=z.read('aiperf_artifacts/logs/aiperf.log').decode(errors='replace')
    row=bmk(d,c['bmk']['artifact_id'])
    md=s['metadata'];m=ptrow['metrics'];lat=row['request_metrics']['latency']
    assert md['submission_valid'] is False and 'submission_valid' not in json.dumps(row)
    for raw,label in [('time_to_first_token','ttft'),('request_latency','e2el')]:
        for q in ['p50','p75','p90','p95']:
            x=s[raw][q]/1000
            val=lat[label][q]
            v=m[('median' if q=='p50' else q)+'_'+label]
            assert abs(x-val)<.00000501 and abs(val-v)<1e-9
    assert s['request_count']['avg']==row['num_requests_successful']
    assert jobs[0]['started_at'][:19]<s['start_time'][:19]<s['end_time'][:19]<jobs[0]['completed_at'][:19]
    assert all(row[k]==ptrow[k] for k in ('conc','image','framework','precision'))
    if pt==445010:
        assert row['recipe_fingerprint']==ptrow['recipe_fingerprint']
        siblings=read(d/'siblings.json')
        for aid,meta in siblings.items():
            assert meta['digest']=='sha256:'+hashlib.sha256((d/(aid+'.zip')).read_bytes()).hexdigest()
        complete=[r for r in bmk(d,11881350124) if r['conc']==24]
        assert complete==[bmk(d,11874035970),row]
        assert complete[0]['num_requests_successful']==2543 and complete[1]['num_requests_successful']==1
        app=(d/'app-job.txt').read_text()
        assert all(x in app for x in ('target: production','[445010]','conc=24 tput=0','38451594384','38788276037'))
        assert c['power']['digest']=='sha256:'+hashlib.sha256((d/'power.zip').read_bytes()).hexdigest()
        with zipfile.ZipFile(d/'power.zip') as z:report=json.loads(z.read('power-publication.json.verification.json'))
        receipt=next(x for x in report['telemetry']['points'] if x['benchmarkResultId']==pt)
        assert receipt['identity']['recipe_fingerprint']==row['recipe_fingerprint']
        assert md['submission_invalid_reasons']==['run_cancelled']
    else:
        assert 'TTFT=73.8%, inter-token latency=74.1%' in log
        assert md['submission_invalid_reasons']==['insufficient_profile_metric_coverage']
    out.append(dict(point=pt,member_sha256=hashlib.sha256(file).hexdigest(),valid=md['submission_valid'],
      reasons=md['submission_invalid_reasons'],start=s['start_time'],end=s['end_time'],n=row['num_requests_successful'],
      median_ttft=m['median_ttft'],tput_per_gpu=m['tput_per_gpu'],raw_job=jobs[0]['id'],app_run=c['app']['id']))
print(json.dumps(out,indent=2))
