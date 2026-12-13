"""Point identity and the two values that can compete for each metric slot."""
from pathlib import Path
import sys,re,math,collections,json,gzip
ROOT=Path(__file__).resolve().parents[1]
H=ROOT.parent/'agentx-validity-history'
sys.path.insert(0,str(ROOT/'sources'))
sys.path.insert(0,str(H/'matching'))
import members as m
import match as prior
from members import lines,enc,sha
S=ROOT/'sources'
GPU='server_gpu_cache_hit_rate'
CPU='server_cpu_cache_hit_rate'
STATS=('mean','median','p75','p90','p95','p99','p99.9','std')
def close(a,b):
    if a is None or b is None:return a==b
    return math.isclose(a,b,rel_tol=2e-11,abs_tol=1e-13)
def mapped(agg):
    r={}
    lat=agg.get('request_metrics',{}).get('latency',{})
    for suf in ('itl','intvty','full_response_itl','full_response_intvty'):
        for stat,value in (lat.get(suf) or {}).items():
            if value is None:continue
            if stat=='p50':stat='median'
            if stat in STATS:r[stat+'_'+suf]=value
    for stat in STATS:
        f=r.get(stat+'_full_response_itl')
        i=f or r.get(stat+'_itl')
        if i and stat!='std':r[stat+'_intvty']=1/i
        if f:r[stat+'_itl']=f
        if stat=='std' and 'std_full_response_intvty' in r:r['std_intvty']=r['std_full_response_intvty']
    cache=(agg.get('server_metrics') or {}).get('cache') or {}
    for key in (GPU,CPU):
        if cache.get(key[7:])!=None:r[key]=cache[key[7:]]
    return r
def full(stats):
    out={}
    for stat in STATS:
        if stat not in stats:continue
        v=stats[stat]
        for prefix in ('','full_response_'):
            out[stat+'_'+prefix+'itl']=v
            out[stat+'_'+prefix+'intvty']=stats['speedStd'] if stat=='std' else 1/v
    return out
def _sglang_csv_compatible(prompts, hits):
    """Reject incompatible sources at screening. CSV without bounds cannot prove coverage."""
    identity = ("Endpoint", "model_name", "engine_type", "worker_id", "component",
                "dynamo_component", "disaggregation_mode", "tp_rank", "pp_rank",
                "dp_rank", "ep_rank", "moe_ep_rank", "phase", "start_ns", "end_ns")
    def key(row):
        return tuple(row.get(k) if row.get(k) is not None else "" for k in identity)
    for source in set(map(key, prompts + hits)):
        p = [r for r in prompts if key(r) == source]
        h = [r for r in hits if key(r) == source]
        if not p or not h:
            return False
        if source[-2] or source[-1]:
            try:
                if int(source[-2]) >= int(source[-1]):
                    return False
            except (TypeError, ValueError):
                return False
        try:
            counts = [float(r.get("total")) for r in p + h]
        except (TypeError, ValueError):
            return False
        if any(not math.isfinite(n) or n < 0 or not n.is_integer() for n in counts):
            return False
        parts = {r.get("cache_source") or "total": float(r["total"]) for r in h}
        if len(parts) != len(h):
            return False
        total = parts.pop("total", None)
        if total is not None and parts and total != sum(parts.values()):
            return False
        if (total if total is not None else sum(parts.values())) > sum(counts[:len(p)]):
            return False
    return True


def totals(counters, *, snapshot_v1=False):
    # A first-pass count over raw CSV series. Multi-engine reports need the JSON verification.
    pp=['vllm:prompt_tokens','sglang:prompt_tokens','atom:prompt_tokens','trtllm_prompt_tokens','trtllm_prompt_tokens_total']
    hh=['vllm:prefix_cache_hits','sglang:cached_tokens','atom:prefix_cache_cached_tokens','trtllm_prompt_cached_tokens','trtllm_prompt_cached_tokens_total']
    def select(names):
        return next(([c for c in counters if c['Metric']==n] for n in names if any(c['Metric']==n for c in counters)),[])
    def count(rows,key='total'):
        return sum(float(c.get(key) or 0) for c in rows)
    pr=select(pp);hi=select(hh)
    pf={c['Endpoint'] for c in select(['atom:prefill_batch_tokens']) if float(c.get('count') or 0)>0}
    pd=bool(pf and any(c['Endpoint'] not in pf for c in pr))
    def scope(rows):return [c for c in rows if not pd or c['Endpoint'] in pf]
    prompt=count(scope(pr))
    gpu=count(scope(hi));cpu=0
    if not prompt and snapshot_v1:
        # Exact December 2026 CSV screening algorithm for archive verification only.
        legacy_misses=count(select(['trtllm_prefill_batch_tokens']),'sum')
        if legacy_misses:prompt=legacy_misses+gpu
    elif not prompt:
        misses=select(['trtllm_prefill_batch_tokens'])
        endpoints={c.get('Endpoint') for c in hi}
        def measured(c):
            try:
                value=float(c.get('sum'))
            except (ValueError,TypeError):
                return False
            return math.isfinite(value) and value>=0
        if (not pr and hi and hi[0]['Metric'].startswith('trtllm_')
                and endpoints and all(endpoints)
                and endpoints=={c.get('Endpoint') for c in misses}
                and all(measured(c) for c in misses)):
            prompt=count(misses,'sum')+gpu
    bs=select(['vllm:prompt_tokens_by_source','sglang:cached_tokens'])
    def by(which):
        return count([c for c in bs if (c.get('source') or c.get('cache_source') or c.get('reason') or c.get('kind','total')) in which])
    labels={c.get('source') or c.get('cache_source') or c.get('reason') or c.get('kind','total') for c in bs}
    cpu=by(('external_kv_transfer','host'))
    if snapshot_v1:
        gpu=by(('local_cache_hit','device','total')) or gpu
    elif labels & {'device','local_cache_hit'}:gpu=by(('local_cache_hit','device'))
    elif 'total' in labels:gpu=by(('total',))-cpu
    elif 'host' in labels:gpu=0
    if pd:cpu=count(scope(select(['atom:prefix_cache_offload_tokens'])))
    rates={}
    if prompt>0 and (snapshot_v1 or min(gpu,cpu)>=0) and gpu+cpu<=prompt*(1+1e-9):
        rates[GPU]=gpu/prompt
        if cpu>0 or (not snapshot_v1 and labels & {'host','external_kv_transfer'}):rates[CPU]=cpu/prompt
    if not snapshot_v1 and any(c["Metric"].startswith("sglang:") for c in pr + hi):
        if not all(c["Metric"].startswith("sglang:") for c in pr+hi) or not _sglang_csv_compatible(pr,hi):
            rates={}
    return dict(rates=rates,prompt=prompt,cpu=cpu,gpu=gpu,series=len(pr),pd=pd)
def sig(j):
    mm=j['request_metrics']
    out=[]
    for group,field in [('latency','ttft'),('latency','e2el'),('tokens','input'),('tokens','output_actual')]:
        v=mm.get(group,{}).get(field) or {}
        for stat in (('p50','p75','p90','p95') if group=='latency' else ('mean','p50','p75','p90','p95')):
            out.append(v.get(stat))
    return tuple(out)
def pubsig(a):
    return tuple(a.get(k) for _,_,k,_ in prior.FIELDS)
def build(*, snapshot_v1=False):
    cat=m.catalog()
    idx={r['id']:r for r in lines(S/'index.jsonl.gz')}
    by={(a['run_id'],a['artifact_name']):id for id,a in cat.items()}
    raws=collections.defaultdict(list)
    for i,j in idx.items():
        if 'members' in j:raws[cat[i]['run_id']].append(i)
    def pair(i):return by.get((cat[i]['run_id'],'bmk_'+cat[i]['artifact_name']))
    agg_lookup=collections.defaultdict(list)
    for aid,j in idx.items():
        if 'agg' in j:agg_lookup[cat[aid]['run_id'],sig(j['agg'])].append(aid)
    original={r['id']:r for r in lines(H/'matching/points.jsonl.gz')}
    runs={r['workflow_run_id']:r for r in lines(ROOT/'population/runs.jsonl')}
    api={k:v for row in lines(S/'exact.jsonl.gz') for k,v in row.get('rows',{}).items()}
    points=lines(ROOT/'population/points.jsonl')
    for p in points:
        run=p['run']=runs[p['workflow_run_id']]['github_run_id']
        id=p['id']
        p['exact']=id in api
        p['actual']=api.get(id,p['metrics'])
        if id in original:
            match=original[id]
            i=match.get('artifact_id')
            p.update(reason=match.get('reason'),valid=match['category'],matches=match.get('metric_matches',0),benchmark_id=match.get('benchmark_id'))
        else:
            scores=sorted((prior.score(p,prior.compact(dict(run_id=run,artifact_id=j,summary=idx[j]['summary'],status='new'),'fresh'))[0],j) for j in raws[run] if 'summary' in idx[j])
            assert scores[-1][0]==18 and scores[-2][0]<18
            i=scores[-1][1]
            p.update(reason=None,valid=str(idx[i]['summary']['metadata']['submission_valid']).lower(),matches=18,benchmark_id=idx[i]['summary']['benchmark_id'])
        p.update(raw=i,agg=pair(i) if i else None,other=raws[run])
        if i:
            candidates=agg_lookup.get((run,pubsig(p['actual'])),[])
            if candidates and p['agg'] not in candidates:p['agg']=candidates[0]
            p['agg_matches']=len(candidates)
            j=idx[i]
            agg=idx.get(p['agg'],{}).get('agg',{})
            p.update(base=mapped(agg),calc=totals(j.get('counters',[]),snapshot_v1=snapshot_v1),
                     legacy='median_full_response_itl' not in mapped(agg))
    return points,cat,idx,by
if __name__=='__main__':
    pts,cat,idx,by=build()
    flags=collections.Counter()
    todo=[]
    for p in pts:
        if not p['raw']:continue
        diff=[k for k,v in p['calc']['rates'].items() if not close(p['actual'].get(k),v)]
        feature=any(close(p['actual'].get(k),p['base'].get(k)) for k in diff)
        flags[p['legacy'],feature,bool(diff)]+=1
        if p['legacy'] or diff or p['valid']=='false':todo.append(p['raw'])
    print(flags, len(todo))
    print(collections.Counter(p['framework'] for p in pts if p['raw'] in todo))
    json.dump(todo,open(sys.argv[1],'w'))
