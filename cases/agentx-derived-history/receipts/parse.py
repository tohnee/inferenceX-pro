"""Parse client-side acknowledgements; line numbers refer to the original unabridged log."""
import sys, re, collections,gzip,json
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
S=ROOT/'receipts'
sys.path.insert(0,str(ROOT/'sources'))
from members import lines,enc
def parse():
    runs={str(x['id']):x for x in json.load(gzip.open(S/'runs.gz'))}
    jobs=[]
    for r in lines(S/'logs.jsonl.gz'):
        run,attempt=r['id'].split('/')
        for member,body in r.get('parts',{}).items():
            source=set();targets=set();rows={};files=[];cur=None;traces=collections.defaultdict(dict)
            for ix,time,line in body['lines']:
                hit=re.match(r'SOURCE_RUN_ID: (\d+)',line)
                if hit:source.add(int(hit[1]))
                hit=re.match(r'INGEST_DATABASE_TARGET: (\S+)',line)
                if hit:targets.add(hit[1])
                hit=re.match(r'\[(\d+)\] (\d{4}-\d+-\d+) .+?conc=(\d+) tput=(\S+)',line)
                if hit:rows[hit[1]]=[ix,time,hit[3],hit[4]]
                hit=re.match(r'\[\d+/\d+\] (\S+)',line)
                if hit:
                    cur=dict(path=hit[1],start=ix,time=time)
                hit=re.match(r'benchmark rows: \+(\d+) new, (\d+) dup, (\d+) id',line)
                if hit and cur:
                    cur.update(end=ix,end_time=time,new=int(hit[1]),dup=int(hit[2]),ids=int(hit[3]))
                    files.append(cur);cur=None
                hit=re.match(r'trace_replay (.+?): (.+)',line)
                if hit:
                    k,s=hit.groups()
                    for tag,begin in [('cache','updated cache-hit'),('full','filled full-response'),('link','linking trace_replay_id='),('done','inserted trace_replay payload'),('skip','found 0 unlinked')]:
                        if s.startswith(begin):
                            traces[k][tag]=ix
                            traces[k][tag+"_at"]=time
                            if tag=='link':traces[k]['id']=s[len(begin):].split()[0]
            if len(source)!=1 or not files or targets!={'production'}:continue
            jobs.append(dict(job=r['id'],member=member,source=source.pop(),sha=runs[run]['head_sha'],date=runs[run]['created_at'],
                             files=files,traces=traces,rows=rows,conclusion=runs[run]['conclusion']))
    return sorted(jobs,key=lambda j:j['date'])

if __name__=='__main__':
    jobs=parse()
    with gzip.open(S/'jobs.jsonl.gz','wb') as f:
        for j in jobs:f.write(enc(j)+b'\n')
    print('jobs',len(jobs),'rows',sum(len(j['rows']) for j in jobs))
    print('multi source jobs',collections.Counter(j['source'] for j in jobs).most_common(5))
    print('dup',collections.Counter(j['date'][:7] for j in jobs if any(f['dup'] for f in j['files'])))

