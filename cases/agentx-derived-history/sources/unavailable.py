"""Check the public Actions inventory for each explicitly named repo and for InferenceX if unspecified."""
from members import *
from urllib.parse import urlparse
def probe(a):
    repo=a['repo'];run=a['run'];url=f'https://api.github.com/repos/{repo}/actions/runs/{run}/artifacts?per_page=100'
    try:
        r=get(url,gh.headers())
        items=r.json()
        return dict(id=a['artifact_id'],url=url,total=items['total_count'],agentic=sum(v['name'].startswith('agentic_') for v in items['artifacts']))
    except ValueError as e:
        return dict(id=a['artifact_id'],url=url,error=str(e) if str(e).startswith('http_') else 'not_json')
if __name__=='__main__':
    sys.path.insert(0,str(ROOT/'scan'));from model import build
    pts,*_=build();jobs={}
    for p in pts:
        if p['raw'] or not str(p['run']).isdigit():continue
        repo='/'.join(urlparse(p['run_url'] or '').path.split('/')[1:3]) or 'SemiAnalysisAI/InferenceX'
        assert repo in ('SemiAnalysisAI/InferenceX','SemiAnalysisAI/InferenceX-Private-TPU','NVIDIA/nv-perf-sa-review')
        jobs[p['run']]=dict(artifact_id=p['run'],repo=repo,run=p['run'])
    collect(HERE/'unavailable.jsonl.gz',list(jobs.values()),probe,6)
