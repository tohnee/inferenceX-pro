import assert from 'node:assert/strict';
import { readFileSync,writeFileSync } from 'node:fs';
import { spawnSync } from 'node:child_process';
import postgres from 'postgres';
import { createConfigCache } from './src/etl/config-cache';
import { mapBenchmarkRow } from './src/etl/benchmark-mapper';
import { createSkipTracker } from './src/etl/skip-tracker';
import { bulkIngestBenchmarkRows } from './src/etl/benchmark-ingest';
import { prepareTraceReplay,findUnlinkedTraceReplayIds,persistPreparedTraceReplay } from './src/etl/trace-replay-ingest';
const [mode,t,input,out,caseDir]=process.argv.slice(2);
const url=new URL(process.env.DATABASE_WRITE_URL!);
assert.equal(url.hostname,'127.0.0.1');assert.equal(url.pathname,'/cache_'+mode);
const sql=postgres(url.href,{max:1}), ids=[445706,445708,445709,445710];
const traces:any={}, results:any={}, expected=JSON.parse(readFileSync(caseDir+'/evidence/recomputed.json','utf8'));
const config=createConfigCache(sql), rows:any={};
const run=38580932618,flow=2728;
async function others(){
  return (await sql`select md5(string_agg(to_jsonb(br)::text,',' order by id)) as hash,count(*)::int as n from benchmark_results br where not(id=any(${ids}::bigint[]))`)[0];
}
async function capture(stage:string){
  const state=await sql`select id::int,trace_replay_id,metrics->'server_gpu_cache_hit_rate' as gpu,
    metrics ? 'server_gpu_cache_hit_rate' as has_gpu, to_jsonb(br)->'trace_cache_metrics' as decision,
    md5(metrics::text) as metrics_md5 from benchmark_results br where id=any(${ids}::bigint[]) order by id`;
  assert.equal(state.length,4);results[stage]={rows:state,competitors:await others()};
  const readenv: NodeJS.ProcessEnv={NODE_ENV:'test',HOME:t,PATH:process.env.PATH!,TZ:'UTC',DATABASE_SSL:'false',DATABASE_READONLY_URL:process.env.DATABASE_READONLY_URL!};
  const proc=spawnSync(process.execPath,['--preload','next/dist/server/node-environment-baseline','--no-install','cache-case-capture.ts',mode,stage,out],
    {cwd:t+'/app/packages/app',env:readenv,stdio:'inherit'});
  assert.equal(proc.status,0,'GET '+stage);
  const api=JSON.parse(readFileSync(out+'/'+stage+'.json','utf8'));
  for(const r of state){
    assert.equal(api.metrics[r.id].server_gpu_cache_hit_rate??null,r.gpu);
    if(stage!=='aggregate')assert.equal(api.meta[r.id],r.gpu);
  }
}
async function save(id:number){
  const res=await bulkIngestBenchmarkRows(sql,[rows[id]],flow,'2026-10-21');
  assert.deepEqual(res.insertedIds.map(Number),[id]);
  return res;
}
try{
  const [db]=await sql`select current_setting('data_directory') as dir`;
  assert.equal(db.dir,t+'/pg');const baseline=await others();assert.equal(baseline.n,29);
  for(const id of ids){
    const agg=JSON.parse(readFileSync(input+'/'+id+'/aggregate.json','utf8'));
    const mapped=mapBenchmarkRow(agg,createSkipTracker(),null,run)!;
    assert(mapped);
    rows[id]={...mapped,configId:await config.getOrCreateConfig(mapped.config)};
    await sql`select setval(pg_get_serial_sequence('benchmark_results','id'),${id},false)`;
    assert.equal((await save(id)).newCount,1);
  }
  await capture('aggregate');
  for(const id of ids){
    const path=input+'/'+id+'/';
    const server=mode==='unknown' && (id===445708 || id===445709) ? path+'missing-warm-evidence.json':path+'server_metrics_export.json';
    const prepared=await prepareTraceReplay(path+'profile_export.jsonl',path+'server_metrics_export.csv',server,{framework:'sglang',disagg:false});
    const keys=await findUnlinkedTraceReplayIds(sql,[id]);assert.equal(keys.length,1);
    assert.equal(await persistPreparedTraceReplay(sql,keys,prepared),1);
    traces[id]={derived:prepared.cacheHitRates,warnings:prepared.warnings,requests:prepared.timelineRequests};
  }
  await capture('first');
  for(const stage of ['second','third']){
    for(const id of ids){assert.equal((await save(id)).dupCount,1);assert.equal((await findUnlinkedTraceReplayIds(sql,[id])).length,0);}
    await capture(stage);
  }
  // Exercise the actual chart backfill against already-linked rows. It reads the stored raw attachment.
  const p=spawnSync(process.execPath,['--no-install','src/backfill-chart-series.ts','--force','--yes','--no-ssl','--run-id',String(run)],
    {cwd:t+'/app/packages/db',env:process.env,encoding:'utf8'});
  writeFileSync(out+'/backfill.log',p.stdout+p.stderr);
  assert.equal(p.status,0); assert.match(p.stdout,/backfill complete: 4 ok, 0 failed/);
  await capture('backfill');
  for (const id of ids){
    const anomaly=id===445708 ||id===445709;
    const oracle=mode==='unknown' && anomaly?null:expected[id].recovered;
    if(mode!=='base'){
      for(const stage of ['first','second','third','backfill']){
        const row=results[stage].rows.find((r:any)=>r.id===id);
        assert.equal(row.gpu,oracle,'incorrect '+mode+' '+id+' '+stage);
        assert.equal(row.decision.server_gpu_cache_hit_rate,oracle);
        assert.equal(row.has_gpu,oracle!==null);
      }
    }
  }
  for(const stage of Object.keys(results))assert.deepEqual(results[stage].competitors,baseline);
  results.traces=traces;
  writeFileSync(out+'/transactions.json',JSON.stringify(results,null,2)+'\n');
}finally{await sql.end();}
