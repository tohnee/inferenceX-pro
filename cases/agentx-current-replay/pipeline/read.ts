import {createAdminSql} from './src/etl/db-utils';
import {getBenchmarksForRun,getAllBenchmarksForHistory,getLatestBenchmarks} from './src/queries/benchmarks';
const sql=createAdminSql({max:1,noSsl:true});
try{
  const rid=process.env.SOURCE_RUN_ID!;
  const stored=await sql`SELECT br.id, c.model, br.metrics FROM benchmark_results br JOIN configs c ON c.id=br.config_id ORDER BY br.id`;
  const keys=[...new Set(stored.map(r=>r.model))];
  const exact=keys.length?await getBenchmarksForRun(sql,keys,rid):[];
  const history=keys.length?await getAllBenchmarksForHistory(sql,keys,null,null,'agentic_traces'):[];
  const latest=keys.length?await getLatestBenchmarks(sql,keys):[];
  const ids=(list:any[])=>list.map(r=>String(r.id)).sort();
  const runs=await sql`select github_run_id, run_attempt, conclusion, date::text from workflow_runs order by id`;
  await Bun.write('snapshot.json',JSON.stringify({stored:ids(stored),history:ids(history),latest:ids(latest),exact,runs}));
}finally{await sql.end()}
