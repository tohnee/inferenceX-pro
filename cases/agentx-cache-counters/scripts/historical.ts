// Run the 2026-10-21 mapper and first trace preparation at the actual production revision.
import {readFileSync, writeFileSync} from 'node:fs';
import assert from 'node:assert/strict';
import {mapBenchmarkRow} from './src/etl/benchmark-mapper';
import {createSkipTracker} from './src/etl/skip-tracker';
import {prepareTraceReplay} from './src/etl/trace-replay-ingest';
const [input,oracle,out]=process.argv.slice(2);
const results:any={};
for(const [id,check] of Object.entries(JSON.parse(readFileSync(oracle,'utf8'))) as [string,any][]){
  const d=input+'/'+id+'/';
  const mapped=mapBenchmarkRow(JSON.parse(readFileSync(d+'aggregate.json','utf8')),createSkipTracker(),null,38580932618)!;
  const prepared=await prepareTraceReplay(d+'profile_export.jsonl',d+'server_metrics_export.csv',d+'server_metrics_export.json',{framework:'sglang',disagg:false});
  assert.equal(mapped.metrics.server_gpu_cache_hit_rate,check.aggregate);
  assert(Math.abs(prepared.cacheHitRates!.gpu-check.historical.rate)<1e-12);
  results[id]={mapped:mapped.metrics.server_gpu_cache_hit_rate,firstTrace:prepared.cacheHitRates,requests:prepared.timelineRequests};
}
writeFileSync(out,JSON.stringify(results,null,2)+'\n');
