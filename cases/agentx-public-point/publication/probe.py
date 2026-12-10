"""Causal probe on the archived profile. Run via reproduce.sh; no live services."""
from pathlib import Path
from types import SimpleNamespace
import copy, hashlib, json, os, sys, zipfile
from infx.bench.agentic.run import _score
from infx.results.agentic.validate_agentic_result import validate_result
archives, work = (Path(x).resolve() for x in sys.argv[1:])
with zipfile.ZipFile(archives / '15776675691.zip') as z:
    official = json.loads(z.read(z.namelist()[0]))
with zipfile.ZipFile(archives / '15774731626.zip') as z:
    raw = json.loads(z.read('aiperf_artifacts/profile_export_aiperf.json'))
    names = ['profile_export.jsonl','server_metrics_export.json','server_metrics_export.csv']
    extras = {n: z.read('aiperf_artifacts/'+n) for n in names}
assert raw['metadata']['submission_valid'] is True and raw['metadata']['scenario']=='agentx'
def digest(data):
    return hashlib.sha256(json.dumps(data,sort_keys=True,separators=(',',':')).encode()).hexdigest()
app_input={'official':official}
obs={'archived':{'valid':raw['metadata']['submission_valid'],'cancelled':raw['was_cancelled'],
    'request_count_avg':raw['request_count']['avg'],'completed_avg':raw['completed_request_count']['avg'],
    'error_avg':raw['error_request_count']['avg'],'context_overflow_avg':raw['context_overflow_count']['avg'],
    'aggregate_contains_flag':'submission_valid' in json.dumps(official)},'cases':[]}
env={'PATH':os.environ['PATH'],'PYTHONPATH':os.environ['PYTHONPATH'],'HOME':str(work),
     'HF_HUB_OFFLINE':'1','MPLBACKEND':'Agg','MPLCONFIGDIR':str(work/'mpl'),
     'GPU_COUNT':'8','TP':'8','EP_SIZE':'1','DP_ATTENTION':'false','CONC':'1','KV_OFFLOADING':'none',
     'MODEL_PREFIX':'glm5.3','FRAMEWORK':'sglang','PRECISION':'fp4','SPEC_DECODING':'mtp',
     'RUNNER_TYPE':official['hw'],'MODEL':official['model'],'IMAGE':official['image'],
     'RECIPE_FINGERPRINT':official['recipe_fingerprint'],'RESULT_FILENAME':'out'}
for key in ['original_true','false_only','false_with_reason','missing','error_rate_10pct','error_rate_11pct','replay_exit_7']:
    summary=copy.deepcopy(raw)
    if key.startswith('false'): summary['metadata']['submission_valid']=False
    if key=='false_with_reason': summary['metadata']['submission_invalid_reasons']=['unsafe_override']
    if key=='missing': summary['metadata'].pop('submission_valid')
    if key.startswith('error_rate'):
        errors=10 if key=='error_rate_10pct' else 11
        summary['request_count']['avg']=100-errors
        summary['completed_request_count']['avg']=100
        summary['error_request_count']['avg']=errors
    dst=work/key
    art=dst/'aiperf_artifacts';art.mkdir(parents=True)
    (art/'profile_export_aiperf.json').write_text(json.dumps(summary))
    for n,data in extras.items(): (art/n).write_bytes(data)
    issues=validate_result(art,.1)
    p=SimpleNamespace(result_dir=dst,output_dir=dst,result_filename='out',power='off',require_power=False,
                      required_metric_prefix=None,replay=SimpleNamespace(artifact_dir=art,concurrency=1))
    injected_rc=7 if key=='replay_exit_7' else 0
    rc=_score(p,sys.executable,{**env,'RESULT_DIR':str(dst),'AGENTIC_OUTPUT_DIR':str(dst)},injected_rc)
    assert (rc==0)==(key not in ('error_rate_11pct','replay_exit_7')),(key,rc)
    assert bool(issues)==(key=='error_rate_11pct')
    agg=json.loads((dst/'out.json').read_text())
    obs['cases'].append(dict(key=key,submission_valid=summary['metadata'].get('submission_valid'),
         validator_errors=issues,replay_exit=injected_rc,score_exit=rc,agg_sha256=digest(agg),
         contains_flag='submission_valid' in json.dumps(agg)))
    if key in ['original_true','false_only','false_with_reason','missing']: app_input[key]=agg
assert all(app_input[k]==app_input['original_true'] for k in ('false_only','false_with_reason','missing'))
(work/'producer.json').write_text(json.dumps(obs,indent=2))
(work/'app-input.json').write_text(json.dumps(app_input))
