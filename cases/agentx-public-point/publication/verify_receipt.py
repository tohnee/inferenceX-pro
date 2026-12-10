"""Offline cross-check of the publication receipt, workflow linkage, and benchmark identity."""
import hashlib, json, zipfile
from pathlib import Path
here=Path(__file__).resolve().parent
def load(name): return json.loads((here/name).read_text())
pr,merge,app=load('pr.json'),load('47223955139.json'),load('47224036656.json')
assert pr['number']==5375 and pr['merged'] and pr['merge_commit_sha']==merge['head_sha']
assert merge['id']==47223955139 and app['id']==47224036656
assert merge['conclusion']==app['conclusion']=='success' and merge['run_attempt']==app['run_attempt']==1
comments=load('comments.json')
assert any(c['body'].strip()=='/use 47192298516' for c in comments)
cb=next(c['body'] for c in comments if c['id']==7395155899)
assert all(s in cb for s in ['production','47192298516','47223955139','47224036656'])
artifact=load('artifact.json')
assert artifact['workflow_run']['id']==app['id'] and artifact['workflow_run']['head_sha']==app['head_sha']
assert artifact['digest']=='sha256:'+hashlib.sha256((here/'power-publication.zip').read_bytes()).hexdigest()
with zipfile.ZipFile(here/'power-publication.zip') as z:
    for n in z.namelist(): assert z.read(n)==(here/n).read_bytes()
with zipfile.ZipFile(here.parent/'evidence/archives/15776675691.zip') as z:
    official=json.loads(z.read(z.namelist()[0]))
for name in ['power-publication.json','power-publication.json.verification.json']:
    report=load(name)
    assert report['runId']==47192298516 and report['runAttempt']==1
    matches=[p for p in report['telemetry']['points'] if p['benchmarkResultId']==448824]
    assert len(matches)==1
    point=matches[0]
    ident=point['identity']
    for key in ['recipe_fingerprint','image','conc','framework','precision']:
        assert ident[key]==official[key],key
    assert ident['prefill_tp']==official['tp']==8
    assert ident['hardware']=='b300' and ident['model']==official['infmax_model_prefix']=='glm5.3'
    assert ident['spec_method']==official['spec_decoding']=='mtp'
assert report['status']=='matched' and point['storage']['status']=='complete' and point['api']['status']=='readable'
assert point['linkedSeriesIds']==[7236]
print(json.dumps(dict(point=448824,source=report['runId'],merge=merge['id'],app=app['id'],
    app_commit=app['head_sha'],identity=ident,telemetry=point['linkedSeriesIds'],
    status=report['status'],storage=point['storage']['status'],api=point['api']['status'],
    digest=artifact['digest']),indent=2))
