const $=k=>document.getElementById(k);
const E=x=>String(x??'').replace(/[&<>"']/g,ch=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[ch]));
const names={confirmed:'证实曾覆盖',signature_only:'仅符合特征',mixed_source:'来源混用',trace_failed:'轨迹写入失败',unverifiable:'无法核验',no_signature:'未见退化特征',definition_review:'口径待核'};
const rows=data.rows.map(values=>Object.fromEntries(data.cols.map((k,i)=>[k,values[i]])));
for(const [k,v] of Object.entries(names)){$('category').append(new Option(v,k))}
let selected='445708',page=0;const pageSize=6;
const cb={timeslices:'服务器时间片',csv:'服务器 CSV',none:'无服务器计数'},rb={full:'完整请求',summary:'原始汇总',malformed:'有损请求文件'};
function detail(r){
 if(!r){$('detail').innerHTML='未找到测点';$('fields').innerHTML='';return}
 selected=r.id;
 const source=x=>E(r[x]||'未核定');
 const keys=data.hist.filter(x=>x.id===selected),links=[];
 if(keys.length)for(const tag of ['first_job','last_job']){
   const [id,n]=keys[0][tag].split('/');
   links.push('<a href="https://github.com/SemiAnalysisAI/InferenceX-app/actions/runs/'+E(id)+'/attempts/'+E(n)+'">'+(tag==='first_job'?'首次回填':'覆盖作业')+'</a>')
 }
 const text=r.why==='persists'?'仍读到覆盖值':r.why==='later_different'?'公开值已符合当前口径':names[r.status];
 $('detail').innerHTML='<small>逐点证据</small><p><b>#'+E(selected)+'　'+E(text)+'</b>　'+E(r.model)+' · '+E(r.hardware)+'</p><p>指标源工件 '+source('raw')+'　聚合 '+source('agg')+'　轨迹 ID '+source('trace_id')+'</p><p>请求源 '+source('timeline_raw')+'　主日志源 '+source('log_raw')+'　服务器指纹对应 '+source('server_raw')+'</p><p>'+E(rb[r.request_level]||'无请求原件')+' · '+E(cb[r.cache_test]||'缺少计数')+' · 匹配回执 '+E(r.receipt_writes)+' 次</p><a href="https://inferencex.semianalysis.com/api/v1/reproduce?id='+E(selected)+'">公开测点</a>　'+links.join('　');
 const v=x=>x===''?'缺失':E(Number(x).toPrecision(9));
 $('fields').innerHTML=keys.length?'<table><thead><tr><th>字段</th><th>首次回填</th><th>二次写入</th><th>公开 API</th><th>现行重算</th></tr></thead><tbody>'+keys.map(k=>'<tr><td>'+E(k.field)+'</td><td>'+v(k.after_trace)+'</td><td>'+v(k.after_upsert)+'</td><td>'+v(k.current_api)+'</td><td>'+(k.current_native?v(k.current_native):'校验未通过')+'</td></tr>').join('')+'</tbody></table>':'';
}
function show(){
 const q=$('search').value.trim().replace('#','').toLowerCase(),v=$('category').value;
 const xs=rows.filter(r=>(!v||r.status===v)&&(!q||[r.id,r.model,r.run,r.raw,r.agg].some(t=>String(t).toLowerCase().includes(q)))).sort((a,b)=>(b.why==='persists')-(a.why==='persists'));
 $('count').textContent=xs.length.toLocaleString()+' 个测点 · 第 '+(page+1)+' 页';
 const current=xs.slice(page*pageSize,(page+1)*pageSize);
 detail(current.find(p=>p.id===selected)||current[0]);
 $('list').innerHTML=current.map(r=>'<tr class="'+(r.id===selected?'selected':'')+'"><td><button data-record="'+r.id+'">#'+r.id+'</button></td><td>'+E(r.date)+'</td><td>'+E(r.model)+'</td><td>'+E(r.run)+'</td><td>'+E(names[r.status])+'</td></tr>').join('');
 $('prev').disabled=!page;$('next').disabled=(page+1)*pageSize>=xs.length;
}
$('search').oninput=$('category').onchange=()=>{page=0;show()};
document.querySelectorAll('[data-id]').forEach(b=>b.onclick=()=>{$('search').value=b.dataset.id;$('category').value='';page=0;show()});
$('list').onclick=e=>{if(e.target.dataset.record){selected=e.target.dataset.record;show()}};
$('prev').onclick=()=>{page--;show()};$('next').onclick=()=>{page++;show()};
let after=false;
const fmt=(x,n=2)=>x.toLocaleString('en-US',{maximumFractionDigits:n});
function plot(){
 const kind=$('scope').value,pct=$('pct').value,v=data.charts[kind+'-'+pct],xs=after?v[kind]:v.public;
 const ids=kind==='migration'?[438857]:[445708,445709];
 const xmax=Math.max(...v[kind].map(p=>p.x),...v.public.map(p=>p.x))*1.06,ymax=Math.max(...xs.map(p=>p.y))*1.06;
 const x=t=>65+t/xmax*645,y=t=>245-t/ymax*210;
 const text=(X,Y,txt,a='middle')=>'<text x="'+X+'" y="'+Y+'" text-anchor="'+a+'" font-size="12" fill="#314550">'+txt+'</text>';
 let s=text(9,20,'tokens/s/GPU','start')+text(400,290,'交互速度（tokens/s/user）');
 for(let i=0;i<=4;i++){
  const yy=y(i/4*ymax);s+='<path d="M65 '+yy+'h645" stroke="#d6e1de"/>'+text(57,yy+3,fmt(ymax*i/4,0),'end')+text(x(xmax*i/4),268,fmt(xmax*i/4,0));
 }
 for(const p of [...xs].sort((a,b)=>ids.includes(a.id)-ids.includes(b.id))){
    const hot=ids.includes(p.id),color=hot?'#cb5322':'#157772';
    s+='<circle cx="'+x(p.x)+'" cy="'+y(p.y)+'" r="'+(hot?6:4)+'" stroke="'+color+'" stroke-width="2" fill="'+(p.frontier?color:'white')+'"><title>#'+p.id+'　'+fmt(p.x,6)+' · '+fmt(p.y,6)+(p.frontier?' · 前沿':'')+'</title></circle>';
 }
 $('plot').innerHTML=s;
 $('note').textContent=(after?'预演后':'公开读数')+' · '+ids.map(id=>{const p=xs.find(r=>r.id===id);return p?'#'+id+'　x '+fmt(p.x,6)+'　y '+fmt(p.y,5)+'　'+(p.frontier?'在前沿':'未入前沿'):'#'+id+' 不在该面板'}).join('　');
 $('before').classList.toggle('focus',!after);$('after').classList.toggle('focus',after);
}
$('scope').onchange=$('pct').onchange=plot;$('before').onclick=()=>{after=false;plot()};$('after').onclick=()=>{after=true;plot()};
show();plot();
