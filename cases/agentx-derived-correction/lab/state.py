"""Independent full-table, sequence and point observations around the correction."""
import gzip
import importlib.util
import os
from pathlib import Path
import re
import sys

CASE=Path(__file__).resolve().parents[1]
PRIOR=CASE.parent/'agentx-history-correction/inspection/state.py'
spec=importlib.util.spec_from_file_location("observation",PRIOR)
old=importlib.util.module_from_spec(spec)
spec.loader.exec_module(old)
STAGES=("pristine","before","dry-run","after","repeat","reingest","rollback","rollback-repeat")
POINTS={"439242","440062","445010"}
save, load, logical = old.save, old.load, old.logical


def guard():
    work=Path(os.environ["WORK"])
    if not (re.fullmatch(r"/tmp/ixderived\.[a-zA-Z0-9]{8}",str(work))
            and os.environ["PGHOST"]==str(work)
            and os.environ["PGDATABASE"] in ("derived_lab","derived_probe")
            and (work/"pg/postmaster.pid").exists()
            and old.sql("show data_directory")==str(work/"pg")):
        raise RuntimeError("Expected the private cluster created by lab/run.sh")
    return work


old.guard=guard
old.STAGES=STAGES
old.IDS=POINTS
old.NEW=set()


def delta(a,b):
    return sorted(k for k in a.keys()|b.keys() if a.get(k)!=b.get(k))


def versions(a):
    return {k:v["versions"] for k,v in a["tables"].items()}


def capture(stage):
    old.capture(stage)
    sql="""select json_build_array('rows',b.id,to_jsonb(b)) from benchmark_results b
           where id in (439242,440062,445010)"""
    rows=old.aggregate(old.sql(sql))['rows']
    save(Path(os.environ['OUTPUT'])/'state'/f'{stage}-rows.json',rows)


def check(out):
    states={stage:old.read(out/'state',stage) for stage in STAGES}
    rows={stage:load(out/'state'/f'{stage}-rows.json') for stage in STAGES}
    assert logical(states["pristine"])==logical(states["after"])
    base=states["before"]
    assert set(base["points"])>=POINTS and len(base["points"])==980
    assert states["dry-run"]==base
    assert states["after"]==states["repeat"]
    assert states["rollback"]==states["rollback-repeat"]
    assert rows["pristine"]==rows["after"]==rows["repeat"]==rows["reingest"]
    assert rows["before"]==rows["dry-run"]==rows["rollback"]==rows["rollback-repeat"]
    for point in POINTS:
        assert delta(rows["before"][point],rows["after"][point])==["metrics"]
        assert rows["after"][point]["id"]==int(point)
    changes={}
    for first,last in zip(STAGES,STAGES[1:]):
        a,b=states[first],states[last]
        assert len(b["tables"])==33 and len(b["sequences"])==12
        assert old.neighbors(a["points"],b["points"])==977
        for name in old.DIRTY:
            assert b["tables"][name]["rows"]==0
        changes[last]=dict(logical=delta(logical(a),logical(b)),
                           physical=delta(versions(a),versions(b)),
                           sequences=delta(a['sequences'],b['sequences']))
        if last in ("after","rollback"):
            assert changes[last]["logical"]==["benchmark_results"]
            assert not changes[last]["sequences"]
        elif last in ("dry-run","repeat","rollback-repeat"):
            assert not any(changes[last].values())
    return dict(stages=changes, neighbors=977, rows=980,
                rollback_diff=delta(logical(base),logical(states['rollback'])),
                rollback_sequence_diff=delta(base['sequences'],states['rollback']['sequences']))


if __name__=='__main__':
    if not __debug__:
        raise ValueError("Assertions required")
    mode=sys.argv[1]
    if mode=='capture':
        capture(sys.argv[2])
    else:
        out=Path(sys.argv[2])
        result=check(out)
        file=out/'state/summary.json'
        if '--write' in sys.argv:
            save(file,result)
        else:
            assert result==load(file)
        print(result)
