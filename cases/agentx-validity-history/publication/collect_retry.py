"""Supplement to collect_cases.py. Read only public GitHub metadata, logs, and GCS siblings."""
from collect_cases import *
d=here/'445010'
manifest={}
for aid in (11881350124,11874035970):
    meta=gh(f'{REPO}/actions/artifacts/{aid}')
    target=d/(str(aid)+'.zip')
    if not target.exists():target.write_bytes(gh_raw(f'{REPO}/actions/artifacts/{aid}/zip'))
    assert meta['digest']=='sha256:'+hashlib.sha256(target.read_bytes()).hexdigest()
    manifest[str(aid)]=select(meta,'id name size_in_bytes created_at digest workflow_run')
write(d/'siblings.json',manifest)
for pt,ids in [(445010,[115523679947,115682983722,115724926329]),(439242,[92752700218,92922768134,92978751471])]:
    records=[]
    for job in ids:
        obj=gh(f'{REPO}/actions/jobs/{job}')
        r=select(obj,'id run_id run_attempt name conclusion started_at completed_at html_url')
        r['failed_steps']=[s['name'] for s in obj['steps'] if s['conclusion']=='failure']
        records.append(r)
    write(here/str(pt)/'jobs.json',records)
l=gh_raw(f'{APP}/actions/jobs/116606047684/logs').decode().splitlines()
lines=[]
for n,s in enumerate(l):
    if '\x1b' in s:continue
    if '11881350124' in s or '11868038479' in s or '11868197219' in s or '11874035970' in s or '11874120780' in s or ('[5/11]' in s or '[6/11]' in s or '[11/11]' in s):
        lines.append(s)
        if '[' in s:lines.extend(x for x in l[n+1:n+12] if any(t in x for t in ['rows:', 'config','mapped rows']) and len(x)<260)
(d/'ingest-order.txt').write_text('\n'.join(lines)+'\n')
