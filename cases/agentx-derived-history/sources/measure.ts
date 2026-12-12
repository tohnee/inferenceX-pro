// Calculate full-response statistics from each request, with binary64 arithmetic matching the app.
import {createReadStream,writeFileSync} from 'node:fs';
import {createGunzip,createGzip} from 'node:zlib';
import {createHash} from 'node:crypto';
import {once} from 'node:events';
function mean(xs:number[]){return xs.reduce((a,b)=>a+b,0)/xs.length}
function std(xs:number[]){const m=mean(xs);return Math.sqrt(mean(xs.map(x=>(x-m)*(x-m))))}
function stats(xs:number[]){
  if(!xs.length)return {};
  const s=[...xs].sort((a,b)=>a-b);
  let metrics:any={mean:mean(s),std:std(xs),speedStd:std(xs.map(x=>1/x))};
  for(const [k,q] of Object.entries({median:.5,p75:.75,p90:.9,p95:.95,p99:.99,'p99.9':.999})){
    const n=q*(s.length-1);
    const i=Math.floor(n);
    metrics[k]=s[i]+(s[Math.ceil(n)]-s[i])*(n-i)
  }
  return metrics
}
async function run(file:string){
 const md5=createHash('md5'), sha=createHash('sha256'), ident=createHash('sha256');
 const enc=createGzip({chunkSize:1024*1024});
 let first=true;
 enc.on('data',(b:Buffer)=>{if(first){b[9]=3;first=false}md5.update(b)});
 const done=once(enc,'end');
 let rem=Buffer.alloc(0),bad=0;
 let pending='',size=0,count=0,good=0,explicit=0;
 let full:number[]=[],unknownUnits=0;
 let input=0,output=0;
 const decode=new TextDecoder();
 function take(line:string){
  if(!line.trim())return;
  let r;try{r=JSON.parse(line)}catch{bad++;return;}
  const m=r.metadata??{};
  count++;
  const val=(k:string)=>{
    const v=r.metrics?.[k];
    const n=typeof v==='number'?v:v?.value;
    return typeof n==='number' && Number.isFinite(n) ? n : undefined;
  };
  const seconds=(k:string)=>{
    const n=val(k);
    if(n===undefined)return NaN;
    const unit=String(r.metrics[k]?.unit??'ms').toLowerCase();
    if(['ns','nanosecond','nanoseconds'].includes(unit))return n/1e9;
    if(['us','µs','microsecond','microseconds'].includes(unit))return n/1e6;
    if(['s','sec','second','seconds'].includes(unit))return n;
    if(!['ms','millisecond','milliseconds',''].includes(unit))unknownUnits++;
    return n/1e3;
  };
  ident.update([m.worker_id,m.request_start_ns,m.request_end_ns].join('|')+'\n');
  if (r.error||(m.benchmark_phase && m.benchmark_phase!=='profiling'))return;
  good++;
  const n=val('output_sequence_length');
  input+=val('input_sequence_length')??0;output+=n??0;
  let itl=seconds('full_response_inter_token_latency');
  if(itl>0)explicit++;
  else if(n!==undefined&&n>=2){
    const dur=seconds('full_decode_duration');
    const e2e=Number.isFinite(m.request_end_ns) && Number.isFinite(m.request_start_ns)?(m.request_end_ns-m.request_start_ns)/1e9:seconds('http_req_duration');
    itl=(isFinite(dur)?dur:e2e-seconds('time_to_first_token'))/(n-1);
  }
  if(itl>0&&isFinite(itl))full.push(itl);
 }
 const stream=createReadStream(file,{highWaterMark:256*1024}).pipe(createGunzip({chunkSize:1024*1024}));
 for await (const b of stream){
   rem=rem.length?Buffer.concat([rem,b]):b;while(rem.length>=1048576){if(!enc.write(rem.subarray(0,1048576)))await once(enc,'drain');rem=rem.subarray(1048576);}
   size+=b.length;sha.update(b);
   const lines=(pending+decode.decode(b,{stream:true})).split('\n');
   pending=lines.pop()!;
   for(const line of lines)take(line);
 }
 take(pending);if(rem.length)enc.write(rem);enc.end();await done;
 return {version:2,unknownUnits,missing:good-full.length,size,count,bad,good,input,output,samples:full.length,explicit,stats:stats(full),
    sha:sha.digest('hex'),md5:md5.digest('hex'),order_digest:ident.digest('hex')}
}
for(const path of process.argv.slice(3)){
 const name=path.split('/').pop()!.split('.')[0];
 try { const r=await run(path);writeFileSync(process.argv[2]+'/'+name+'.json',JSON.stringify({id:+name,...r})); }
 catch(e) { console.error(name,String(e).slice(0,100)); process.exitCode=1 }
}
