"""Read-only reconstruction. All outputs are files. No DB clients or network calls."""
from order import *
from native import PIN
from logs import logid
import csv
F=ROOT/'results'
C=collections.Counter
def csvout(path,rows,header=None):
    fields=list(dict.fromkeys(k for row in rows for k in row)) if rows else (header or ['id'])
    with path.open('w',newline='') as f:
        out=csv.DictWriter(f,fields);out.writeheader();out.writerows(rows)
def dump(path,data):path.write_text(json.dumps(data,ensure_ascii=False,indent=2,allow_nan=False)+'\n')
def gzout(path,rows):
    with path.open('wb') as fp,gzip.GzipFile(filename='',mode='wb',fileobj=fp,mtime=0) as g:
        for row in rows:g.write(enc(row)+b'\n')
def inp(name,base=S):return {r['id']:r for r in lines(base/(name+'.jsonl.gz'))}
def rates(record,tag='current'):
    v=(record.get(tag) or {}).get('rates') or {}
    return {k:v[n] for n,k in [('gpu',GPU),('cpu',CPU)] if v.get(n) is not None}
def hits(actual,candidates,f):
    return sorted(i for i in candidates if actual and f(i)==actual)
def cmp(a,ids):
    if not ids:return 'unknown'
    if len(ids)>1:return 'ambiguous'
    return 'same' if ids[0]==a else 'other'
def fields(id,scope,a,b):
    return [dict(id=id,scope=scope,field=k,before_present=k in a,before=a.get(k),after_present=k in b,after=b.get(k))
            for k in sorted(b) if not close(a.get(k),b[k])]
def feature(a,b,expected):
    return any(not close(a.get(k),v) and close(a.get(k),b.get(k)) for k,v in expected.items())
def source_rates(summary):
    j=summary.get('full_response_inter_token_latency') or {}
    return {k+'_full_response_itl':j[src]/1000 for k,src in zip(('mean','median','p75','p90','p95','std'),('avg','p50','p75','p90','p95','std')) if j.get(src) is not None}
def observations(*, snapshot_v1=False):
    pts,cat,idx,by=build(snapshot_v1=snapshot_v1)
    jobs=orders(pts,cat,idx);ir=inp('integrity',R)
    rows={k:inp(k) for k in ['bound','summaries','requests','native','gzip-server','log-public','log-source','log-extra','log-redacted','log-full','timeline-status']}
    maps={(r['commit'],r['id']):r for r in lines(S/'mapper.jsonl.gz')}
    fails=inp('errors',R)
    samples=rows['summaries']
    # Independently rerun the identity join against all primary summaries from this acquisition.
    rawkeys={i:prior.compact(dict(run_id=cat[i]['run_id'],artifact_id=i,summary=r['summary'],status='fresh'),'current') for i,r in samples.items() if 'summary' in r}
    latest=set()
    folder=ROOT/'population/responses'
    for url,entry in json.load(open(folder/'http.json')).items():
        if '/benchmarks?' in url:
            latest.update(str(p['id']) for p in json.load(gzip.open(folder/(entry['stored_sha256']+'.gz'))) if p.get('benchmark_type')=='agentic_traces')
    writes=[];details=[];ledger=[];historical=[];dry=[];quarantine=[]
    counters=C()
    for p in pts:
        id=p['id'];i=p['raw'];aid=p['agg'];a=p['actual'];peers=p['other']
        r={k:p.get(k) for k in ['id','date','model','framework','hardware','precision','conc','workflow_run_id','run','run_url','raw','agg','benchmark_id','valid','exact']}
        ledger.append(r)
        job=jobs.get(id,{})
        order=job.get('ordered');ww=job.get('writes',[])
        if ww:writes.append(dict(id=id,**job))
        j=rows['bound'].get(id,{})
        tl=sorted(int(s) for s,n in j.get('matches',{}).items() if n>=2)
        li=ir.get(id,{}).get('states',[{}])[-1]
        proof=li.get('row',{})
        pub=rows['log-public'].get(id,{})
        r.update(latest=id in latest,receipt_jobs=job.get('sources',0),receipt_writes=len(ww),ordered=bool(order),
                 repeat='two_ack' if len(ww)>1 else 'dup_only' if ww and ww[0]['file']['dup'] else 'one_ack' if ww else 'unknown',
                 postflight_run=li.get('runs',[None])[-1],trace_id=proof.get('trace_id'),
                 timeline_http='ok' if j else rows['timeline-status'].get(id,{}).get('error','unknown'),
                 primary_log_http='ok' if 'sha' in pub else pub.get('error'),log_name=pub.get('name'))
        if not i:
            r.update(status='unverifiable',why=p['reason'])
            continue
        native=rows['native'].get(i,{})
        measure=rows['requests'].get(i,{})
        summary=samples[i]['summary']
        found=[(x,prior.score(p,rawkeys[x])[0]) for x in peers if x in rawkeys]
        best=max(n for _,n in found)
        assert [x for x,n in found if n==best]==[i] and best==p["matches"],(id,best)
        assert p['agg_matches']==1 and p['exact']
        hashes=hits(proof.get('profile_hash'),peers,lambda x:rows['requests'].get(x,{}).get('md5'))
        servers=hits(proof.get('server_hash'),peers,lambda x:rows['gzip-server'].get(x,{}).get('md5'))
        # Presence of a common raw profile must not imply identity of the primary log.
        def haslog(x):
            if not pub.get('sha'):return False
            name=pub.get('name') or ''
            lid=logid(cat,by,x)
            for key,aid1 in [('log-source',lid),('log-extra',lid),('log-extra',x),('log-redacted',lid),('log-redacted',x)]:
                for path,signature in rows.get(key,{}).get(aid1,{}).get('files',{}).items():
                    if path.rsplit('/',1)[-1]==name.rsplit('/',1)[-1] and signature[1]==pub['sha']:return True
            return False
        ll=sorted(x for x in peers if haslog(x))
        js=rows['log-full'].get(id,{})
        lf=sorted(int(x) for x,v in js.get('copies',{}).items() if v.get('sha')==js.get('sha') or v.get('redacted_sha')==js.get('sha'))
        def only(xs):return xs[0] if len(xs)==1 else None
        mixed=cmp(i,tl)=='other' or cmp(i,hashes)=='other' or cmp(i,servers)=='other' or cmp(i,lf)=='other'
        verified=cmp(i,tl)=='same' and cmp(i,hashes)=='same' and cmp(i,servers)=='same'
        r.update(source_matches=best,aggregate_candidates=p['agg_matches'],raw_sha=samples[i]['sha'],aggregate_sha=idx[aid]['sha'],
             csv_uuid_match=(idx[i]['benchmark_id']==summary['benchmark_id']) if idx[i].get('benchmark_id') else None,
             timeline=cmp(i,tl),timeline_raw=only(tl),timeline_requests=j.get('count'),timeline_sha=j.get('sha'),
             profile_identity=cmp(i,hashes),profile_raw=only(hashes),server_identity=cmp(i,servers),server_raw=only(servers),
             log_identity=cmp(i,lf or ll),log_raw=only(lf or ll),log_test='whole' if lf else 'prefix' if ll else 'unresolved',
             request_level='malformed' if measure.get('bad') else 'full' if measure else 'summary',
             sample_count=measure.get('samples'),request_sha=measure.get('sha'),server_sha=native.get('server_sha'),
             cache_test='timeslices' if native else 'csv' if 'csv_sha' in idx[i] else 'none')
        cur=maps[PIN,aid];assert cur['ok']
        base=cur['metrics']
        old_fields=[]
        fresh=rates(native)
        api_metrics={k:a[k] for k in a if k in (GPU,CPU) or k.endswith(('_itl','_intvty')) and 'norm' not in k}
        fr=full(measure.get('stats',{}))
        rawstats=source_rates(summary)
        common=set(fr)&set(rawstats)
        ave=bool(common) and all(close(fr[k],rawstats[k]) for k in common)
        # Use the exact mapper. Full-response fallback is gated by key presence.
        legacy='median_full_response_itl' not in base
        lat={k:v for k,v in base.items() if k not in (GPU,CPU)}
        if legacy:lat.update(fr)
        latdiff=fields(id,'latency',a,lat)
        cdiff=fields(id,'cache',a,fresh)
        csv_rates=p['calc']['rates']
        csv_diff=fields(id,'csv',a,csv_rates)
        cc='guard_or_no_data' if native and not fresh else 'time_diff' if cdiff else 'time_match' if native else 'csv_diff' if csv_diff else 'csv_match' if csv_rates else 'no_counts'
        speeds={k[:-3]+'intvty':1/v for k,v in rawstats.items() if v>0 and not k.startswith('std')}
        source_v_diffs=sum(k not in a or not abs(a[k]-v)<=0.000005001 for k,v in speeds.items())
        equal_object=all(close(a.get(k),base.get(k)) for k in set(base)|set(api_metrics) if k in (GPU,CPU) or k.rsplit('_',1)[0].replace('_full_response','') in STATS)
        agg_vs_sum=sum(abs(v-base[k])>0.000005001 for k,v in rawstats.items() if k in base)
        if order:
            first,last=order
            hist=rates(native,'historical')
            assert native.get('sha')==first['sha']
            initial=maps[first['sha'],aid]['metrics']
            lastbase=maps[last['sha'],aid]['metrics']
            derived=dict(hist)
            if 'median_full_response_itl' not in initial:derived.update(fr)
            for k,v in derived.items():
                if close(lastbase.get(k),v):continue
                old_fields.append(dict(id=id,raw=i,agg=aid,field=k,after_trace=v,after_upsert=lastbase.get(k),
                    lost_key=k not in lastbase,current_api=a.get(k),current_native=fresh.get(k),
                    persists=close(a.get(k),lastbase.get(k)),current_equals_first=close(a.get(k),v),
                    first_job=first['job'],first_commit=first['sha'],trace_id=first['trace'].get('id'),
                    commit_ack_line=first['trace']['done'],last_job=last['job'],last_commit=last['sha'],
                    path=last['kind'],duplicate_ack_line=last['file']['end']))
        confirmed=bool(old_fields and verified and job['same_name']==1 and order[0]['trace'].get('id')==proof.get('trace_id'))
        persist=[x for x in old_fields if x['persists']]
        for item in old_fields:item['confirmed']=confirmed
        historical.extend(old_fields)
        err=[line for w in ww for line in fails.get(w['job'],{}).get('errors',[]) if cat[i]['artifact_name'][8:]+':' in line[2]]
        sigonly=feature(a,base,{**(fr if legacy else {}),**fresh})
        definition=bool(legacy and latdiff and str(p['run'])=='31042542308')
        if mixed:status,why='mixed_source','attachment_identifies_other_measurement'
        elif confirmed:status,why='confirmed','persists' if persist else 'later_different'
        elif err and not proof.get('trace_id'):status,why='trace_failed','db_error'
        elif order and old_fields:status,why='unverifiable','ordered_but_attachment_unbound'
        elif cmp(i,tl)!='same' and cmp(i,hashes)!='same':status,why='unverifiable','request_attachment_unbound'
        elif sigonly:status,why='signature_only','consistent_pre_full_response' if definition else 'prior_write_unproved'
        elif legacy and not fr:status,why='unverifiable','no_full_latency_samples'
        elif latdiff or cdiff:status,why='definition_review','fresh_value_differs_without_reversion'
        elif cc in ('csv_diff','no_counts','guard_or_no_data'):status,why='unverifiable',cc
        else:status,why='no_signature','no_positive_evidence'
        r.update(status=status,why=why,source_velocity_diffs=source_v_diffs,wholesale_signature=equal_object,definition_alternative=definition,legacy=legacy,summary_stats=len(rawstats),
             source_summary_delta=agg_vs_sum,profile_summary_match=ave if common else None,
             latency_diffs=len(latdiff),cache_screen=cc,cache_diffs=len(cdiff) if native else None,
             historical_changes=len(old_fields),persistent_fields=len(persist),new_policy_changes=len(latdiff)+len(cdiff) if native else None)
        dest=quarantine if mixed or err else dry
        for f in latdiff+cdiff:
            f.update(raw=i,agg=aid,trace_id=r['trace_id'],scope='mixed_hold' if mixed else 'trace_failed_hold' if err else 'policy_migration' if definition else 'fresh_policy',
                     status=status,review_only=True)
            dest.append(f)
        if confirmed:
            for v in persist:
                k=v['field'];dry.append(dict(id=id,raw=i,agg=aid,trace_id=r['trace_id'],scope='restore_release_definition',field=k,
                    before_present=k in a,before=a.get(k),after_present=True,after=v['after_trace'],status=status,review_only=True))
        for f in dry+quarantine if latdiff or cdiff or persist else []:
            if f['id']==id:
                f.update(source_run=p['run'],aggregate_sha=r['aggregate_sha'],profile_sha=r['request_sha'],
                         server_sha=r['server_sha'],api_basis='exactRun',decision='review_only',unit='ratio' if 'cache' in f['field'] else 'seconds/token' if f['field'].endswith('itl') else 'tokens/second')
        details.append(dict(id=id,raw=i,agg=aid,official_api=api_metrics,mapped=base,
            profile_independent=fr,summary_independent=rawstats,csv=p['calc'],cache_native=fresh if native else None,
            alternative_native=rates(rows['native'].get(only(tl),{})) if mixed else None,
            timeline_ids=tl,log_prefix_ids=ll,log_full_ids=lf,profile_ids=hashes,server_ids=servers,
            source=cat[i],aggregate=cat[aid],tx_error=err))
    return ledger,writes,details,historical,dry,quarantine

def run(out, snapshot_v1=False):
    if out.exists() and (not out.is_dir() or any(out.iterdir())):
        raise ValueError(f'Output must be an empty or new directory: {out}')
    ledger,writes,details,hist,dry,blocked=observations(snapshot_v1=snapshot_v1)
    out.mkdir(exist_ok=True,parents=True)
    csvout(out/'points.csv',ledger)
    csvout(out/'historical-fields.csv',hist)
    csvout(out/'dry-run.csv',[r for r in dry if r['scope']=='restore_release_definition'])
    csvout(out/'migration.csv',[r for r in dry if r['scope']!='restore_release_definition'])
    csvout(out/'confirmed.csv',[r for r in ledger if r['status']=='confirmed'])
    csvout(out/'mixed.csv',[r for r in ledger if r['status']=='mixed_source'])
    csvout(out/'hold.csv',blocked)
    gzout(out/'evidence.jsonl.gz',details)
    gzout(out/'write-sequences.jsonl.gz',writes)
    raw=[r for r in ledger if r['raw']]
    states={key:dict(C(str(r.get(key)) for r in (ledger if key in ('status','why','repeat','timeline_http') else raw))) for key in
            ('status','why','repeat','source_matches','timeline_http','timeline','profile_identity','server_identity','log_identity','log_test','cache_test','request_level','cache_screen','source_summary_delta','profile_summary_match','csv_uuid_match','summary_stats','latency_diffs')}
    h=[r for r in hist if r['confirmed']]
    c=[r for r in raw if r['status']=='confirmed']
    summary=dict(total=len(ledger),raw=len(raw),dry=dict(C(r['scope'] for r in dry)),hold=dict(C(r['scope'] for r in blocked)),
                 historical_fields=len(h),removed=sum(r['lost_key'] for r in h),ordered=sum(r['ordered'] for r in raw),
                 persistent=[r['id'] for r in c if r['persistent_fields']],
                 confirmed_sources=len(set(r['run'] for r in c)),
                 paths=dict(C({kind:len({r['id'] for r in h if r['path']==kind}) for kind in ['individual','bulk']})),
                 points_with_source_jobs=sum(bool(r['receipt_jobs']) for r in raw),counts=states)
    if not snapshot_v1:
        summary.update(csv_screening_version=2,
                       native_chart_commit=PIN,
                       reader_sha256={name:sha((ROOT/'scan'/name).read_bytes())
                                      for name in ('audit.py','model.py')})
    dump(out/'summary.json',summary)
    print(summary['counts']['status'],summary['dry'],summary['paths'])
if __name__=='__main__':
    import argparse
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('out',type=Path,help='Separate output directory for the reconstruction')
    parser.add_argument('--snapshot-v1',action='store_true',help='Reproduce the original CSV screening algorithm for archive comparisons')
    args=parser.parse_args()
    if args.out.resolve()==F.resolve():
        parser.error('Use a separate output directory to preserve the archive')
    run(args.out,args.snapshot_v1)
