"""Read the public request trajectories linked by each published ID."""
from members import *

BASE='https://inferencex.semianalysis.com/api/v1/'
def fetch(point,route):
    url=BASE+route+'?id='+str(int(point))
    for _ in range(4):
        r=get(url,{})
        if r.status_code==200:return r.content
        url=r.headers['Location']
        assert url.startswith('https://')
    raise ValueError()

def save(item):
    id=item['artifact_id']
    f=work/f'{id}.gz'
    if f.exists():return dict(id=id)
    b=fetch(id,'request-timeline')
    if b[:2]!=b'\x1f\x8b':b=gzip.compress(b,compresslevel=1,mtime=0)
    tmp=f.with_suffix('.tmp')
    tmp.write_bytes(b);tmp.replace(f)
    return dict(id=id)

if __name__=='__main__':
    work=Path(sys.argv[1]);work.mkdir(exist_ok=True,parents=True)
    ids=[dict(artifact_id=x['id']) for x in lines(ROOT/'population/points.jsonl')]
    collect(work/'status.jsonl.gz',ids,save,17)
