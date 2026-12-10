from pathlib import Path
import sys,json,csv,subprocess,os,shutil
F=Path(__file__).resolve().parent
sys.path.insert(0,str(F.parent/'scan'))
from audit import csvout,dump,gzout,lines,C
def read(fp):return list(csv.DictReader(open(fp)))
def run(t,result,out):
  out.mkdir(exist_ok=True,parents=True)
  http={r['id']:r['body'] for r in lines(F/'http.jsonl.gz')}
  inp=dict(panels=json.load(open(F/'panels.json')),http=http,dry=read(result/'dry-run.csv')+read(result/'migration.csv'),historical=read(result/'historical-fields.csv'),held=read(result/'hold.csv'))
  (t/'input').write_text(json.dumps(inp))
  d=t/'readapp/packages/app'
  shutil.copyfile(F/'compute.ts',d/'history-project.ts')
  subprocess.run(['bun','--no-install','history-project.ts',t],check=True,cwd=d,env=dict(PATH=os.environ['PATH'],HOME=os.environ['HOME'],TZ='UTC'))
  raw=json.load(open(t/'output'));gzout(out/'projections.jsonl.gz',raw)
  table=[];diff=[];counts=C();n=C()
  for row in raw:
    src=row['variants']
    for name,left,right in [('release','public','release'),('migration','public','migration'),('failed','public','failed'),('historical','projectBefore','projectAfter')]:
        a={r['id']:r for r in src[left]};b={r['id']:r for r in src[right]}
        fa={x for x,r in a.items() if r['frontier']};fb={x for x,r in b.items() if r['frontier']}
        changed=[x for x in sorted(a.keys()|b.keys()) if a.get(x)!=b.get(x)]
        m=dict(path=row['path'],scenario=name,scope=row['tag'],pct=row['opts']['percentile'],best=row['opts']['best'])
        counts[name]+=bool(changed);n[name]+=bool(fa!=fb)
        fmt=lambda s:','.join(str(x) for x in sorted(s))
        table.append(dict(**m,points=len(a),changed=fmt(changed),frontier_before=fmt(fa),frontier_after=fmt(fb),entered=fmt(fb-fa),left=fmt(fa-fb)))
        for x in changed:
            d=dict(**m,id=x)
            for tag,v in [('before',a.get(x,{})),('after',b.get(x,{}))]:
                for k in ['x','y','frontier','bestPerSku']:d[tag+'_'+k]=v.get(k)
            diff.append(d)
  csvout(out/'panels.csv',table);csvout(out/'changes.csv',diff)
  dump(out/'summary.json',dict(public_baselines=len(raw),total_comparisons=len(table),changed=dict(counts),frontier_changes=dict(n),member_changes=len(diff)))
if __name__=='__main__':run(Path(sys.argv[1]),Path(sys.argv[2]) if len(sys.argv)>2 else F.parent/'results',Path(sys.argv[3]) if len(sys.argv)>3 else F)
