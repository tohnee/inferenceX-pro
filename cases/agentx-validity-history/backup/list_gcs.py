"""Enumerate public Google Cloud Storage artifact metadata. No auth or GitHub calls."""
from __future__ import annotations
import argparse,datetime as dt,gzip,json,threading,re,time,random,os
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import requests
HERE=Path(__file__).resolve().parent
BUCKET='inferencemax-gha-backup'
LIST=f'https://storage.googleapis.com/storage/v1/b/{BUCKET}/o'
URL=f'https://storage.googleapis.com/{BUCKET}/'
META='items(name,size,generation,md5Hash,crc32c),nextPageToken'
GLOB='**/artifacts/{agentic_,bmk_agentic_}*.zip'
local=threading.local()
def get(url,**kw):
    if not hasattr(local,'s'):local.s=requests.Session()
    for i in range(5):
        try:
            res=local.s.get(url,timeout=(10,45),**kw)
            res.raise_for_status()
            return res
        except requests.exceptions.RequestException as e:
            if i==4 or (e.response is not None and e.response.status_code in (400,403,404,416)):raise
            time.sleep(0.4*2**i+random.random())
def write_gz(path,lines):
    pending=path.with_suffix('.tmp')
    with gzip.open(pending,'wt',encoding='utf8') as f:
        for line in lines: f.write(json.dumps(line,ensure_ascii=False,separators=(',',':'))+'\n')
    pending.replace(path)
def page(prefix,params=None):
    args={'prefix':prefix,'fields':META,'maxResults':'1000','matchGlob':GLOB}
    if params:args.update(params)
    while True:
        data=get(LIST,params=args).json()
        yield from data.get('items',[])
        if not data.get('nextPageToken'):break
        args['pageToken']=data['nextPageToken']
def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--start',default='2026-07-01');parser.add_argument('--end',default='2026-12-05')
    parser.add_argument('--threads',type=int,default=7); parser.add_argument('--out',type=Path,default=HERE/'catalog')
    a=parser.parse_args();a.out.mkdir(exist_ok=True,parents=True)
    start=dt.date.fromisoformat(a.start);end=dt.date.fromisoformat(a.end)
    dates=[str(start+dt.timedelta(days=k)) for k in range((end-start).days+1)]
    def fetch(d):
        fn=a.out/(d+'.jsonl.gz')
        if fn.exists():return
        data=list(page(d+'/'))
        write_gz(fn,data);print(d,len(data),flush=True)
    with ThreadPoolExecutor(max_workers=a.threads) as pool:list(pool.map(fetch,dates))
if __name__=='__main__':main()
