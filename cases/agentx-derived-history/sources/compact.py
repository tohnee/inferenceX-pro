"""Extract all input totals that the App may use. Preserve CSV hashes and selected labels."""
from members import *
import csv,re
def counters(text):
    out=[]
    header=[]
    for row in csv.reader(io.StringIO(text)):
        if len(row)<4:continue
        if row[0]=='Endpoint':header=row;continue
        name=row[2]
        if not re.search('prompt_tokens|cached_tokens|prefix_cache_|prefill_batch_tokens|realtime_tokens|lmcache_loaded_tokens|generation_tokens',name):continue
        out.append({k:v for k,v in zip(header,row) if v and k in ('Endpoint','Type','Metric','total','sum','count','engine','engine_idx','dp_rank','engine_type','dynamo_component','cache_source','source','reason','kind','mode','role','endpoint_role','warmup')})
    return out
def run(src,dst):
    with gzip.open(src) as f,gzip.open(dst,'wb',compresslevel=3) as fp:
        for line in f:
            r=json.loads(line)
            if 'csv' in r:
                csv_text=r.pop('csv')
                r['counters']=counters(csv_text)
                marker=re.search(r'# benchmark_id: (\S+)',csv_text)
                r['benchmark_id']=marker[1] if marker else None
            fp.write(enc(r)+b'\n')
if __name__=='__main__':run(*sys.argv[1:])
