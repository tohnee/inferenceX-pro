"""Read-only verification of every checked-out blob against Git and the study inventory."""
import hashlib,json,os,subprocess,sys
from pathlib import Path
root=Path(__file__).resolve().parents[2]
idx=root/'reports/index'
def git(p,*args):return subprocess.check_output(['git','-C',str(p),*args])
out={}
summary=json.loads((idx/'summary.json').read_text())
for repo,owners in summary.items():
    p=root/repo
    entries=[json.loads(l) for l in (idx/(repo+'.jsonl')).open()]
    out[repo]={}
    for owner,summaryrow in owners.items():
        folder=p/owner
        head=git(folder,'rev-parse','HEAD').decode().strip()
        assert head==summaryrow['revision']
        clean=not git(folder,'status','--porcelain','--untracked-files=all')
        assert clean,(repo,owner)
        origin=git(folder,'remote','get-url','origin').decode().strip()
        assert origin.removesuffix('.git')==summaryrow['origin']
        git(folder,'fsck','--full','--no-dangling')
        tree={}
        for pair in git(folder,'ls-tree','-rz','HEAD').split(b'\0')[:-1]:
            info,path=pair.decode().split('\t',1)
            mode,typ,oid=info.split()
            tree[(Path(owner)/path).as_posix()]=(mode,oid)
        included=[d for d in entries if d['owner']==owner]
        links=0
        assert len(included)==len(tree)==summaryrow['entries']
        for d in included:
            path=p/d['path'];assert tree.pop(d['path'])==(d['mode'],d['oid'])
            if d['mode']=='160000':
                assert git(path,'rev-parse','HEAD').decode().strip()==d['oid'];links+=1;continue
            raw=os.readlink(path).encode() if d['mode']=='120000' else path.read_bytes()
            assert hashlib.sha256(raw).hexdigest()==d['sha256'],path
            assert hashlib.sha1(b'blob '+str(len(raw)).encode()+b'\0'+raw).hexdigest()==d['oid'],path
        assert not tree
        missing=sum(x.startswith(b'?') for x in git(folder,'rev-list','--all','--objects','--missing=print').splitlines())
        out[repo][owner]=dict(head=head,origin=origin,branch=git(folder,'rev-parse','--abbrev-ref','HEAD').decode().strip(),commit_date=git(folder,'log','-1','--format=%cI').decode().strip(),shallow=git(folder,'rev-parse','--is-shallow-repository').strip()==b'true',missing_reachable_objects=missing,working_tree_clean=clean,git_fsck='passed',blobs_verified=len(included)-links,gitlinks_verified=links)
print(json.dumps(out,indent=2))
