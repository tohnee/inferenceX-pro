// In-process invocation of the deployed GET handlers, with an isolated Next cache and SELECT-only role.
import { NextRequest } from 'next/server';
import { IncrementalCache } from 'next/dist/server/lib/incremental-cache';
import { getDb, FIXTURES_MODE } from '@semianalysisai/inferencex-db/connection';
import { GET as bench } from '@/app/api/v1/benchmarks/route';
import { GET as view } from '@/app/api/v1/views/inference/route';
import { GET as trace } from '@/app/api/v1/trace-server-metrics/route';
import { gunzipSync } from 'node:zlib';
import { writeFileSync } from 'node:fs';
import assert from 'node:assert/strict';
const [mode,stage,out]=process.argv.slice(2);
const url=new URL(process.env.DATABASE_READONLY_URL!);
assert.equal(url.hostname,'127.0.0.1');
assert.equal(url.pathname,'/cache_'+mode);
assert(!FIXTURES_MODE);
(globalThis as any).__incrementalCache=new IncrementalCache({dev:true,flushToDisk:false,
  requestHeaders:{'cache-control':'no-cache'},previewProps:{previewModeId:'cache-lab'} as any,
  prerenderManifest:{routes:{},notFoundRoutes:[]} as any});
const [ctx]=await getDb()`select current_database() as db,current_user as reader,
  has_table_privilege('benchmark_results','INSERT, UPDATE, DELETE, TRUNCATE') as can_write`;
assert.equal(ctx.can_write,false);
const ids=[445706,445708,445709,445710], endpoints:any[]=[];
async function get(route:string,query:string,handler:any) {
  const path='/api/v1/'+route+'?'+query, r=await handler(new NextRequest('http://127.0.0.1'+path));
  let bytes=Buffer.from(await r.arrayBuffer());
  if(bytes[0]===31 && bytes[1]===139)bytes=gunzipSync(bytes);
  const data=JSON.parse(bytes.toString());
  assert.equal(r.status,200,path+' '+JSON.stringify(data).slice(0,160));
  endpoints.push({path,status:r.status});
  return data;
}
const query='model=qwen3.5&runId=38580932618';
const raw=await get('benchmarks',query+'&exactRun=true',bench);
assert.equal(raw.length,33);
const metrics:any={}, meta:any={}, panels:any={};
for(const id of ids){
  const row=raw.find((r:any)=>+r.id===id);assert(row);
  metrics[id]=row.metrics;
  if(stage!=='aggregate'){
    const tr=await get('trace-server-metrics','id='+id,trace);
    meta[id]=tr.meta.server_gpu_cache_hit_rate;
  }
}
for(const pct of ['p75','p90'])for(const metric of ['y_tpPerGpu','y_tokenRevenuePerGpuHour'])for(const best of [false,true]){
  const name=[pct,metric,best?'front':'all'].join('-');
  const path=query+'&gpus=b200&precisions=fp8&scenario=agentic-traces&xmode=interactivity&priceSource=normalized&metric='+metric+'&percentile='+pct+'&best='+best+'&optimal='+best;
  const data=await get('views/inference',path,view);
  const points=data.series.flatMap((s:any)=>s.points.map((p:any)=>({id:Number(p.id),x:p.x,y:p.y,frontier:p.frontier,bestPerSku:p.bestPerSku}))).sort((a:any,b:any)=>a.id-b.id);
  assert(points.length>0,name);panels[name]=points;
}
writeFileSync(out+'/'+stage+'.json',JSON.stringify({ctx,endpoints,metrics,meta,panels})+'\n');
process.exit(0);
