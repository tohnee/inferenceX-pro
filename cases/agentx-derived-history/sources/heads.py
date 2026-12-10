"""Acquire independent request identity witnesses even for multi-GB profiles."""
from members import *
import re
def prefix(url,size,name,meta,limit=16384):
    off,n,length,crc,mode=meta
    b=span(url,size,off,min(n,limit)+30+len(name.encode())+64)
    assert b[:4]==b'PK\x03\x04'
    ln,extra=struct.unpack_from('<HH',b,26)
    assert b[30:30+ln].decode()==name
    buf=b[30+ln+extra:][:n]
    return zlib.decompressobj(-15).decompress(buf,1<<20) if mode==8 else buf
def witness(raw):
    samples=[]
    dec=json.JSONDecoder()
    for line in raw.decode('utf8','ignore').splitlines():
        mat=re.search(r'"metadata"\s*:\s*',line)
        if not mat:continue
        try:m,_=dec.raw_decode(line[mat.end():])
        except ValueError:continue
        if m.get('request_end_ns') and m.get('request_start_ns'):
            samples.append([m.get('worker_id','unknown'),int(float(m['request_start_ns'])),int(float(m['request_end_ns']))])
        if len(samples)==4:break
    return samples
def pull(a):
    id=a['artifact_id']
    path=src/f'{id}.gz'
    if path.exists():
        with gzip.open(path) as f:b=f.read(65536)
    else:b=prefix(direct(a),a['size'],a['name'],a['meta'])
    return dict(id=id,tuples=witness(b))
if __name__=='__main__':
    src,out=map(Path,sys.argv[1:3])
    cat=catalog()
    done={j['id'] for j in lines(out) if j.get('tuples')}
    tasks=[dict(cat[r['id']],name=k,meta=v) for r in lines(HERE/'index.jsonl.gz') for k,v in r.get('members',{}).items()
           if k.endswith('profile_export.jsonl') and r['id'] not in done]
    collect(out,tasks,pull,24)
