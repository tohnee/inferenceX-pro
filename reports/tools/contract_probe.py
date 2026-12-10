"""Offline interface experiment. Python 3.11+ and Bun. Only writes to a temporary directory."""
import json, sys, tempfile, os, shutil, subprocess, statistics, math
from pathlib import Path
root=Path(sys.argv[1]).resolve()
samples=root/'agentx-harness/tests/unit/plot/fixtures'
mock=len(sys.argv)>3
if mock:samples=Path(sys.argv[3]).resolve()
results=[]
def value(r,key):return r['metrics'][key]['value']
def check(x,y):assert math.isclose(x,y,rel_tol=1e-12,abs_tol=0.00000501),(x,y)
with tempfile.TemporaryDirectory() as td:
    td=Path(td)
    pk=root/'InferenceX-app/packages'
    shutil.copytree(pk/'db/src',td/'src')
    modules=Path(sys.argv[2]).resolve() if len(sys.argv)>2 else pk/"db/node_modules"
    (td/"node_modules").mkdir()
    for child in modules.iterdir():
        if child.name!="@semianalysisai":(td/"node_modules"/child.name).symlink_to(child.resolve())

    dest=td/'node_modules/@semianalysisai/inferencex-constants'
    shutil.copytree(pk/'constants/src',dest/'src')
    shutil.copy(pk/'constants/package.json',dest)
    (td/'probe.ts').write_text("""
import {mapBenchmarkRow} from './src/etl/benchmark-mapper';
import {createSkipTracker} from './src/etl/skip-tracker';
import {fullResponseMetricsFromProfile} from './src/etl/full-response-interactivity';
const agg=await Bun.file("out.json").json(), tracker=createSkipTracker();
const mapped=mapBenchmarkRow(agg,tracker);
if(!mapped)throw Error(JSON.stringify(tracker.skips));
const zero=mapBenchmarkRow({...agg,num_requests_successful:0},tracker);
if(zero!==null || tracker.skips.failedRun!==1) throw Error('zero success case');
const extra={...agg,request_metrics:{...agg.request_metrics,latency:{...agg.request_metrics.latency,full_response_itl:{mean:0.04}}}};
const partial=mapBenchmarkRow(extra,tracker)!.metrics;
if(partial.mean_itl!==0.04 || partial.mean_intvty!==25 || partial.median_itl!==undefined)throw Error('partial metrics');
const fix=fullResponseMetricsFromProfile(await Bun.file('aiperf_artifacts/profile_export.jsonl').text());
console.log(JSON.stringify({mapped,fix}));
""")
    artifact=td/'aiperf_artifacts';artifact.mkdir()
    for file in sorted(samples.rglob('profile_export.jsonl')):
        records=[json.loads(s) for s in file.read_text().splitlines() if s.strip()]
        n_raw=len(records)
        if mock:records=[r for r in records if r['metadata']['benchmark_phase']=='profiling']
        assert all(not r.get('error') and r['metadata']['benchmark_phase']=='profiling' for r in records)
        aggregate=file.with_name('profile_export_aiperf.json')
        for src in (file,aggregate):shutil.copy(src,artifact)
        env=dict(PATH=os.environ['PATH'],HOME=str(td),PYTHONDONTWRITEBYTECODE='1',PYTHONPATH=str(root/'InferenceX/inferencex-e2e'),RESULT_DIR=str(td),RESULT_FILENAME='out',GPU_COUNT='2',KV_OFFLOADING='none',TP='2',CONC='1' if mock else file.parent.name[-1],RUNNER_TYPE='h200-nv',MODEL_PREFIX='dsr1',FRAMEWORK='vllm',PRECISION='fp8')
        subprocess.run([sys.executable,'-m','infx.results.agentic.process_agentic_result'],cwd=td,env=env,check=True,stdout=subprocess.DEVNULL)
        agg=json.loads((td/'out.json').read_text()); nested=agg['request_metrics'];n=len(records)
        assert agg['num_requests_total']==n_raw and agg['num_requests_successful']==n
        ans=json.loads(subprocess.check_output(['bun','--no-install','probe.ts'],cwd=td,env=env))
        mapped=ans['mapped'];metrics=mapped['metrics']
        assert mapped['benchmarkType']=='agentic_traces' and mapped['isl'] is None and mapped['osl'] is None
        assert mapped['conc']==int(env['CONC'])
        duration=(max(r['metadata']['request_end_ns'] for r in records)-min(r['metadata']['request_start_ns'] for r in records))/1e9
        ttft=[value(r,'time_to_first_token')/1e3 for r in records]
        itl=[value(r,'inter_token_latency')/1e3 for r in records]
        output=sum(value(r,'output_sequence_length') for r in records)
        raw_itl=itl
        if mock:itl=[value(r,'full_response_inter_token_latency')/1000 for r in records]
        independent={'median_ttft':statistics.median(ttft),'p95_ttft':statistics.quantiles(ttft,n=100,method='inclusive')[94],'mean_itl':statistics.mean(itl),'duration_seconds':duration,'output_tput_tps':output/duration,'output_tput_per_gpu':output/duration/2}
        for key,v in independent.items():check(metrics[key],v)
        check(metrics['mean_intvty'],1/metrics['mean_itl'])
        check(nested['latency']['intvty']['mean'],1/statistics.mean(raw_itl))
        full=[((r['metadata']['request_end_ns']-r['metadata']['request_start_ns'])/1e9-value(r,'time_to_first_token')/1000)/(value(r,'output_sequence_length')-1) for r in records]
        check(ans['fix']['mean_itl'],statistics.mean(itl if mock else full))
        results.append(dict(sample=str(file.relative_to(samples)),input_rows=n,summary_request_count=json.loads(aggregate.read_text())['request_count']['avg'],independent=independent,db_params={k:metrics[k] for k in independent},producer_intvty=nested['latency']['intvty']['mean'],mapped_intvty=metrics['mean_intvty'],reconstructed_intvty=ans['fix']['mean_intvty']))
        if mock:
            valid=json.loads(aggregate.read_text())['metadata']['submission_valid']
            assert valid is False and 'submission_valid' not in json.dumps(agg) and 'submission_valid' not in json.dumps(mapped)
            results[-1].update(raw_rows=n_raw,accounting=agg['request_accounting'],harness_valid=valid,validity_preserved=False,producer_itl=nested['latency']['itl']['mean'],full_response_itl=nested['latency']['full_response_itl']['mean'])
assert len(results)==(1 if mock else 3)
print(json.dumps(results,indent=2))
