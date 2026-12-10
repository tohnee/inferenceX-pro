"""Download complete requested members in bounded batches, preserve reduced evidence, discard scratch copies."""
from members import *
import subprocess,tempfile
if __name__=='__main__':
 t=Path(sys.argv[1]);plan=json.load(open(sys.argv[2]))
 for mode,rows in [('profile',plan['profile']),('server',plan['server'])]:
    if mode=='server':json.dump(rows,open(t/'native.json','w'))
    folder=t/('profiles' if mode=='profile' else 'server');folder.mkdir(exist_ok=True)
    def invoke(path,*args):subprocess.run([sys.executable,'-B',ROOT/path,*args],check=True)
    # Batch by estimated size as well as count, so a batch cannot fill the local volume.
    size={r['id']:sum(v[1] for k,v in r.get('members',{}).items() if k.endswith('profile_export.jsonl' if mode=='profile' else 'server_metrics_export.json')) for r in lines(HERE/'index.jsonl.gz')}
    batches=[];buf=[];n=0
    for r in rows:
        i=r['id'] if isinstance(r,dict) else r
        if len(buf)>=180 or (buf and n+size[i]>3*2**30):batches.append(buf);buf=[];n=0
        buf.append(i);n+=size[i]
    if buf:batches.append(buf)
    for ids in batches:
        f=t/'batch.json';json.dump(ids,open(f,'w'))
        invoke('sources/target.py',mode,f,folder)
        if mode=='profile':invoke('sources/process.py',folder,t/'full')
        else:
            invoke('scan/native.py',t);invoke('sources/hash.py',folder,t/'shash')
        for id in ids:
            assert (t/('full' if mode=='profile' else 'rates')/f'{id}.json').exists(),id
            (folder/f'{id}.gz').unlink(missing_ok=True)
