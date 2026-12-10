"""核对点详情时序的逐请求字段，从同批 CI 工件对齐公开请求图数据。"""
import argparse, collections, datetime, gzip, hashlib, json, math, pathlib, subprocess, zipfile
HERE=pathlib.Path(__file__).resolve().parent
IDS={448824:'15774731626.zip',448827:'15776674279.zip'}
BASE='https://inferencex.semianalysis.com/api/v1/request-chart-data?id='
def q90(values):
    a=sorted(values)
    p=(len(a)-1)*0.9
    i=math.floor(p)
    return a[i]+(a[math.ceil(p)]-a[i])*(p-i)
def rd(x):
    return None if x is None else math.floor(x*1000+0.5)/1000
def verify(directory,archives,online):
    results={}
    for id,name in IDS.items():
        f=directory/f'{id}.json.gz'
        if online:
            blob=subprocess.check_output(['curl','-fLsS','--max-time','60','--compressed',BASE+str(id)])
            if blob[:2]==bytes((31,139)):blob=gzip.decompress(blob)
            wire=json.loads(blob)
            f.write_bytes(gzip.compress(blob,mtime=0))
        else:
            blob=gzip.decompress(f.read_bytes())
            wire=json.loads(blob)
        records=wire['requests']
        in_phase=lambda x:wire['phases'][x[1]]=='profiling'
        first=min(r[2] for r in records if in_phase(r))
        assert all((r[2]>=first)==in_phase(r) for r in records)
        live=[r for r in records if in_phase(r) and not r[8]]
        cc,ff,wire_counts=collections.Counter(),collections.Counter(),collections.Counter()
        num_tpot=0
        with zipfile.ZipFile(archives/name) as z, z.open('aiperf_artifacts/profile_export.jsonl') as fh:
            for line in fh:
                r=json.loads(line)
                meta=r['metadata']
                if meta['benchmark_phase']!='profiling' or meta.get('was_cancelled'):continue
                m=r.get('metrics') or {}
                def val(k):return (m.get(k) or {}).get('value')
                if val('time_per_output_token') is not None:num_tpot+=1
                key=(meta.get('conversation_id'),val('input_sequence_length'),val('output_sequence_length'),rd(val('time_to_first_token')))
                cc[key+(rd(val('inter_token_latency')),)] += 1
                ff[key+(rd(val('full_response_inter_token_latency')),)] += 1
        for r in live:
            key=(wire['cids'][r[0]],r[6],r[7],r[4])
            wire_counts[key+(r[5],)] += 1
        assert num_tpot==0
        assert wire_counts==cc, (id, len(wire_counts-cc),len(cc-wire_counts))
        assert wire_counts!=ff
        itls=[r[5] for r in live if r[5] is not None and r[5]>0]
        ttfts=[r[4] for r in live if r[4] is not None and r[4]>0]
        results[str(id)]={
            'endpoint':BASE+str(id),'decoded_http_sha256':hashlib.sha256(blob).hexdigest(),
            'raw_archive':name, 'raw_archive_sha256':hashlib.sha256((archives/name).read_bytes()).hexdigest(),
            'wire_version':wire['version'],'n_noncancelled_profile_records':len(live),
            'n_positive_tpot_ms':len(itls),'n_positive_ttft_ms':len(ttfts),
            'n_explicit_time_per_output_token':num_tpot,
            'matched_content_ms':sum((wire_counts & cc).values()),
            'matched_full_ms':sum((wire_counts & ff).values()),
            'n_unique_alignment_keys':len(set(k[:-1] for k in cc)),
            'cumulative_p90_tpot_ms':q90(itls),'cumulative_p90_ttft_s':q90(ttfts)/1000,
            'cumulative_p90_interactivity':1000/q90(itls)}
    return results
if __name__=='__main__':
    ap=argparse.ArgumentParser()
    ap.add_argument('directory',type=pathlib.Path)
    ap.add_argument('--archives',type=pathlib.Path,default=HERE.parent/'evidence/archives')
    ap.add_argument('--offline',action='store_true')
    opts=ap.parse_args()
    if not opts.offline:opts.directory.mkdir(parents=True,exist_ok=False)
    data=verify(opts.directory,opts.archives,not opts.offline)
    s=json.dumps(data,indent=2)+'\n'
    if not opts.offline:(opts.directory/'selected.json').write_text(s)
    else:assert json.loads((opts.directory/'selected.json').read_text())==data
    print(s)
