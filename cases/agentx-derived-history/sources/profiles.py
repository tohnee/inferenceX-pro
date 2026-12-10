"""Download compressed profile payloads from their original members for the independent reader."""
from members import *
import shutil

def pull(a):
    f=out/(str(a['artifact_id'])+'.gz')
    if f.exists():return
    url=direct(a)
    meta=a['meta']
    # The deflate payload is reused; CRC and length are checked on decompression.
    start,n,length,crc,mode=meta
    name=a['member']
    head=span(url,a['size'],start,30+len(name.encode())+64+min(n,4*1024*1024))
    l,x=struct.unpack_from('<HH',head,26)
    assert head[:4]==b'PK\x03\x04' and head[30:30+l].decode()==name and mode in (0,8)
    path=f.with_suffix('.part')
    end=start+30+l+x+n
    pos=start+30+l+x
    with path.open('wb') as dst:
        if mode==8:dst.write(bytes.fromhex('1f8b0800000000000003'))
        writer=dst if mode==8 else gzip.GzipFile(fileobj=dst,mode='wb',compresslevel=1,mtime=0)
        stop=min(start+len(head),end)
        writer.write(head[pos-start:stop-start]);pos=stop
        while pos<end:
            if shutil.disk_usage(out).free<6*2**30:raise ValueError('disk')
            try:data=span(url,a['size'],pos,min(8*2**20,end-pos))
            except ValueError:
                url=direct(a);data=span(url,a["size"],pos,min(8*2**20,end-pos))
            writer.write(data)
            pos+=len(data)
        if mode==8:dst.write(struct.pack('<II',crc,length%2**32))
        else:writer.close()
    path.rename(f)

def task(a):
    try:pull(a)
    except Exception as e:return type(e).__name__
    return 'ok'

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('index',type=Path);p.add_argument('out',type=Path);p.add_argument('--workers',type=int,default=18);p.add_argument('--watch',action='store_true');p.add_argument('--done',type=Path);a=p.parse_args()
    out=a.out;out.mkdir(exist_ok=True,parents=True)
    cat=catalog()
    processed=set()
    counts=collections.Counter()
    started=time.time();total=0
    if a.done and a.done.exists():
        processed.update(int(f.stem) for f in a.done.glob('*.json'))
    with concurrent.futures.ThreadPoolExecutor(a.workers) as pool:
        while True:
            tasks=[]
            with gzip.open(a.index) as stream:
                for line in stream:
                    r=json.loads(line)
                    if r['id'] in processed:continue
                    for k,meta in r.get('members',{}).items():
                        if k.endswith('profile_export.jsonl'):
                            tasks.append(dict(cat[r['id']],member=k,meta=meta))
            queue=sorted(tasks,key=lambda t:t['meta'][1])
            if a.watch:queue=queue[:550]
            if not tasks:break
            fs={pool.submit(task,t):t for t in queue}
            for f in concurrent.futures.as_completed(fs):
                item=fs[f];processed.add(item['artifact_id'])
                counts[f.result()]+=1;total+=item['meta'][1]
                if sum(counts.values())%100==0:
                    print(counts, round(total/1e9,2),round(total/(time.time()-started)/1e6,1),flush=True)
    print(counts,flush=True)
