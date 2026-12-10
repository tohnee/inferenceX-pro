"""Tie the legacy cohort to its upstream production dispatch and App candidate."""
import sys,json
from pathlib import Path
here=Path(__file__).resolve().parent
sys.path.insert(0,str(here.parents[1]/'agentx-validity-history/audit'))
import trace
trace.CACHE=Path(sys.argv[1])/'legacy-cache';trace.CACHE.mkdir(exist_ok=True)
data=trace.trace((31042542308,[]))
(here/'legacy.json').write_text(json.dumps(data,indent=2)+'\n')
