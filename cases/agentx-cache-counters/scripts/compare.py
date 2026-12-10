"""Assert independent oracles, public snapshot parity, repeated writes and official frontier projections."""
import csv
import json
import sys
from pathlib import Path
from inputs import CASE, MANIFEST

def main(lab):
    evidence=CASE/"evidence"
    independent=json.loads((evidence/"recomputed.json").read_text())
    public=json.loads((evidence/"public-views.json").read_text())
    get=lambda mode,stage:json.loads((lab/mode/(stage+".json")).read_text())
    cases,front=[],[]
    base=get("base","first")
    assert base["panels"]==public["panels"] and len(base["panels"])==8
    for i,r in independent.items():
        assert base["meta"][i]==public["point_meta"][i]["server_gpu_cache_hit_rate"]==r["public_gpu_rate"]
    for mode in ("base","fixed","unknown"):
        tx=get(mode,"transactions")
        initial=get(mode,"first")
        for stage in ("aggregate","first","second","third","backfill"):
            snapshot=get(mode,stage)
            assert tx[stage]["competitors"]==tx["first"]["competitors"] and tx[stage]["competitors"]["n"]==29
            for point in MANIFEST:
                row=next(r for r in tx[stage]["rows"] if r["id"]==int(point))
                val=snapshot["metrics"][point].get("server_gpu_cache_hit_rate")
                assert val==row["gpu"]
                if stage!="aggregate":
                    assert val==snapshot["meta"][point]
                    assert row["trace_replay_id"]==next(r for r in tx["first"]["rows"] if r["id"]==int(point))["trace_replay_id"]
                normal=point in ("445706","445710")
                r=independent[point]
                if stage=="aggregate":
                    oracle=None if mode!="base" and r["aggregate"]>1 else r["aggregate"]
                elif mode=="base":
                    oracle=(r["current"]["rate"] if normal and stage in ("first","backfill") else r["aggregate"])
                else:
                    oracle=None if mode=="unknown" and not normal else r["recovered"]
                assert val==oracle,(mode,point,stage,val,oracle)
                cases.append(dict(mode=mode,stage=stage,point=point,trace=row["trace_replay_id"],db=val,
                                  contains_key=row["has_gpu"],point_api=val,detail_api=snapshot["meta"].get(point),
                                  metrics_md5=row["metrics_md5"],decision=json.dumps(row["decision"],separators=(",",":"))))
            if mode!="base" and stage in ("second","third","backfill"):
                assert snapshot["metrics"]==initial["metrics"] and snapshot["meta"]==initial["meta"]
                assert snapshot["panels"]==initial["panels"]
        for k,panel in initial["panels"].items():
            before={p["id"]:p for p in public["panels"][k]}
            after={p["id"]:p for p in panel}
            changed=[i for i in sorted(before.keys() & after.keys()) if before[i]!=after[i]]
            if "y_tpPerGpu" in k:assert not changed and before==after
            if mode=="fixed" and "Revenue" in k:
                if k.endswith("front"):assert after.keys()-before.keys()=={445708} and not(before.keys()-after.keys())
                else:assert changed==[445708,445709],changed
            for i in (445708,445709):
                p,q=before.get(i,{}),after.get(i,{})
                front.append(dict(mode=mode,panel=k,point=i,before_x=p.get("x"),after_x=q.get("x"),
                                  before_y=p.get("y"),after_y=q.get("y"),before_frontier=p.get("frontier"),after_frontier=q.get("frontier"),
                                  before_count=len(before),after_count=len(after),added=",".join(map(str,sorted(after.keys()-before.keys()))),
                                  removed=",".join(map(str,sorted(before.keys()-after.keys())))))
    upgraded=get("upgrade","upgraded")
    fixed=get("fixed","third")
    assert upgraded["metrics"]==fixed["metrics"] and upgraded["meta"]==fixed["meta"] and upgraded["panels"]==fixed["panels"]
    upgrade=get("upgrade","transactions")
    assert upgrade["repeatAndBatchEqual"] and upgrade["peers"]["n"]==29
    for name,records in (("points",cases),("frontiers",front)):
        with (lab/(name+".csv")).open("w",newline="") as f:
            writer=csv.DictWriter(f,fieldnames=records[0]);writer.writeheader();writer.writerows(records)
    print("Verified 60 point/stage rows, public parity on 8 panels, both read APIs, backfill, 29 peer rows and both repeat writes.")

if __name__=="__main__":main(Path(sys.argv[1]))
