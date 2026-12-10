"""Acquire the raw measurement summaries anew, keeping the statistics needed to identify each point."""
from members import *
fields='benchmark_id request_count request_latency time_to_first_token input_sequence_length output_sequence_length inter_token_latency full_response_inter_token_latency full_response_output_token_throughput_per_user benchmark_duration start_time end_time'.split()
def pull(a):
    b=member(direct(a),a['size'],a['name'],a['meta'])
    j=json.loads(b)
    return dict(id=a['artifact_id'],sha=sha(b),summary={k:j[k] for k in fields if k in j},valid=(j.get('metadata') or {}).get('submission_valid'))
if __name__=='__main__':
    out=HERE/'summaries.jsonl.gz'
    cat=catalog()
    done={r['id'] for r in lines(out) if r.get('sha')}
    collect(out,[dict(cat[r['id']],name=k,meta=v) for r in lines(HERE/'index.jsonl.gz') if r['id'] not in done for k,v in r.get('members',{}).items() if k.endswith('profile_export_aiperf.json')],pull,23)
