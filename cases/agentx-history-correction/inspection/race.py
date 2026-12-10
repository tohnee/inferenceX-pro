"""Exercise simultaneous invocations on the already rolled-back local lab.
Hold a barrier so both commands must actually queue for the same table lock.
"""
import json,os,subprocess,sys,time
from pathlib import Path
from state import ROOT,guard,neighbors,logical,snapshot,sql,save,read

def race(cmd):
    guard()
    child=[sys.executable,'-B',str(ROOT/'correction/run.py'),cmd]
    holder=subprocess.Popen(['psql','-XAtq','-v','ON_ERROR_STOP=1'],stdin=subprocess.PIPE,stdout=subprocess.PIPE,text=True)
    pair=[]
    try:
        holder.stdin.write("begin;lock lab.guard in share row exclusive mode;select 'held';\n")
        holder.stdin.flush()
        assert holder.stdout.readline().strip()=='held'
        pair=[subprocess.Popen(child,stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True) for _ in range(2)]
        deadline=time.monotonic()+40
        while time.monotonic()<deadline:
            waiting=int(sql("select count(*) from pg_locks where relation='lab.guard'::regclass and not granted and mode='ShareRowExclusiveLock'"))
            if waiting==2:break
            for p in pair:
                if p.poll() is not None:raise RuntimeError(p.communicate())
            time.sleep(.03)
        else:raise RuntimeError("Both invocations did not reach barrier")
        holder.communicate('commit;\n',timeout=10)
        results=[]
        for p in pair:
            o,e=p.communicate(timeout=45)
            if p.returncode:raise RuntimeError(e)
            results.append(json.loads(o))
        assert sorted(result['changed'] for result in results)==[0,7]
        assert {result['status'] for result in results}=={'noop','applied' if cmd=='apply' else 'rolled_back'}
        return dict(blocked_at_barrier=waiting,results=sorted(results,key=lambda x:x['changed']))
    finally:
        for p in [holder,*pair]:
            if p.poll() is None:p.kill();p.wait()
def main():
    out=Path(os.environ['OUTPUT'])
    before=read(out/'state','rollback')
    assert snapshot()==before
    report={}
    for cmd,stage in [('apply','after'),('rollback','before')]:
        report[cmd]=race(cmd)
        snap=snapshot()
        ref=read(out/'state',stage)
        assert logical(snap)==logical(ref) and snap['sequences']==ref['sequences']
        report[cmd]['unchanged_neighbors']=neighbors(before['points'],snap['points'])
        assert report[cmd]['unchanged_neighbors']==568
        report[cmd]['matched_sequential_state']=True
    save(out/'race.json',report)
    print('Verified 2 concurrent apply + 2 concurrent rollback')
if __name__=='__main__':main()
