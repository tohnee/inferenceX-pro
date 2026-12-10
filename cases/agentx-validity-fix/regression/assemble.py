"""Merge nonoverlapping shards produced by run.sh into one archived directory."""
import gzip
import json
import sys
from pathlib import Path

def key(item):return item['mode'],item['id'],item['state']

def merge(dst,folders):
    output={};trials={};receipts={}
    for folder in folders:
        for trial in json.loads((folder/'trials.json').read_bytes()):
            assert key(trial) not in trials
            trials[key(trial)]=trial
        for item in map(json.loads,gzip.open(folder/'receipts.jsonl.gz')):
            assert key(item) not in receipts
            receipts[key(item)]=item
        for f in folder.glob('*.json'):
            if f.name=='trials.json':continue
            obj=output.setdefault(f.name,{})
            for id,triplet in json.loads(f.read_bytes()).items():
                states=obj.setdefault(id,{})
                for state,row in triplet.items():
                    assert state not in states,(f,id,state)
                    states[state]=row
    assert trials.keys()==receipts.keys()
    output['trials.json']=[trials[k] for k in sorted(trials)]
    dst.mkdir(exist_ok=True,parents=True)
    for name,data in output.items():(dst/name).write_text(json.dumps(data,indent=2,ensure_ascii=False,sort_keys=True)+'\n')
    seq=(json.dumps(receipts[k],ensure_ascii=False,sort_keys=True,separators=(',',':')).encode() for k in sorted(receipts))
    (dst/'receipts.jsonl.gz').write_bytes(gzip.compress(b'\n'.join(seq)+b'\n',mtime=0))
if __name__=='__main__':merge(Path(sys.argv[1]),list(map(Path,sys.argv[2:])))
