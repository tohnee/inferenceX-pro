"""Archive the unaltered source member bodies for the two persistent points."""
from pathlib import Path
import sys
F=Path(__file__).resolve().parent
sys.path.insert(0,str(F.parent/'sources'))
from members import *
import shutil
def run(t):
    pairs={'445708':(11917426792,11917262247),'445709':(11913011191,11912301288)}
    cat=catalog();d=F/'inputs';d.mkdir(exist_ok=True)
    for id,(i,j) in pairs.items():
        for x,suffix,tag in [(j,'.json','agg.json'),(i,'server_metrics_export.csv','metrics.csv')]:
            a=cat[x];url=direct(a);size=a['size'];names=directory(url,size)
            k,=[k for k in names if k.endswith(suffix)]
            (d/(id+'-'+tag)).write_bytes(member(url,size,k,names[k]))
        for tag in ('server','profiles'):
            shutil.copyfile(t/tag/(str(i)+'.gz'),d/(id+'-'+tag+'.gz'))
if __name__=='__main__':run(Path(sys.argv[1]))
