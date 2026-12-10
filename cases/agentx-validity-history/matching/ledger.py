"""Render a standalone, network-free point ledger from the archived matching output."""
import argparse
import gzip
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FIELDS = [
    "id",
    "category",
    "date",
    "model",
    "hardware",
    "framework",
    "precision",
    "conc",
    "github_run_id",
    "run_attempt",
    "artifact_id",
    "source",
    "url",
    "run_url",
    "member",
    "member_sha256",
    "reason",
    "submission_invalid_reasons",
    "metric_matches",
    "comparable",
    "sibling_artifact_id",
    "request_count",
    "source_repo",
    "metric_duration_coverage",
    "aiperf_version",
]

PAGE = r"""<!doctype html>
<html lang="zh-CN"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="referrer" content="no-referrer">
<title>AgentX 历史测点清单</title>
<style>
*{box-sizing:border-box}body{margin:0;background:#f4f4ed;color:#203632;font:15px/1.62 system-ui,-apple-system,sans-serif}main,header>div{max-width:1210px;padding:0 32px;margin:auto}header{background:#163c35;color:white;padding:26px 0 20px}.tag{font:11px monospace;letter-spacing:2px;color:#8fe3c0}h1{font-size:clamp(25px,4vw,38px);margin:4px 0 1px;letter-spacing:.02em}header p{color:#d5ede5;margin:0}a{color:#155e56;text-underline-offset:3px}button,input{font:inherit}button{cursor:pointer}button:focus-visible,a:focus-visible,input:focus-visible{outline:3px solid #267eb0;outline-offset:3px}#filters{display:grid;grid-template-columns:repeat(5,1fr);gap:10px;margin:22px 0 20px}button{color:inherit;background:white;border:1px solid #c3cec6;border-radius:6px;padding:5px 13px}button:disabled{cursor:default;opacity:.45}#filters button{text-align:left;padding:9px 17px;line-height:1.45}#filters b{display:block;font:600 24px/1.35 ui-monospace,monospace}#filters [aria-pressed=true]{background:#1f5549;color:white;border-color:#1f5549}#filters [data-cat=false][aria-pressed=true]{background:#873f2f;border-color:#873f2f}.toolbar,nav,footer{display:flex;align-items:center;gap:10px;flex-wrap:wrap}input{border:1px solid #95a59e;border-radius:5px;padding:7px 10px;width:min(370px,100%)}#num{margin-left:auto;color:#41584f}.sheet{overflow:auto;border:1px solid #c3cec6;border-radius:7px;margin:12px 0;background:#fff}table{border-collapse:collapse;text-align:left;width:100%;font-size:14px;white-space:nowrap}td,th{padding:9px 15px;border-bottom:1px solid #dbe4dd}th{font-size:12px;background:#e7eee8}tr:last-child td{border:0}small{display:block;font-size:12px;color:#54665f}.pill{font:600 13px monospace}.false{color:#913e2b}.true{color:#207064}.more{background:#f0f5f1;white-space:normal;overflow-wrap:anywhere}.more a{margin-right:15px}nav{justify-content:flex-end;font-size:14px}footer{border-top:1px solid #c3cec6;margin-top:16px;padding:10px 0 25px;gap:18px;font-size:13px}footer span{margin-left:auto}@media(max-width:650px){main,header>div{padding:0 16px}#filters{grid-template-columns:repeat(3,1fr);gap:5px}#filters button{padding:6px 9px}input{flex:1;min-width:180px}footer span{margin-left:0}}
</style></head><body><header><div><div class="tag">INFERENCEX &nbsp;/&nbsp; AGENTX</div><h1>历史测点清单</h1><p>__DATES__ · 按看板 ID 核查原始摘要中的 <code>submission_valid</code></p></div></header>
<main><noscript>此页面需要启用 JavaScript。也可直接打开 <a href="matching/points.csv">完整 CSV</a>。</noscript>
<div id="filters" aria-label="按核查状态筛选" role="group"></div><div class="toolbar"><label for="q">搜索</label><input type="search" id="q" placeholder="测点、模型、硬件、运行或工件 ID"><span id="num" role="status"></span></div>
<div class="sheet"><table aria-label="历史测点"><thead><tr><th>看板 ID / 日期</th><th>模型 / 硬件</th><th>部署</th><th>状态 / 原因</th><th>原始工件 ID</th><th>证据</th></tr></thead><tbody id="body"></tbody></table></div>
<nav aria-label="翻页"><button id="prev">上一页</button><span id="page"></span><button id="next">下一页</button></nav>
<footer><a href="README.md">主报告</a><a href="matching.md">匹配方法</a><a href="matching/points.csv">完整 CSV</a><span>筛选可离线使用。看板 ID 和来源链接指向外部网站。</span></footer></main>
<script type="application/json" id="records">__ROWS__</script>
<script>
const $=id=>document.getElementById(id), E=(k,v)=>{const e=document.createElement(k);if(v!=null)e.textContent=v;return e};
const names={all:'全部测点',false:'false',true:'true',field_missing:'字段缺失',artifact_unavailable:'工件不可得'};
const reasonNames={insufficient_profile_metric_coverage:'时延信号覆盖不足',run_cancelled:'运行取消',raw_inventory_empty:'源运行无原始工件',source_repository_unknown:'源仓库未知',source_outside_public_inferencex:'源自其他仓库',no_positive_source_run:'缺少有效运行 ID'};
const fields=__KEYS__;
const rows=JSON.parse($('records').textContent).map(a=>{const r=Object.fromEntries(fields.map((k,i)=>[k,a[i]]));r.reasons=(r.submission_invalid_reasons||[]).concat(r.reason||[]);r.label=r.reasons.map(k=>reasonNames[k]||k).join('、');r.search=[r.id,'#'+r.id,r.date,r.model,r.hardware,r.framework,r.precision,r.github_run_id,r.artifact_id,r.sibling_artifact_id,r.source_repo,r.source,r.category,r.label,r.reasons.join(' ')].join(' ').toLowerCase();return r});
let cat='false',page=1,size=25;
const pct=t=>t==null?'—':(100*t).toFixed(2)+'%';
function link(text,url){const a=E('a',text);if(url && (url.startsWith('https://') || url.startsWith('matching/siblings/'))){a.href=url;a.target='_blank';a.rel='noopener noreferrer'}return a}
for(const [c,n] of Object.entries(names)){const num=c==='all'?rows.length:rows.filter(r=>r.category===c).length;const btn=E('button',n);btn.append(E('b',num.toLocaleString('en-US')));btn.dataset.cat=c;btn.onclick=()=>{cat=c;page=1;render()};$('filters').append(btn)}
function item(r){
const tr=E('tr');tr.dataset.id=r.id;
function cell(a,b){const td=E('td');td.append(a);if(b)td.append(E('small',b));tr.append(td)}
cell(link('#'+r.id,'https://inferencex.semianalysis.com/api/v1/reproduce?id='+encodeURIComponent(r.id)),r.date);cell(E('strong',r.model),r.hardware.toUpperCase());cell(r.framework,r.precision+' · 并发 '+r.conc);
const state=E('span',names[r.category]);state.className='pill '+r.category;cell(state,r.label);
cell(r.url?link(String(r.artifact_id),r.url):'—',r.source==='gcs'?'GCS ZIP':r.source==='github'?'GitHub ZIP':'');
const btn=E('button','展开');cell(btn);btn.setAttribute('aria-expanded','false');btn.setAttribute('aria-label','测点 '+r.id+' 的证据');
btn.onclick=()=>{const open=btn.getAttribute('aria-expanded')==='true';btn.textContent=open?'展开':'收起';btn.setAttribute('aria-expanded',String(!open));if(open){tr.nextElementSibling.remove();return}
const more=E('tr'),td=E('td');td.colSpan=6;td.className='more';more.append(td);tr.after(more);
const run='源运行 '+(r.github_run_id??'未知')+(r.run_attempt?' · 第 '+r.run_attempt+' 次尝试':'');td.append(r.run_url?link(run,r.run_url):E('span',run));
if(r.sibling_artifact_id){td.append(link('本地原始摘要','matching/siblings/'+r.artifact_id+'.profile_export_aiperf.json'),link('本地聚合 ZIP','matching/siblings/'+r.sibling_artifact_id+'.zip'))}
if(r.reason||r.reasons.length)td.append(E('div',r.reasons.join('、')));
if(r.artifact_id)td.append(E('div','统计吻合 '+r.metric_matches+'/'+r.comparable+' · 成功请求 '+r.request_count+' · 摘要版本 '+(r.aiperf_version||'未知')));
for(const v of r.metric_duration_coverage||[])td.append(E('div','覆盖阈值 '+pct(v.required_ratio)+' · TTFT '+pct(v.ttft_ratio)+' · ITL '+pct(v.inter_token_latency_ratio)));
if(r.member)td.append(E('small',r.member),E('small','SHA-256 '+r.member_sha256))};
return tr}
function render(){
for(const b of $('filters').children)b.setAttribute('aria-pressed',String(b.dataset.cat===cat));
const terms=$('q').value.trim().toLowerCase().split(/\s+/);const subset=rows.filter(r=>(cat==='all'||cat===r.category)&&terms.every(s=>r.search.includes(s)));
let n=subset.length,pages=Math.ceil(n/size);page=Math.max(1,Math.min(page,pages));$('num').textContent=n.toLocaleString('en-US')+' 个匹配测点';$('page').textContent=(n?page:0)+' / '+pages;$('prev').disabled=page===1;$('next').disabled=page>=pages;
$('body').replaceChildren(...subset.slice((page-1)*size,page*size).map(item));
if(!n){const tr=E('tr'),td=E('td','该筛选条件下没有测点。');td.colSpan=6;tr.append(td);$('body').append(tr)}}
$('q').oninput=()=>{page=1;render()};$('prev').onclick=()=>{page--;render()};$('next').onclick=()=>{page++;render()};render();
</script></body></html>
"""


def make():
    with gzip.open(ROOT / "matching/points.jsonl.gz", "rt", encoding="utf8") as f:
        rows = list(map(json.loads, f))
    dates = [r["date"] for r in rows]
    compact = [
        [
            r.get(k)
            if k != "metric_duration_coverage" or r["category"] == "false"
            else None
            for k in FIELDS
        ]
        for r in rows
    ]
    serialized = json.dumps(
        compact, ensure_ascii=False, separators=(",", ":"), allow_nan=False
    ).replace("<", r"\u003c")
    return (
        PAGE.replace("__DATES__", min(dates) + " 至 " + max(dates))
        .replace("__KEYS__", json.dumps(FIELDS))
        .replace("__ROWS__", serialized)
    )


if __name__ == "__main__":
    cli = argparse.ArgumentParser()
    cli.add_argument("--out", type=Path, default=ROOT / "ledger.html")
    args = cli.parse_args()
    args.out.write_text(make(), encoding="utf8")
