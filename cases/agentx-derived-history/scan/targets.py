from order import *
# make acquisition targets reproducible
def plan(t):
    pts,cat,idx,by=build()
    wr=orders(pts,cat,idx)
    native=[];full=[];complete=[]
    c=collections.Counter()
    for p in pts:
        id=p['id'];i=p['raw']
        if not i:continue
        j=wr[id]
        ordered=j.get('ordered')
        w=j['writes']
        linked=next((r for r in w if r['trace'].get('cache')),None)
        pmetric=p['actual']
        reason=ordered or (
            pmetric.get(GPU) is not None and close(pmetric.get(GPU),p['base'].get(GPU))
        ) or any(not close(pmetric.get(k),v) and close(pmetric.get(k),p['base'].get(k)) for k,v in p['calc']['rates'].items())
        f=t/'bind2'/f'{id}.json'
        others=list(map(int,json.load(open(f))['matches'])) if f.exists() else []
        cross=others and i not in others
        if cross:full+=others
        if reason or cross or pmetric.get(GPU) is None or 438848<=int(id)<=438861:
            for raw in [i]+(others if cross else []):
                native.append(dict(id=raw,point=id,sha=(ordered[0]['sha'] if ordered else linked['sha'] if linked else None) if raw==i else None,
                    context={k:p[k] for k in ('framework','disagg','hardware','model')}))
        if p['legacy'] or reason or p['valid']=='false' or cross:full.append(i)
        complete.append(i)
        c['agg unique sig',p.get('agg_matches')]+=1
    ids=[x['id'] for x in native]
    full+=ids
    print('native',len(ids),'profiles',len(set(full)),c)
    print('receipt',sum(len(x['writes'])>1 for x in wr.values()),sum(bool(x.get('ordered')) for x in wr.values()))
    for name,payload in [('native',native),('extra',ids),('deep',list(set(full))),('all',complete)]:
       json.dump(payload,open(t/(name+'.json'),'w'))
if __name__=='__main__':plan(Path(sys.argv[1]))
