"""Run a bounded set of independent extractors over compressed raw request members."""
from pathlib import Path
import sys,subprocess,concurrent.futures
src,out=map(Path,sys.argv[1:3])
out.mkdir(exist_ok=True,parents=True)
seen=set()
def worker(files):
    subprocess.run(['bun','--no-install',Path(__file__).with_name('measure.ts'),out,*files],check=True)
with concurrent.futures.ThreadPoolExecutor(2) as pool:
    while True:
        files=sorted(f for f in src.glob('*.gz') if f not in seen and not (out/(f.stem+'.json')).exists())
        if not files:break
        seen.update(files)
        print('computing',len(files),flush=True)
        list(pool.map(worker,[files[i:i+20] for i in range(0,len(files),20)]))
