"""Fetch and independently inspect any one indexed point. Output is local JSON on stdout."""
import argparse,tempfile,subprocess
from pathlib import Path
import sys
ROOT=Path(__file__).resolve().parent
sys.path.insert(0,str(ROOT/'scan'))
from audit import *
from exact import fetch
import profiles
import native
from timeline import fetch as timeline_fetch
def run(id,t):
    pts,cat,idx,by=build()
    p=next(r for r in pts if r['id']==id)
    fresh=fetch(dict(model=p['model'],run=str(p['run']),artifact_id=id))
    i=p['raw'];ag=p['agg']
    if not i:return dict(point=id,source=p['reason'])
    j=idx[i]
    for aid,key in [(i,'members'),(ag,'sha')]:
        observed=m.inspect(cat[aid])
        assert observed[key]==idx[aid][key],('artifact has changed',aid)
    request={}
    server={}
    w=orders([p],cat,idx)[id]
    seq=w.get('ordered')
    for mode,suffix,out in [('profiles','profile_export.jsonl','full'),('server','server_metrics_export.json','shash')]:
        for k,meta in j['members'].items():
            if not k.endswith(suffix):continue
            d=t/mode;d.mkdir(exist_ok=True);profiles.out=d
            profiles.pull(dict(cat[i],member=k,meta=meta))
            f=d/f'{i}.gz'
            dest=t/out;dest.mkdir(exist_ok=True)
            subprocess.run(['bun','--no-install',S/('measure.ts' if mode=='profiles' else 'hash.ts'),dest,f],check=True)
            record=json.load(open(dest/f'{i}.json'))
            if mode=='profiles':request=record
            else:server=record
    rates={}
    if server:
        (t/'rates').mkdir()
        native.work=t
        native.task(dict(id=i,point=id,sha=seq[0]['sha'] if seq else None,context={k:p[k] for k in ('framework','disagg','hardware','model')}))
        rates=json.load(open(t/'rates'/f'{i}.json'))
    ir=inp('integrity',R).get(id,{}).get('states',[{}])[-1]
    actual=fresh['rows'].get(id)
    out=dict(id=id,raw=cat[i],aggregate=cat[ag],url=fresh['url'],http_sha=fresh['sha'],public_row_present=bool(actual),
        profile=request,server=server,cache=rates,aggregate_mapped=p['base'],csv=p['calc'],postflight=ir,receipts=w)
    if actual:out['api']={k:actual[k] for k in actual if k in (GPU,CPU) or k.endswith(('_itl','_intvty'))}
    try:
        b=timeline_fetch(id,'request-timeline')
        if b[:2]==b'\x1f\x8b':b=gzip.decompress(b)
        out['timeline_sha']=sha(b)
        out['timeline_same_as_archive']=sha(b)==inp('bound').get(id,{}).get('sha')
    except ValueError as ex:out['timeline_error']=str(ex)
    return out
if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('id',type=str)
    arg=parser.parse_args()
    with tempfile.TemporaryDirectory(prefix='ixhistderive.',dir='/tmp') as d:print(json.dumps(run(arg.id,Path(d)),indent=2))
