// Copy into the archived app's packages/db before running. No production DB connection.
import assert from 'node:assert/strict';
import { mapBenchmarkRow } from './src/etl/benchmark-mapper';
import { createSkipTracker } from './src/etl/skip-tracker';
import { migratedPglite, pgliteDriverSql } from './src/lib/test-pglite';
import { bulkIngestBenchmarkRows } from './src/etl/benchmark-ingest';
import { createConfigCache } from './src/etl/config-cache';
import { getLatestBenchmarks } from './src/queries/benchmarks';
const input=await Bun.file(process.argv[2]).json();
input.inject_false_into_official={...input.official,
  metadata:{submission_valid:false,submission_invalid_reasons:['unsafe_override']}};
input.flat_false={...input.official,submission_valid:false};
input.failed_outcome={...input.official,benchmark_outcome:{status:'failed'}};
input.zero_success={...input.official,num_requests_successful:0};
const db=await migratedPglite();
const sql=await pgliteDriverSql(db);
const cases=[];
const hash=(v:unknown)=>new Bun.CryptoHasher('sha256').update(JSON.stringify(v)).digest('hex');
try {
 await db.exec(`INSERT INTO workflow_runs (id, github_run_id, run_attempt, name, status, conclusion, created_at, run_started_at, date, html_url)
  VALUES (1,47192298516,1,'Run Sweep','completed','success','2026-12-03T20:06:17Z','2026-12-03T20:06:17Z','2026-12-03','https://github.com/SemiAnalysisAI/InferenceX/actions/runs/47192298516')`);
 const {getOrCreateConfig}=createConfigCache(sql);
 for(const [key,row] of Object.entries(input)) {
    await db.exec('TRUNCATE benchmark_results RESTART IDENTITY CASCADE');
    const tracker=createSkipTracker();
    const mapped=mapBenchmarkRow(row as Record<string,unknown>,tracker,undefined,47192298516);
    const expected=!['failed_outcome','zero_success'].includes(key);
    assert.equal(!!mapped,expected,key);
    let inserted=0;
    if(mapped){
       const configId=await getOrCreateConfig(mapped.config);
       inserted=(await bulkIngestBenchmarkRows(sql,[{...mapped,configId}],1,'2026-12-03')).newCount;
    }
    const stored=await sql`SELECT * FROM benchmark_results`;
    const latest=await getLatestBenchmarks(sql,'glm5.3');
    const dated=await getLatestBenchmarks(sql,'glm5.3','2026-12-03');
    assert.equal(stored.length,Number(expected),key);
    assert.equal(latest.length,Number(expected),key);
    assert.equal(dated.length,Number(expected),key);
    cases.push({key,failed_run_skips:tracker.skips.failedRun,mapped:!!mapped,inserted,
                mapped_sha256:hash(mapped),stored:stored.length,latest_query:latest.length,dated_query:dated.length,
                field_in_metrics: mapped?.metrics?.submission_valid ?? null,stored_has_flag:JSON.stringify(stored).includes('submission_valid')});
 }
 const values=Object.fromEntries(cases.map(e=>[e.key,e.mapped_sha256]));
 assert.equal(values.official,values.inject_false_into_official);
 for(const c of ['false_only','false_with_reason','missing'])assert.equal(values.original_true,values[c]);
 await Bun.write(process.argv[3],JSON.stringify({engine:'PGlite 0.5.16, isolated migrated database',cases},null,2));
} finally {await sql.end(); await db.close();}
