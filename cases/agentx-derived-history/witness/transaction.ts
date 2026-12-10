// Real historical transaction functions against an isolated, loopback-only PostgreSQL.
import postgres from 'postgres';
import { readFileSync,writeFileSync } from 'node:fs';
import assert from 'node:assert/strict';
import {mapBenchmarkRow} from './src/etl/benchmark-mapper';
import {createSkipTracker} from './src/etl/skip-tracker';
import {bulkIngestBenchmarkRows} from './src/etl/benchmark-ingest';
import {createConfigCache} from './src/etl/config-cache';
import {findUnlinkedTraceReplayIds,prepareTraceReplay,persistPreparedTraceReplay} from './src/etl/trace-replay-ingest';
const [t,out]=process.argv.slice(2);
const url=process.env.DATABASE_WRITE_URL!;
assert.equal(new URL(url).hostname,'127.0.0.1');
const sql=postgres(url,{max:1});
try{
 const db=await sql`select current_database() name,current_setting('data_directory') dir`;
 assert(db[0].name==='history_witness' && db[0].dir===t+'/pg');
 assert((await sql`select id from benchmark_results limit 1`).length===0);
 const run=38580932618;
 const date='2026-10-21';
 const [flow]=await sql`insert into workflow_runs (github_run_id,name,date,created_at) values (${run},'historical-witness',${date},${date}) returning id`;
 const cache=createConfigCache(sql);
 const result:any={};
 const early:any={445708:.9467887017501686,445709:.947590945383572};
 const late:any={445708:.99989,445709:1.0026};
 for(const id of [445708,445709]){
   const f=t+'/input/'+id+'-';
   const a=JSON.parse(readFileSync(f+'agg.json','utf8'));
   const mapped=mapBenchmarkRow(a,createSkipTracker(),null,run)!;
   const configId=await cache.getOrCreateConfig(mapped.config);
   const upsert=()=>bulkIngestBenchmarkRows(sql,[{...mapped,configId}],flow.id,date);
   const first=await upsert();
   assert.equal(first.newCount,1);
   const rid=first.insertedIds[0];
   const state=async()=>{
      const [r]=await sql`select id,trace_replay_id,metrics from benchmark_results where id=${rid}`;
      return {id:r.id,trace:r.trace_replay_id,cache:r.metrics.server_gpu_cache_hit_rate,metrics:r.metrics};
   };
   const base=await state();
   const prepared=await prepareTraceReplay(f+'profiles',f+'metrics.csv',f+'server',{framework:'sglang',disagg:false});
   const chart=JSON.parse(prepared.chartSeriesJson!.toString());
   function sum(items:any[]=[]){let total=0;for(const v of items)total+=v.value;return total}
   const sources=chart.promptTokensBySource;
   const denominator=sum(chart.prefillTps);
   const hbm=sum(sources['cache hit (HBM)'])+sum(sources['cache hit'])+sum(sources['local_cache_hit']);
   const numerator=hbm>0?hbm:sum(chart.prefixCacheHitsTps);
   const independent={numerator,denominator,ratio:numerator/denominator};
   assert.equal(independent.ratio,early[id]);
   assert.equal(await persistPreparedTraceReplay(sql,first.insertedIds,prepared),1);
   const derived=await state();
   const second=await upsert();
   const lost=await state();
   assert.equal(second.dupCount,1);
   const unlinked=await findUnlinkedTraceReplayIds(sql,second.insertedIds);
   assert.equal(unlinked.length,0);
   const end=await state();
   assert.equal(base.cache,late[id]);
   assert.equal(derived.cache,early[id]);assert.equal(lost.cache,late[id]);
   assert.equal(lost.trace,derived.trace);
   assert.deepEqual(lost,end);
   const changed=Object.keys(derived.metrics).filter(k=>derived.metrics[k]!==lost.metrics[k]);
   assert.deepEqual(changed,['server_gpu_cache_hit_rate']);
   result[id]={sourceRun:run,localId:rid,independent,first,base,derived,second,lost,unlinked,end,changed};
 }
 writeFileSync(out,JSON.stringify(result,null,2)+'\n');
}finally{await sql.end()}
