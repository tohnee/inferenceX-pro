"""Archive independent reduced observations after all input bytes have been consumed."""
import json,sys,gzip
from pathlib import Path
def pack(work,name,to):
    out=Path(__file__).resolve().parent/to
    with out.open('wb') as sink, gzip.GzipFile(filename='',mode='wb',fileobj=sink,mtime=0) as g:
        for f in sorted((work/name).glob('*.json')):
            j=json.load(open(f))
            g.write(json.dumps(j,separators=(',',':')).encode()+b'\n')
if __name__=='__main__':
    for src,to in [('full','requests'),('rates','native'),('bind2','bound'),('shash','gzip-server')]:
        if len(sys.argv)==2 or sys.argv[2]==src:pack(Path(sys.argv[1]),src,to+'.jsonl.gz')
