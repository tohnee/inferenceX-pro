"""Look up commits that were not acknowledged and explicit errors for the affected slot."""
from collect import *
def scan(item):
    run,attempt=item['artifact_id'].split('/')
    raw=call(f'runs/{run}/attempts/{attempt}/logs').content
    rows=[]
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        for n in z.namelist():
            if '/' in n or not n.endswith('.txt'):continue
            body=z.read(n)
            for ix,line in enumerate(body.decode('utf8','replace').splitlines(),1):
                if '[DB ERROR] trace_replay for ' in line and '://' not in line:
                    rows.append([n,ix,line[:400]])
    return dict(id=item['artifact_id'],sha=m.sha(raw),errors=rows)
if __name__=='__main__':
    jobs=m.lines(ROOT/'receipts/jobs.jsonl.gz')
    wanted={j['job'] for j in jobs if any('cache' in t and 'done' not in t for t in j['traces'].values())}
    m.collect(ROOT/'receipts/errors.jsonl.gz',[dict(artifact_id=i) for i in sorted(wanted)],scan,8)
