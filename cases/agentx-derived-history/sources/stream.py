"""Bound memory on very large public timelines. The JS reader is used for ordinary ones."""
from members import *
import ijson,subprocess
t=Path(sys.argv[1]);out=t/'bind2';out.mkdir(exist_ok=True)
heads=collections.defaultdict(set)
for r in lines(HERE/'heads.jsonl.gz'):
 for tup in r.get('tuples',[]):heads[tuple(tup)].add(r['id'])
def read(f):
 with gzip.open(f) as fp:start=next(ijson.items(fp,'startNs'))
 hits=collections.Counter();seen=set();n=p=0
 digest=hashlib.sha256()
 class Reader:
    def read(self,k):
        b=fp.read(k);digest.update(b);return b
 with gzip.open(f) as fp:
    for r in ijson.items(Reader(),'requests.item',use_float=True):
        n+=1;p+=r['phase']=='profiling'
        key=r.get('wid'),float(start)+r['start'],float(start)+r['end']
        if key in heads and key not in seen:seen.add(key);hits.update(heads[key])
 (out/(f.stem+'.json')).write_bytes(enc(dict(id=f.stem,start=start,count=n,profiling=p,matches=hits,sha=digest.hexdigest())))
seen=set()
while True:
 small=[];large=[]
 for f in (t/'timelines').glob('*.gz'):
    if not f.stem.isdigit() or f in seen or (out/(f.stem+'.json')).exists():continue
    seen.add(f);(small if f.stat().st_size<8*1024**2 else large).append(f)
 if not large and not small:break
 print(len(small),len(large),flush=True)
 for i in range(0,len(small),30):subprocess.run(['bun',HERE/'bind.ts',out,*small[i:i+30]])
 for f in large:
    try:read(f)
    except Exception as e:print('error',f.stem,type(e).__name__,flush=True)
