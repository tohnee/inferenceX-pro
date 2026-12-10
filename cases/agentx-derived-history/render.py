from pathlib import Path
import json,csv,gzip,re
from markdown_it import MarkdownIt
P=Path(__file__).resolve().parent
def read(f):return (P/f).read_text()
def table(f):return list(csv.DictReader(open(P/f)))
def text(f,s):(P/f).write_text(s)
def wrap(s):
 return '<!doctype html><html lang="zh-CN"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>AgentX 历史发布核查</title><link rel="stylesheet" href="style.css"></head><body><nav><a href="report.html">AgentX　历史发布核查</a><a href="explore.html">逐点检索与前沿</a></nav>'+s+'</body></html>'
mixed=table('results/mixed.csv')
a=json.loads(read('results/summary.json'))['counts']
v=dict(no_signature=a['status']['no_signature'],unverifiable=a['status']['unverifiable'],partial=a['status']['unverifiable']-284,
       full=a['request_level']['full'],summary_only=a['request_level'].get('summary',0),native=a['cache_test']['timeslices'],csv_only=a['cache_test']['csv'],csv_unresolved=a['why']['csv_diff'])
v.update({'log_'+s:a['log_identity'].get(s,0) for s in ('same','other','ambiguous','unknown')})
v={k:format(x,',') for k,x in v.items()}
v['mixed_table']='| 点 ID | 性能工件 | 请求及服务器工件 | 主日志对应的测量工件 | 主日志核验 |\n|---|---:|---:|---:|---|\n'+'\n'.join('| #'+r['id']+' | '+r['raw']+' | '+r['timeline_raw']+' | '+r['log_raw']+' | '+('全文' if r['log_test']=='whole' else '前缀')+' |' for r in mixed)
cases=[('csv_diff','CSV 比值与 API 不同，未完成完整时间片复算'),('guard_or_no_data','现行时间片算法返回空，缺有效分母或触发保护'),('no_counts','CSV 无可用比值或缺少计数文件，未能生成时间片比值'),('no_full_latency_samples','旧口径无可用完整响应样本')]
v['unknown_table']='| 未闭合的主要原因 | 点数 |\n|---|---:|\n| 原件不可归属 | 284 |\n'+'\n'.join('| '+tag+' | '+str(a['why'].get(k,0))+' |' for k,tag in cases)
md='\n'.join(read(f+'.template') for f in ['report','methods','limits'])
for k,x in v.items():md=md.replace('{{'+k+'}}',x)
assert '{{' not in md
text('report.md',md)
m=MarkdownIt('commonmark',{'html':False}).enable('table')
html=m.render(md).replace('<table>','<section><table>').replace('</table>','</table></section>')
text('report.html',wrap(html))
cols='id date model hardware raw agg trace_id timeline_raw log_raw server_raw request_level cache_test receipt_writes run status why'.split()
rows=[[r[k] for k in cols] for r in table('results/points.csv')]
charts={}
for r in map(json.loads,gzip.open(P/'frontier/projections.jsonl.gz')):
 o=r['opts']
 if r['tag']!='run' or o['best']!='false':continue
 kind={31042542308:'migration',38580932618:'release'}.get(int(o['runId']))
 if kind and (kind!='release' or (o['gpus']=='b200' and o['precisions']=='fp8')):
    charts[kind+'-'+o['percentile']]={k:r['variants'][k] for k in ('public',kind)}
data=json.dumps(dict(rows=rows,cols=cols,hist=table('results/historical-fields.csv'),charts=charts),separators=(',',':')).replace('<','\\u003c')
text('explore.html',wrap(read('explore.template').replace('__DATA__',data)))
