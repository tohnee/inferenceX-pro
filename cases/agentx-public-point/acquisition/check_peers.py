"""Read only the harness summary in each public ZIP via gh and HTTP Range.
Use from case root: python3 acquisition/check_peers.py [github-run-id].
gh must already have normal GitHub access. No raw log downloads required.
"""
import concurrent.futures, io, zipfile, json, subprocess as sp, re, sys, hashlib
repo='repos/SemiAnalysisAI/InferenceX/actions/'
class Remote(io.RawIOBase):
    def __init__(self,art):
        self.size=art['size_in_bytes'];self.id=art['id'];self.cache=[];self.pos=0
        self.fetch(max(0,self.size-65536),self.size)
    def fetch(self,start,end):
        data=sp.check_output(['gh','api','-H',f'Range: bytes={start}-{end-1}',repo+f'artifacts/{self.id}/zip'],timeout=45)
        if len(data)==self.size:start=0;end=self.size
        if len(data)!=end-start:raise ValueError((self.id,start,end,len(data)))
        self.cache.append((start,end,data))
    def seek(self,pos,whence=0):
        self.pos=(0,self.pos,self.size)[whence]+pos
        return self.pos
    def seekable(self):return True
    def tell(self):return self.pos
    def read(self,size=-1):
        start=self.pos;end=self.size if size==-1 else min(self.size,start+size)
        if start>=end:return b''
        for lo,hi,content in self.cache:
            if lo<=start and end<=hi:self.pos=end;return content[start-lo:end-lo]
        self.fetch(start,min(self.size,max(start+65536,end)))
        return self.read(size)
def inspect(art):
    with zipfile.ZipFile(Remote(art)) as z:
        f=next(x for x in z.namelist() if x.endswith('profile_export_aiperf.json'))
        b=z.read(f)
    meta=json.loads(b).get('metadata',{})
    return dict(artifact_id=art['id'],artifact_name=art['name'],run_id=art['workflow_run']['id'],archive_digest=art.get('digest'),member=f,member_sha256=hashlib.sha256(b).hexdigest(),metadata=meta)
def artifacts(run):
    pages=json.loads(sp.check_output(['gh','api','--paginate','--slurp',repo+'runs/'+str(int(run))+'/artifacts?per_page=100']))
    return [a for p in pages for a in p['artifacts'] if a['name'].startswith('agentic_')]
if __name__=='__main__':
    with concurrent.futures.ThreadPoolExecutor(3) as pool:
        data=list(pool.map(inspect,artifacts(sys.argv[1] if len(sys.argv)>1 else '47192298516')))
    if not data:raise ValueError('No artifacts found')
    print(json.dumps(data,indent=2))
