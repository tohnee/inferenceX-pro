"""Check the public artifact/point identity chain. Python 3.10+ stdlib.
Optional --extract writes a few selected artifacts, for easier inspection.
"""
from pathlib import Path
import json,io,zipfile,tarfile,sys,hashlib,re,subprocess
case=Path(__file__).resolve().parents[1]
ev=case/'evidence';ar=ev/'archives';ext=ev/'deployment'
def load(name):return json.loads((ev/name).read_bytes())
def sha(b):return hashlib.sha256(b).hexdigest()
def read(ident,member=None):
    with zipfile.ZipFile(ar/f'{ident}.zip') as z:
        if member is None:assert len(z.namelist())==1;member=z.namelist()[0]
        return z.read(member)
def saved(name,b):
    if isinstance(b,dict):b=(json.dumps(b,indent=2)+'\n').encode()
    if '--extract' in sys.argv:ext.mkdir(exist_ok=True);(ext/name).write_bytes(b)
    else:assert (ext/name).read_bytes()==b,name
def obj(ident,name=None):return json.loads(read(ident,name))
def verify():
    catalog={x['id']:x for x in [*load('github-artifacts.json')['artifacts'],load('golden-artifact.json')]}
    digest={}
    for ident in load('capture.json')['archives']:
        data=(ar/f'{ident}.zip').read_bytes();meta=catalog[ident]
        assert sha(data)==meta['digest'].split(':')[1] and len(data)==meta['size_in_bytes']
        assert meta['workflow_run']['id']==(41127067850 if ident==13016875583 else 47192298516)
        digest[ident]=dict(name=meta['name'],sha256=sha(data),bytes=len(data),expires_at=meta['expires_at'])
    event=obj(15776120695);agg=obj(15776675691);pub=load('point.json');plan=load('matrix-row.json')
    commit=load('github-commit.json');job=load('github-job.json');run=load('github-run.json')
    assert str(event['run_id'])==str(run['id'])==str(job['run_id'])=='47192298516'
    assert event['run_attempt']==job['run_attempt']==run['run_attempt']==agg['run_attempt']==1
    assert job['id']==event['github']['job_id']==144562129702
    assert event['versions']['inferencex_sha']==commit['sha'] and commit['parents'][1]['sha']==run['head_sha']
    assert job['conclusion']==run['conclusion']==event['outcome']=='success'
    assert str(pub['id'])=='448824' and '/47192298516/attempts/1' in pub['run_url']
    ident=pub['recipe_fingerprint']
    assert ident==plan['recipe-fingerprint']==event['recipe_fingerprint']==agg['recipe_fingerprint']
    stem=event['result_filename']
    for key in ('model','precision','conc','image','framework'):
        assert event[key]==agg[key]==plan[key]
    assert pub['model']==agg['infmax_model_prefix'] and pub['conc']==agg['conc'] and pub['image']==agg['image']
    assert catalog[15774731626]['name']=='agentic_'+stem and catalog[15776675691]['name']=='bmk_agentic_'+stem
    collective=obj(15783052658);assert [r for r in collective if r['recipe_fingerprint']==ident]==[agg]
    assert obj(15776205621,'LOGS/'+stem+'.json')==agg
    raw_id=15774731626;prefix='aiperf_artifacts/'
    summary=obj(raw_id,prefix+'profile_export_aiperf.json')
    assert summary['aiperf_version']==event['versions']['agentx_harness']=='1.0.14'
    assert summary['metadata']['submission_valid'] is True
    assert 'submission_valid' not in json.dumps(agg) and 'submission_valid' not in json.dumps(pub)
    assert sha((ev/'benchmarks-response.json').read_bytes())==load('capture.json')['api_sha256']
    api=[x for x in load('benchmarks-response.json') if x.get('run_url')==pub['run_url']]
    peers=load('peer-summaries.json')
    assert len(api)==len(collective)==len(peers)==10
    peer_match=[]
    for x in sorted(api,key=lambda r:r['conc']):
        conc=x['conc'];group=[g for g in collective if g['conc']==conc];other=[z for z in peers if f'_conc{conc}_' in z['artifact_name']]
        assert len(group)==len(other)==1
        g=group[0];z=other[0]
        assert g['recipe_fingerprint']==x['recipe_fingerprint'] and z['archive_digest']==catalog[z['artifact_id']]['digest']
        if z['artifact_id'] in (raw_id,15776674279):
            assert sha(read(z['artifact_id'],z['member']))==z['member_sha256']
        assert x['metrics']['p90_itl']==g['request_metrics']['latency']['full_response_itl']['p90']
        peer_match.append(dict(id=x['id'],conc=conc,raw=z['artifact_id'],valid=z['metadata'].get('submission_valid'),content=g['request_metrics']['latency']['itl']['p90'],full=x['metrics']['p90_itl']))
    assert obj(15775578673)==next(r for r in collective if r['conc']==25)
    saved('aggregate.json',read(15776675691));saved('job-event.json',read(15776120695))
    saved('harness-summary.json',read(raw_id,prefix+'profile_export_aiperf.json'))
    saved('benchmark-command.txt',read(raw_id,'benchmark_command.txt'))
    saved('golden-al.yaml',read(13016875583))
    with tarfile.open(fileobj=io.BytesIO(read(15774796380,'srt-single-node-logs.tar.gz')),mode='r:gz') as t:
        def get(path):return t.extractfile('./'+path).read()
        matched={}
        for member in (prefix+'profile_export.jsonl',prefix+'profile_export_aiperf.json', 'benchmark_command.txt'):
            d=get('logs/agentic/'+member);assert d==read(raw_id,member);matched[member]=sha(d)
        assert json.loads(get('logs/'+stem+'.json'))==agg
        fp=json.loads(get('logs/fingerprint_agg_w0.json'))
        assert len(fp['gpu']['gpus'])==8==agg['num_gpus']==agg['tp']==event['topology']['gpu_count']==pub['power_audit']['observed_gpu_count']
        assert all(v['name']=='NVIDIA B300 SXM6 AC' for v in fp['gpu']['gpus'])
        config=get('config.yaml');revision=fp['model']['hf_revision']
        assert revision.encode() in config and pub['image'].encode() in config and b'SGLANG_SIMULATE_ACC_LEN:' in config
        assert fp['env']['SGLANG_SIMULATE_ACC_LEN']=='2.94' and event['golden_acceptance_length']==2.94
        saved('resolved-config.yaml',config)
        saved('hardware.json',{k:fp[k] for k in ('gpu','model','frameworks','cuda_version','nccl_version','python_version')})
        lines=get('logs/sweep_16763.log').decode().splitlines()
        cmd=next(l for l in lines if 'Command: python3 -m sglang.launch_server' in l)
        env=next(l for l in lines if 'SGLANG_SIMULATE_ACC_LEN=' in l)
        saved('server-launch.txt',(cmd+'\n'+' '.join(re.findall(r'SGLANG_SIMULATE_\w+=[^ ]+',env))+'\n').encode())
    repo=case.parents[1]/'InferenceX';primary=commit['sha']
    goldenpath='inferencex-e2e/infx/golden_al_distribution/glm-5.3-nvfp4__mtp__native__default-default.yaml'
    golden=subprocess.check_output(['git','-C',repo,'show',primary+':'+goldenpath])
    assert golden.partition(b'\n')[2].strip()==read(13016875583).strip()
    recipe=subprocess.check_output(['git','-C',repo,'show',primary+':inferencex-e2e/'+plan['srt-recipe']])
    saved('source-recipe.yaml',recipe)
    return dict(verified=True,archive_integrity=digest,match_in_server_tar=matched,aggregate_matches=['individual','server tar','power audit','results_bmk'],point=pub['id'],recipe=ident,tested_commit=primary,pr_head=run['head_sha'],model_revision=revision,peers=peer_match)
if __name__=='__main__':print(json.dumps(verify(),indent=2))
