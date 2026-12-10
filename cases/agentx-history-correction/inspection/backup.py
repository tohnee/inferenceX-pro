"""Export the ten row images saved by the correction transaction. Offline audit only."""
import gzip,json,os,sys
from pathlib import Path
from state import guard,sql,digest,load
def check(out):
    path=out/'journal-images.jsonl.gz'
    images=list(map(json.loads,gzip.open(path)))
    plan=load(out/'plan.json')
    entries={(x['point_id'],role):x[role] for x in plan['entries'] for role in ['original','replacement'] if x[role]}
    assert len(images)==len(entries)==10
    for image in images:
        e=entries.pop((image['point_id'],image['role']))
        assert e['row_sha256']==digest(image['row_data'].encode())
        assert e['links_sha256']==digest(image['gpu_links'].encode())
        assert image['binding']==e['binding']
        assert json.loads(image['row_data'])['id']==e['id']
    print('10 journal images match approved row and link hashes')
if __name__=='__main__':
    if sys.argv[1]=='export':
        guard()
        out=Path(os.environ['OUTPUT'])
        lines=sql("""begin read only;
        select (c || jsonb_build_object('row_data', (c->'row_data')::text,'gpu_links',(c->'gpu_links')::text))::text
        from lab.correction_batch b, jsonb_array_elements(b.snapshot) c
        order by c->>'point_id',c->>'role';
        commit;""")
        (out/'journal-images.jsonl.gz').write_bytes(gzip.compress((lines+'\n').encode(),mtime=0))
    else:out=Path(sys.argv[2])
    check(out)
