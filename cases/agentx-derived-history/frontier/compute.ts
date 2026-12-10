// Invoke the same pure builder as the production route. No SQL, API calls or caches.
import {buildInferenceSeries} from '@/lib/views-api/series';
import {readFileSync,writeFileSync} from 'node:fs';
import assert from 'node:assert/strict';
const [dir]=process.argv.slice(2);
const {panels,http,dry,historical,held}=JSON.parse(readFileSync(dir+'/input','utf8'));
const patch:any={release:{},migration:{},failed:{},projectBefore:{},projectAfter:{}};
const put=(mode:string,id:string,k:string,x:number|null)=>{(patch[mode][id]??={})[k]=x};
for(const r of dry)put(r.scope==='restore_release_definition'?'release':'migration',r.id,r.field,+r.after);
for(const r of held)if(r.scope==='trace_failed_hold')put('failed',r.id,r.field,+r.after);
for(const r of historical)if(r.confirmed==='True'){
 put('projectBefore',r.id,r.field,+r.after_trace);
 put('projectAfter',r.id,r.field,r.lost_key==='True'?null:+r.after_upsert);
}
const slim=(s:any)=>({id:s.id,x:s.x,y:s.y,frontier:s.frontier,bestPerSku:s.bestPerSku});
const sort=(a:any[])=>a.toSorted((x,y)=>x.id-y.id);
const projections=[];
for(const [path,info] of Object.entries(panels) as any){
 const o=info.opts;
 const source=http[info.source];
 const expected=http[path];
 const variants:any={};
 for (const mode of ['public',...Object.keys(patch)]){
   const input=source.map((r:any)=>{
      const p=patch[mode]?.[r.id];
      if(!p)return r;
      const m={...r.metrics};
      for(const [k,v] of Object.entries(p))if(v==null)delete m[k];else m[k]=v;
      return {...r,metrics:m};
   });
   const data=buildInferenceSeries(input, {
     sequence:o.scenario,percentile:o.percentile,precisions:[o.precisions],metricConfigKey:o.metric,
     xmode:o.xmode,xmetric:'p90_ttft',gpus:[o.gpus],quickFilters:{vendors:[],frameworks:[],deployment:[],spec:[],power:[],topologies:[]},
     optimal:o.optimal==='true',best:o.best==='true'
   });
   variants[mode]=sort(data.series.flatMap(s=>s.points.map(slim)));
 }
 assert.deepEqual(variants.public,sort(expected.rows),'public baseline mismatch '+path);
 projections.push({path,...info,variants});
}
writeFileSync(dir+'/output',JSON.stringify(projections));
