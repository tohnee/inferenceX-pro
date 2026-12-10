"""Read the bulk files that produced actual duplicate-row acknowledgements."""
from parse import *
sys.path.insert(0,str(ROOT.parent/'agentx-validity-history/backup'))
import list_gcs as g
import members as m
import io,zipfile
from urllib.parse import quote
def fetch(a):
    r=m.span(m.direct(a),a['size'],0,a['size'])
    with zipfile.ZipFile(io.BytesIO(r)) as z:
        name,=[f for f in z.namelist() if f.endswith('agg_bmk.json')]
        b=z.read(name);rows=json.loads(b)
    return dict(id=a['artifact_id'],ref=a,sha=m.sha(b),zip_sha=m.sha(r),rows=rows)
def month(p):
    return list(g.page(p,dict(matchGlob='**/artifacts/results_bmk_*.zip')))
if __name__=='__main__':
    cat=m.catalog()
    wanted={j['source'] for j in parse() if any(f['path'].startswith('results_bmk/') and f['dup'] for f in j['files'])}
    with m.concurrent.futures.ThreadPoolExecutor(3) as pool:
        for rows in pool.map(month,('2026-08','2026-09','2026-10')):
            for r in rows:
                hit=re.search(r'_(\d+)/artifacts/results_bmk_(\d+).zip$',r['name'])
                if hit and int(hit[1]) in wanted:
                    i=int(hit[2]);cat[i]=dict(source='gcs',artifact_name='results_bmk',artifact_id=i,size=int(r['size']),
                        run_id=int(hit[1]),url=g.URL+quote(r['name'],safe='/')+'?generation='+r['generation'])
    assets=[a for a in cat.values() if a['artifact_name']=='results_bmk' and a['run_id'] in wanted]
    print(len(wanted),len(assets),flush=True)
    m.collect(S/'bulk.jsonl.gz',assets,fetch,8)
