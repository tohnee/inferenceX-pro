"""Independent assertions over the published audit and its underlying evidence joins."""
from pathlib import Path
import sys,csv,hashlib,re,math
P=Path(__file__).resolve().parent
sys.path.insert(0,str(P/'scan'))
from audit import *
from order import match_bulk
def table(n):return list(csv.DictReader(open(F/n)))
def read(p):return json.load(open(p))
def main():
    pts=table('points.csv');s=read(F/'summary.json');by={r['id']:r for r in pts}
    counts=C(r['status'] for r in pts)
    assert len(by)==len(pts)==6462 and dict(counts)==s['counts']['status']
    assert sum(bool(r['raw']) for r in pts)==6178
    assert counts['confirmed']==142 and counts['mixed_source']==15 and counts['signature_only']==14 and counts['trace_failed']==2
    assert sum(x['repeat']=='two_ack' for x in pts)==468
    assert not any(x['repeat']=='two_ack' and x['cache_screen']=='csv_diff' for x in pts)
    assert counts==dict(confirmed=142,signature_only=14,trace_failed=2,mixed_source=15,no_signature=5013,unverifiable=1276)
    assert sum(r['request_level']=='full' for r in pts)==5984
    assert sum(r['cache_test']=='timeslices' for r in pts)==1387
    for r in lines(F/'evidence.jsonl.gz'):
        if by[r['id']]['status']=='mixed_source':
            assert r['alternative_native'] and all(close(r['official_api'][k],v) for k,v in r['alternative_native'].items())
    assert sum(x['wholesale_signature']=='True' for x in pts)==199
    for r in pts:
        if r['raw']:
            assert r['exact']=='True' and r['aggregate_candidates']=='1'
            assert r['source_matches']==('8' if r['id']=='445010' else '18')
            assert r['source_velocity_diffs']=='0' and r['source_summary_delta']=='0'
            if r['legacy']=='True':assert r['request_level']=='full'
        if r['status']=='confirmed':
            assert r['repeat']=='two_ack' and r['ordered']=='True'
            assert {r[k] for k in ('raw','server_raw','profile_raw','timeline_raw')}=={r['raw']}
        if r['status']=='mixed_source':
            assert r['timeline_raw']!=r['raw'] and r['timeline_raw']==r['profile_raw']==r['server_raw']
    r=by['444916']
    assert len({r[x] for x in ('raw','profile_raw','log_raw')})==3 and r['log_test']=='whole'
    assert by['440062']['status']==by['439242']['status']=='mixed_source'
    assert by['445010']['why']=='no_full_latency_samples'
    h=table('historical-fields.csv')
    assert len(h)==180 and len({(x['id'],x['field']) for x in h})==180
    assert C(x['field'] for x in h)=={GPU:142,CPU:38}
    assert sum(x['lost_key']=='True' for x in h)==15
    assert sum(x['current_native']==x['current_api'] for x in h)==178
    assert sum(x['current_equals_first']=='True' for x in h)==45
    seq=inp('write-sequences',F)
    ir=inp('integrity',R)
    sh=inp('gzip-server');req=inp('requests');native=inp('native')
    maps={(r['commit'],r['id']):r['metrics'] for r in lines(S/'mapper.jsonl.gz') if r['ok']}
    for f in h:
        id=f['id'];i=int(f['raw']);a=int(f['agg'])
        before,after=seq[id]['ordered']
        assert before['trace']['done_at']<after['file']['time']
        assert before['trace']['cache']<before['trace']['done']
        assert after['file']['dup']>0 and after['file']['new']==0
        proof=ir[id]['states'][-1]['row']
        assert proof['profile_hash']==req[i]['md5'] and proof['server_hash']==sh[i]['md5']
        assert before['trace']['id']==proof['trace_id']
        assert native[i]['server_sha']==sh[i]['sha']
        assert rates(native[i],'historical')[f['field']]==float(f['after_trace'])
        val=maps[after['sha'],a].get(f['field'])
        assert val==(float(f['after_upsert']) if f['after_upsert'] else None)
    d=table('dry-run.csv');assert len(d)==2 and {r['id'] for r in d}=={'445708','445709'}
    tx=read(P/'witness/transaction.json')
    for r in d:
        id=r['id'];i=int(r['raw']);t=tx[id]
        assert t['derived']['cache']==float(r['after']) and t['lost']['cache']==float(r['before'])
        assert t['base']['cache']==t['end']['cache'] and t['derived']['trace']==t['lost']['trace']
        alt=read(P/f'witness/live-{id}.json')
        assert alt['timeline_same_as_archive'] and t['lost']['cache']==alt['api'][GPU]
        assert t['independent']['numerator']/t['independent']['denominator']==float(r['after'])
        assert t['changed']==[GPU] and not t['unlinked']
        assert r['decision']=='review_only' and native[i]['current']['rates'] is None
        assert not by[id]['latest']=='True'
        for name,tag,decode in [('agg.json','aggregate_sha',False),('server.gz','server_sha',True),('profiles.gz','profile_sha',True)]:
            file=P/'witness/inputs'/(id+'-'+name)
            with (gzip.open if decode else open)(file,'rb') as f:assert hashlib.file_digest(f,'sha256').hexdigest()==r[tag]
    migration=table('migration.csv')
    assert C(x['id'] for x in migration)=={str(i):32 for i in range(438848,438862)}
    assert len(table('hold.csv'))==57
    assert not {x['id'] for x in d}.intersection(x['id'] for x in migration+table('hold.csv'))
    chart=read(P/'frontier/summary.json')
    assert chart['public_baselines']==268 and chart['changed']==dict(release=0,migration=8,failed=0,historical=0)
    assert chart['frontier_changes']==dict(release=0,migration=4,failed=0,historical=0)
    assert not match_bulk([{'rows':[{'conc':1},{'conc':1}]}],{'conc':1})
    assert not match_bulk([{'rows':[{'conc':1,'metric':4}]}],{'conc':1,'metric':5})
    assert cmp(3,[3,4])=='ambiguous' and cmp(3,[])=='unknown'
    assert not close(None,0) and not feature({GPU:0.4},{GPU:0.3},{GPU:0.6})
    assert feature({},{},{GPU:0.5})
    assert not bool(rates({'current':{'rates':None}}))
    for f in ('report.md','README.md'):
        txt=(P/f).read_text()
        assert '{{' not in txt
        for url in re.findall(r'\]\(([^)]*)\)',txt):
            if not url.startswith(('http','#')):assert (P/url.split('#')[0]).exists(),url
    print('Audit invariants, source identities, historical ordering, plans and public frontiers verified.')
if __name__=='__main__':main()
