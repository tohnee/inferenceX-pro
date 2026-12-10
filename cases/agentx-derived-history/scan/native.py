"""Evaluate archived counters using the checked-in chart functions at the exact release revision."""
import gzip,hashlib,json,os,re,subprocess,sys,tempfile,shutil,functools
from pathlib import Path
HERE=Path(__file__).resolve().parent
APP=HERE.parents[2]/'InferenceX-app'
DEPS=HERE.parents[1]/'agentx-ingest-idempotence/worktrees/InferenceX-app/packages/db/node_modules'
PIN='3aa13aded9b8636c8c1ef3594f8a75303415ee7f'
THRESHOLD=128*1024**2
@functools.lru_cache(None)
def checkout(commit):
    d=work/'code'/commit
    if not (d/'rate.ts').exists():
        d.mkdir(exist_ok=True,parents=True)
        archive=subprocess.check_output(['git','-C',APP,'archive',commit,'packages/db/src'])
        subprocess.run(['tar','-xf','-','-C',d],input=archive,check=True)
        (d/'node_modules').symlink_to(DEPS.resolve(),target_is_directory=True)
        code=(d/'packages/db/src/etl/trace-replay-ingest.ts').read_text()
        m=re.search(r'function (cacheHitRatesFrom\w+)\(.*?\n\}',code,re.S)
        assert m,commit
        (d/'rate.ts').write_text(m[0]+'\nexport { '+m[1]+' as rate };')
    shutil.copy(HERE/'native.ts',d/'native.ts')
    cmd=['bun','--no-install',d/'native.ts']
    keys=json.loads(subprocess.check_output(cmd+['keys']))
    assert keys
    return cmd,set(keys)
# Match level-one phase boundaries and keys of the measured metrics in AIPerf's pretty-printed JSON.
marker=re.compile(rb'\n(?:  "(metrics|warmup_metrics)": \{|    "([^"\n]+)": \{|  \})')
def reduced(path,dest,wanted):
    h=hashlib.sha256()
    total=0
    carry=b''
    phase=None
    keep=False
    temp=dest.with_suffix('.part')
    with gzip.open(path) as f,temp.open('wb') as out:
        out.write(b'{')
        while True:
            b=f.read(2**21)
            total+=len(b);h.update(b)
            data=carry+b
            last=data.rfind(b'\n') if b else len(data)
            if last<0:last=0
            carry=data[last:]
            pos=0
            for m in marker.finditer(data,0,last):
                if keep:out.write(data[pos:m.start()])
                key=m[2]
                if m[1]:
                    phase=m[1]
                    out.write(b'"'+phase+b'":{')
                elif not key and phase:
                    phase=None
                    out.write(b'},')
                keep=bool(key and phase and key.decode() in wanted)
                pos=m.start()
            if keep:out.write(data[pos:last])
            if not b:break
        out.write(b'}')
    if total<=THRESHOLD:
        with gzip.open(path) as f,dest.open('wb') as w:shutil.copyfileobj(f,w)
    else:
        data=temp.read_bytes()
        # Filtered top-level keys can leave trailing commas.
        data=data.replace(b'},}',b'}}').replace(b'},}',b'}}')
        dest.write_bytes(data)
    temp.unlink()
    return total,h.hexdigest()
def task(r):
    path=work/'server'/f"{r['id']}.gz"
    if not path.exists():return
    output=work/'rates'/f"{r['id']}.json"
    if output.exists() and (not r.get('sha') or json.load(open(output)).get('sha')==r['sha']):return
    codes={tag:checkout(c) for tag,c in [('current',PIN),('historical',r.get('sha'))] if c}
    dest=work/('in-'+str(os.getpid())+'.json')
    size,sha=reduced(path,dest,set.union(*(keys for cmd,keys in codes.values())))
    result={**r,'size':size,'server_sha':sha}
    try:
        for tag,(cmd,keys) in codes.items():
            data=subprocess.check_output(cmd+[dest,json.dumps(r['context']),'filter' if size>THRESHOLD else 'all'],stderr=subprocess.PIPE)
            result[tag]=json.loads(data)
        output.write_text(json.dumps(result))
    finally:dest.unlink()
if __name__=='__main__':
    work=Path(sys.argv[1]);(work/'rates').mkdir(exist_ok=True)
    seen=set()
    while True:
        to=[r for r in json.load(open(work/'native.json')) if r['id'] not in seen and (work/'server'/f"{r['id']}.gz").is_file()]
        if not to:break
        for r in sorted(to,key=lambda x:(bool(x['sha']),(work/'server'/f"{x['id']}.gz").stat().st_size)):
            seen.add(r['id'])
            try:task(r)
            except subprocess.CalledProcessError as e:print(r['id'],e.stderr[-230:] if e.stderr else e.returncode,flush=True)
            except Exception as e:print(r['id'],type(e).__name__,str(e)[:90],flush=True)
