"""Fetch selected members from generation-pinned public ZIPs by HTTP ranges.
The member's CRC32 and size are checked with the ZIP central directory.
No extracted path is used to write a file. No GitHub rate budget is consumed.
"""
from list_gcs import *
import io,struct,zipfile,zlib,hashlib,sys,collections
from concurrent.futures import as_completed
FIELDS=['metadata','aiperf_version','benchmark_id','start_time','end_time','input_config','was_cancelled',
        'request_count','completed_request_count','error_request_count','context_overflow_count',
        'input_sequence_length','output_sequence_length','time_to_first_token','request_latency',
        'inter_token_latency','full_response_inter_token_latency','request_throughput','output_token_throughput',
        'total_token_throughput','benchmark_duration','concurrency','user_config']
def readrng(a,start,end):
    end=min(end,a['size']-1)
    r=get(a['url'],headers={'Range':f'bytes={start}-{end}','Accept-Encoding':'identity'})
    assert r.status_code==206,(r.status_code,r.headers.get('Content-Range'))
    assert r.headers.get('Content-Range')==f'bytes {start}-{end}/{a["size"]}',r.headers.get('Content-Range')
    assert len(r.content)==end-start+1,(len(r.content),start,end)
    return r.content
def central(a):
    size=a['size'];n=min(4096,size)
    while True:
        tail=readrng(a,size-n,size-1)
        try:
            z=zipfile.ZipFile(io.BytesIO(tail))
            return [(m,size-n+m.header_offset) for m in z.infolist()]
        except (ValueError,zipfile.BadZipFile,OSError):
            if n==size or n>2**22:raise
            n=min(n*4,size)
def get_member(a,m,offset):
    span=30+len(m.filename.encode())+64+m.compress_size
    b=readrng(a,offset,offset+span-1)
    assert b[:4]==b'PK\x03\x04'
    namelen,extra=struct.unpack_from('<HH',b,26)
    start=30+namelen+extra;end=start+m.compress_size
    if end>len(b):b+=readrng(a,offset+len(b),offset+end-1)
    assert b[30:30+namelen].decode('utf8')==m.filename
    compressed=b[start:end]
    if m.compress_type==zipfile.ZIP_STORED:buf=compressed
    elif m.compress_type==zipfile.ZIP_DEFLATED:buf=zlib.decompress(compressed,-15)
    else:raise ValueError('unsupported compression '+str(m.compress_type))
    assert zlib.crc32(buf)==m.CRC and len(buf)==m.file_size
    return buf
def raw_row(a):
    out=[]
    try:
        matches=[(m,offset) for m,offset in central(a) if m.filename.split('/')[-1]=='profile_export_aiperf.json']
        if not matches:return [{**a,'status':'member_missing'}]
        for m,offset in matches:
            data=get_member(a,m,offset)
            parsed=json.loads(data)
            assert isinstance(parsed,dict)
            out.append({**a,'status':'ok','member':m.filename,'member_sha256':hashlib.sha256(data).hexdigest(),
                        'member_crc32':f'{m.CRC:08x}','member_size':len(data),
                        'summary':{k:parsed[k] for k in FIELDS if k in parsed}})
    except Exception as e:out.append({**a,'status':'error','error':str(e)[:250]})
    return out
def load(p):
    if not Path(p).exists():return []
    return [json.loads(l) for l in (gzip.open(p,'rt') if str(p).endswith('.gz') else open(p))]
def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--catalog',type=Path,default=HERE/'artifacts.jsonl.gz')
    parser.add_argument('--out',type=Path,default=HERE/'summaries.jsonl.gz')
    parser.add_argument('--threads',type=int,default=16)
    a=parser.parse_args()
    done={r['artifact_id'] for r in load(a.out) if r['status']!='error'}
    queue=[r for r in load(a.catalog) if r['artifact_id'] not in done and r['artifact_name'].startswith('agentic_')]
    counts=collections.Counter()
    batch=[]
    def save():
        if batch:
            blob=(''.join(json.dumps(r,separators=(',',':'))+'\n' for r in batch)).encode()
            with open(a.out,'ab') as f:f.write(gzip.compress(blob,compresslevel=3))
            batch.clear()
    print('started',len(queue),flush=True)
    with ThreadPoolExecutor(max_workers=a.threads) as pool:
        tasks=[pool.submit(raw_row,row) for row in queue]
        for n,f in enumerate(as_completed(tasks),1):
            for row in f.result():
                valid=row.get('summary',{}).get('metadata',{}).get('submission_valid')
                counts[row['status'],str(valid)]+=1
                if valid is False:print('false',row['run_id'],row['artifact_id'],row['artifact_name'],flush=True)
                batch.append(row)
            if n%20==0:save()
            if n%100==0:print(n,counts,flush=True)
    save()
    print('finished',counts,flush=True)
if __name__=='__main__':main()
