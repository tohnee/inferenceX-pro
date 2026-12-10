import assert from 'node:assert/strict';
import { migratedPglite,pgliteDriverSql } from './src/lib/test-pglite';
import { mapBenchmarkRow } from './src/etl/benchmark-mapper';
import { createSkipTracker } from './src/etl/skip-tracker';
import { createConfigCache } from './src/etl/config-cache';
import { bulkIngestBenchmarkRows } from './src/etl/benchmark-ingest';
const c24=(await Bun.file(process.argv[2]).json()).filter(x=>x.conc===24);
assert.deepEqual(c24.map(x=>x.num_requests_successful),[2543,1]);
const [good,bad]=c24;
const db=await migratedPglite();const sql=await pgliteDriverSql(db);
const log=[];
try {
 await db.exec(`INSERT INTO workflow_runs (id, github_run_id,run_attempt,name,status,conclusion,created_at,run_started_at,date,html_url)
 VALUES(1,38451594384,3,'Run Sweep','completed','success','2026-10-13T19:02:02Z','2026-10-13T19:02:02Z','2026-10-15','https://github.com/SemiAnalysisAI/InferenceX/actions/runs/38451594384')`);
 const {getOrCreateConfig}=createConfigCache(sql);
 async function write(step:string,rows:any[]) {
   const mapped=[];
   for(const x of rows){
     const m=mapBenchmarkRow(x,createSkipTracker(),undefined,38451594384);
     assert.ok(m);mapped.push({...m,configId:await getOrCreateConfig(m.config)});
   }
   const stats=await bulkIngestBenchmarkRows(sql,mapped,1,'2026-10-15');
   const stored=await sql`select metrics,recipe_fingerprint from benchmark_results where conc=24`;
   assert.equal(stored.length,1);
   const fields=['median_ttft','median_e2el','tput_per_gpu','output_tput_per_gpu'];
   const result=Object.fromEntries(fields.map(k=>[k,stored[0].metrics[k]??null]));
   log.push({step,input:rows.map(x=>x.num_requests_successful),newCount:stats.newCount,dupCount:stats.dupCount,...result});
 }
 await write('per-job-failed',[bad]);
 await write('per-job-successful-retry',[good]);
 await write('results_bmk-as-archived',[good,bad]);
 await write('counterfactual-reverse',[bad,good]);
 assert.equal(log[0].median_ttft,0.86684);
 assert.equal(log[0].tput_per_gpu,0);
 assert.equal(log[1].median_ttft,1.05938);
 assert.ok(log[1].tput_per_gpu>0);
 assert.equal(log[2].tput_per_gpu,0); assert.equal(log[2].median_ttft,0.86684);
 assert.equal(log[3].tput_per_gpu,log[1].tput_per_gpu);
 await Bun.write(process.argv[3],JSON.stringify(log,null,2));
}finally{await sql.end();await db.close()}
