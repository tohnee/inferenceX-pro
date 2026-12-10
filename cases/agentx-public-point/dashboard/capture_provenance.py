"""从 GitHub 公共元数据记录来源、触发运行及生产部署，用 git 对比相关源码。"""
from datetime import datetime, timezone
import argparse, json, pathlib, re, subprocess
SHA='6537736218358ea9a08d83cf951d5e4d5896fbf2'
WEB='3aa13aded9b8636c8c1ef3594f8a75303415ee7f'
DEPLOY=8302988420
def run(*cmd):
    return subprocess.check_output(cmd,text=True)
def api(path):
    return json.loads(run('gh','api','repos/SemiAnalysisAI/'+path))
def main(out,checkout):
    out.mkdir(exist_ok=False,parents=True)
    record={'utc':datetime.now(timezone.utc).isoformat()}
    for key,repo,id in [('source','InferenceX',47192298516),('trigger','InferenceX',47223955139),('ingest','InferenceX-app',47224036656)]:
        data=api(f'{repo}/actions/runs/{id}')
        record[key]={k:data[k] for k in ('id','html_url','run_attempt','name','display_title','head_sha','created_at','run_started_at','updated_at','conclusion')}
    assert record['ingest']['head_sha']==SHA
    def dep(rec):return {k:rec[k] for k in ('id','sha','created_at','environment','statuses_url')}
    api_url=f'InferenceX-app/deployments/{DEPLOY}'
    record['production']=dep(api(api_url))
    record['production_statuses']=[{k:d[k] for k in ('id','state','description','environment_url','created_at')} for d in api(api_url+'/statuses')]
    record['latest_production_at_capture']=dep(api('InferenceX-app/deployments?environment=Production&per_page=1')[0])
    assert record['production']['sha']==WEB
    log=run('gh','run','view','47224036656','-R','SemiAnalysisAI/InferenceX-app','--log')
    lines=[s for s in log.splitlines() if re.search(r'Z\s+(Run ID:|Reuse Meta:|Trigger Run:|Trigger Att:|Run URL:|Source run:)',s)]
    assert any('Trigger Run: 47223955139' in s for s in lines)
    (out/'ingest-excerpts.txt').write_text('\n'.join(lines)+'\n')
    files=['db/src/ingest-ci-run.ts','db/src/etl/workflow-run.ts','db/src/etl/agentic-v3-flatten.ts',
           'db/src/etl/benchmark-mapper.ts','db/src/etl/full-response-interactivity.ts',
           'app/src/lib/benchmarks/benchmark-transform.ts','app/src/lib/views-api/series.ts',
           'app/src/app/api/v1/views/inference/route.ts','db/src/etl/compute-request-timeline.ts',
           'db/src/queries/request-chart-data.ts','app/src/hooks/api/use-request-chart-data.ts',
           'app/src/components/inference/agentic-point/time-series-math.ts']
    record['blobs']={}
    for k in files:
        path='packages/'+k
        record['blobs'][path]={s:run('git','-C',str(checkout),'rev-parse',f'{s}:{path}').strip() for s in [SHA,WEB]}
    (out/'versions.json').write_text(json.dumps(record,ensure_ascii=False,indent=2)+'\n')
if __name__=='__main__':
    ap=argparse.ArgumentParser()
    ap.add_argument('output',type=pathlib.Path)
    ap.add_argument('--app',type=pathlib.Path,default=pathlib.Path(__file__).resolve().parents[3]/'InferenceX-app')
    opts=ap.parse_args()
    main(opts.output,opts.app)
