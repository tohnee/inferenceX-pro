"""Collect a daily GCS listing from list_gcs.py into the shared artifact schema."""
from list_gcs import *
from urllib.parse import quote
import sys,collections
rx=re.compile(r'^(?P<date>\d{4}-\d{2}-\d{2})/.+_(?P<run_id>\d{10,})/artifacts/(?P<artifact_name>.+)_(?P<artifact_id>\d+)\.zip$')
def transform(path):
    for f in sorted(Path(path).glob('*.jsonl.gz')):
        for line in gzip.open(f,'rt'):
            d=json.loads(line);m=rx.fullmatch(d['name']);assert m,d
            yield {'run_id':int(m['run_id']),'artifact_id':int(m['artifact_id']),'artifact_name':m['artifact_name'],
                   'size':int(d['size']),'source':'gcs','url':URL+quote(d['name'],safe='/')+'?generation='+d['generation'],
                   'date':m['date'],'md5Hash':d['md5Hash'],'crc32c':d['crc32c'],'generation':d['generation']}
if __name__=='__main__':
    write_gz(Path(sys.argv[2]) if len(sys.argv)>2 else HERE/'artifacts.jsonl.gz',transform(sys.argv[1]))
