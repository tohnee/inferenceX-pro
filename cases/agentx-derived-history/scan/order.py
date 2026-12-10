"""Identify ordered writes of the very same measurement in production acknowledgements."""
from model import *
R=ROOT/'receipts'
def match_bulk(items,agg):
    if not items:return False
    # Conservatively demand a unique entry even by this coarser key (avoid last-row dedup ambiguity).
    def slot(x):
        return tuple(x.get(k) for k in ('conc','model','hw','framework','precision','tp','ep','kv_offloading','spec_decoding','disagg','prefill_tp','decode_tp','prefill_ep','decode_ep','recipe_fingerprint','prefill_num_workers','decode_num_workers'))
    for item in items:
        options=[r for r in item['rows'] if slot(r)==slot(agg)]
        if options!=[agg]:return False
    return True

def orders(points,cat,idx):
    jobs=collections.defaultdict(list)
    bulk=collections.defaultdict(list)
    for b in lines(R/'bulk.jsonl.gz'):bulk[b['ref']['run_id']].append(b)
    for j in lines(R/'jobs.jsonl.gz'):jobs[j['source']].append(j)
    result={}
    for p in points:
        if not p['raw'] or p['agg'] not in idx: continue
        src=p['run']
        raw=cat[p['raw']]['artifact_name'][8:]
        folder='bmk_agentic_'+raw
        raw_names=[i for i in p['other'] if cat[i]['artifact_name'][8:]==raw]
        bmatch=match_bulk(bulk[src],idx[p['agg']]['agg'])
        writes=[]
        for j in jobs[src]:
            for f in j['files']:
                own=f['path'].split('/')[0]==folder
                batch=f['path'].startswith('results_bmk/') and bmatch and (f['new']==0 or f['dup']==0) and f['ids']>0
                if not (own and f['ids']==1 or batch):continue
                t=j['traces'].get(raw,{}) if own else {}
                writes.append(dict(kind='individual' if own else 'bulk',job=j['job'],source=src,sha=j['sha'],date=j['date'],
                                   file=f,trace=t,readback=j['rows'].get(p['id']),member=j['member'],
                                   bulk_ids=[b['id'] for b in bulk[src]] if batch else [],
                                   conclusion=j['conclusion']))
        ordered=None
        for n,w in enumerate(writes):
            t=w['trace']
            if not t.get('cache') or not t.get('done'):continue
            for later in writes[n+1:]:
                if later['file']['dup']<1:continue
                if later['job']==w['job']:
                    precedes=t['done']<later['file']['start']
                else:
                    precedes=t['done_at']<later['file']['time'] and 'skip' in later['trace']
                if precedes:
                    ordered=[w,later]
                    break
            if ordered: break
        result[p['id']]=dict(writes=writes,ordered=ordered,sources=len(jobs[src]),same_name=len(raw_names))
    return result
if __name__=='__main__':
    pts,cat,idx,by=build()
    out=orders(pts,cat,idx)
    planned=[p['raw'] for p in pts if out.get(p['id'],{}).get('ordered')]
    print('repeat',sum(len(r['writes'])>1 for r in out.values()), 'after cache',len(planned))
    for suffix in ('profile_export.jsonl','server_metrics_export.json'):
        sizes=sorted(v[1] for id in planned for k,v in idx[id]['members'].items() if k.endswith(suffix))
        print(suffix,len(sizes),sum(sizes)/1e9,max(sizes,default=0))
    json.dump(planned,open(sys.argv[1],'w'))
