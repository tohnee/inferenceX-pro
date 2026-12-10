"""保存公开端点的原始响应和与图表对应的行。默认输出到新建的复查目录。"""
import argparse
import concurrent.futures
import datetime
import hashlib
import json
import math
import pathlib
import subprocess
import tempfile
import urllib.parse

BASE = 'https://inferencex.semianalysis.com'
RUN = 47192298516
IDS = (448824, 448827)
ROOT = pathlib.Path(__file__).resolve().parent
VIEW = {'model':'GLM-5.3', 'scenario':'agentic-traces', 'metric':'y_tpPerGpu',
        'runId':RUN, 'gpus':'b300','best':'false','optimal':'false'}
RAW = {'model':'GLM-5.3', 'runId':RUN, 'exactRun':'true'}
URLS = {k: BASE + '/api/v1/' + path + '?' + urllib.parse.urlencode(params) for k,path,params in (
    ('raw', 'benchmarks', RAW), ('view-speed','views/inference',VIEW),
    ('view-ttft','views/inference',{**VIEW,'xmode':'ttft'}),
    ('view-output','views/inference',{**VIEW,'metric':'y_outputTputPerGpu'}),
    ('trace','trace-availability',{'ids':','.join(map(str,IDS))}),
    ('log','log-availability',{'ids':','.join(map(str,IDS))}),
    ('current-explicit','views/inference',{k:v for k,v in VIEW.items() if k!='runId'}),
    ('current-best','views/inference',{k:v for k,v in VIEW.items() if k not in {'runId','best'}})
)}
def dump(f,obj):
    f.write_text(json.dumps(obj,ensure_ascii=False,indent=2,allow_nan=False)+'\n')
def dig(data): return hashlib.sha256(data).hexdigest()
def utc():return datetime.datetime.now(datetime.timezone.utc).isoformat()
def capture(directory):
    directory.mkdir(parents=True,exist_ok=False)
    def get(name):
        with tempfile.TemporaryDirectory() as temp:
            headers=pathlib.Path(temp)/'headers'
            start=utc()
            result=subprocess.run(['curl','-fLsS','--retry','2','--max-time','60','-D',str(headers),URLS[name]],check=True,stdout=subprocess.PIPE)
            selected={}
            for line in headers.read_text().splitlines():
                k,_,v=line.partition(':')
                if k.lower() in {'date','etag','content-type','cache-control','age','x-vercel-cache','last-modified'}:
                    selected[k.lower()]=v.strip()
            payload=result.stdout
            json.loads(payload)
            (directory/(name+'.json')).write_bytes(payload)
            return {'url':URLS[name],'startedUtc':start,'receivedUtc':utc(),
                    'sha256':dig(payload),'bytes':len(payload),'headers':selected}
    with concurrent.futures.ThreadPoolExecutor(max_workers=3) as pool:
        manifest=dict(zip(URLS,pool.map(get,URLS)))
    dump(directory/'http.json',manifest)
def read_json(path): return json.loads(path.read_bytes())
def points(response):
    return [p for s in response['series'] for p in s['points']]
def only(rows, id):
    found=[row for row in rows if int(row['id'])==id]
    assert len(found)==1,(id,len(found))
    return found[0]
def verify(d):
    manifest=read_json(d/'http.json')
    data={}
    for k in URLS:
        f=d/(k+'.json')
        assert dig(f.read_bytes())==manifest[k]['sha256'], k
        assert URLS[k]==manifest[k]['url'],k
        data[k]=read_json(f)
    x=data['view-speed']['xAxis']
    assert x['field']=='p90_intvty' and x['statistic']=='p90'
    assert data['view-ttft']['xAxis']['field']=='p90_ttft'
    out={'xAxis':x,'params':data['view-speed']['params'],'points':[]}
    for id in IDS:
        s=only(data['raw'],id)
        m=s['metrics']
        baseline=ROOT.parent/'evidence'/('point.json' if id==448824 else 'contrast-point.json')
        if baseline.exists():
            other=read_json(baseline)
            for field in ('id','run_url','recipe_fingerprint','conc','metrics'):
                assert s[field]==other[field],field
        p=only(points(data['view-speed']),id)
        t=only(points(data['view-ttft']),id)
        o=only(points(data['view-output']),id)
        assert p['runId']==RUN and p['concurrency']==s['conc']
        assert m['p90_itl']==m['p90_full_response_itl']
        assert p['x']==1/m['p90_full_response_itl']==m['p90_intvty']
        assert p['y']==m['tput_per_gpu']
        assert t['x']==m['p90_ttft']
        assert o['y']==m['output_tput_per_gpu']
        assert not math.isclose(p['x'],m['p90_full_response_intvty'],abs_tol=0.00001)
        item={'id':id,'view':p,'ttftP90':t['x'],'outputPerGpu':o['y'],
              'itlP90':m['p90_full_response_itl'],'fullResponseSpeedStored':m['p90_full_response_intvty'],
              'speedFromRoundedItl':p['x'],'deltaSpeed':p['x']-m['p90_full_response_intvty'],
              'traceAvailable':data['trace'].get(str(id)),'logAvailable':data['log'].get(str(id)),
              'submissionValidInRaw':'submission_valid' in s or 'submission_valid' in m}
        for k in ('current-explicit','current-best'):
            item[k]=any(int(q['id'])==id for q in points(data[k]))
        if id==448827:
            item['contentItlCounterfactual']=1/0.01139
            assert not math.isclose(p['x'],1/0.01139)
        out['points'].append(item)
    return out
def main():
    ap=argparse.ArgumentParser()
    ap.add_argument('directory',type=pathlib.Path)
    ap.add_argument('--offline',action='store_true')
    opts=ap.parse_args()
    if not opts.offline:capture(opts.directory)
    out=verify(opts.directory)
    if not opts.offline:dump(opts.directory/'selected.json',out)
    print(json.dumps(out,ensure_ascii=False,indent=2))
if __name__=='__main__':main()
