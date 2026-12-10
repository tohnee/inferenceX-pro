// Upgrade a populated, already-linked v23 database, run the normal stale-only repair twice, and retry the bulk file.
import { readFileSync, writeFileSync } from 'node:fs';
import { spawnSync } from 'node:child_process';
import postgres from 'postgres';
import assert from 'node:assert/strict';
import { mapBenchmarkRow } from './src/etl/benchmark-mapper';
import { createSkipTracker } from './src/etl/skip-tracker';
import { createConfigCache } from './src/etl/config-cache';
import { bulkIngestBenchmarkRows } from './src/etl/benchmark-ingest';
const [t,input,out,caseDir]=process.argv.slice(2),url=new URL(process.env.DATABASE_WRITE_URL!);
assert.equal(url.hostname,'127.0.0.1');assert.equal(url.pathname,'/cache_base');
const sql=postgres(url.href,{max:1}),ids=[445706,445708,445709,445710],flow=2728,run=38580932618;
const expected=JSON.parse(readFileSync(caseDir+'/evidence/recomputed.json','utf8'));
const state=async()=>await sql`select br.id::int,br.trace_replay_id, br.metrics->'server_gpu_cache_hit_rate' as gpu,
  br.trace_cache_metrics, md5(br.metrics::text) as metrics_md5, (atr.chart_series->>'version')::int as chart,
  md5(atr.server_metrics_json_gz) as server_md5, md5(atr.profile_export_jsonl_gz) as profile_md5
  from benchmark_results br join agentic_trace_replay atr on br.trace_replay_id=atr.id
  where br.id=any(${ids}::bigint[]) order by br.id`;
const others=async()=>(await sql`select md5(string_agg(to_jsonb(br)::text,',' order by id)) as hash,count(*)::int as n
  from benchmark_results br where not(id=any(${ids}::bigint[]))`)[0];
function backfill(stage:string,pattern:RegExp){
  const proc=spawnSync(process.execPath,['--no-install','src/backfill-chart-series.ts','--yes','--no-ssl','--run-id',String(run)],
    {cwd:t+'/app/packages/db',env:process.env,encoding:'utf8'});
  writeFileSync(out+'/'+stage+'.log',proc.stdout+proc.stderr);assert.equal(proc.status,0);assert.match(proc.stdout,pattern);
}
try{
  assert.equal((await sql`select current_setting('data_directory') as d`)[0].d,t+'/pg');
  const before=await state(),peers=await others();assert.equal(peers.n,29);
  assert(before.every(r=>r.chart===23 && r.trace_cache_metrics===null));
  backfill('stale-first',/backfill complete: 4 ok, 0 failed/);
  const first=await state();
  assert.deepEqual(first.map(r=>[r.id,r.trace_replay_id,r.profile_md5,r.server_md5]),before.map(r=>[r.id,r.trace_replay_id,r.profile_md5,r.server_md5]));
  for(const p of first){assert.equal(p.gpu,expected[p.id].recovered);assert.equal(p.chart,24);}
  backfill('stale-second',/Nothing to do/);
  assert.deepEqual(await state(),first);
  const cfg=createConfigCache(sql),rows=[];
  for(const i of ids){
    const agg=JSON.parse(readFileSync(input+'/'+i+'/aggregate.json','utf8'));
    const m=mapBenchmarkRow(agg,createSkipTracker(),null,run)!;rows.push({...m,configId:await cfg.getOrCreateConfig(m.config)});
  }
  const retry=await bulkIngestBenchmarkRows(sql,rows,flow,'2026-10-21');
  assert.equal(retry.dupCount,4);assert.deepEqual(await state(),first);assert.deepEqual(await others(),peers);
  writeFileSync(out+'/transactions.json',JSON.stringify({before,first,repeatAndBatchEqual:true,peers,retry},null,2)+'\n');
}finally{await sql.end()}
