import postgres from 'postgres';
import { getLatestBenchmarks } from './src/queries/benchmarks';
const sql=postgres(process.env.DATABASE_WRITE_URL!,{ssl:false,max:1});
try {
 const stored=await sql`select br.id,br.metrics,br.error,br.recipe_fingerprint,br.conc,c.model,c.hardware,c.framework,wr.github_run_id,wr.run_attempt,wr.conclusion
   from benchmark_results br join configs c on br.config_id=c.id join workflow_runs wr on wr.id=br.workflow_run_id where br.conc=24`;
 const visible=(await getLatestBenchmarks(sql,'kimik3')).filter(p=>p.conc===24);
 const dated=(await getLatestBenchmarks(sql,'kimik3','2026-10-15')).filter(p=>p.conc===24);
 const [{n}]=await sql`select count(*)::int n from benchmark_results`;
 await Bun.write(process.argv[2],JSON.stringify({stored,visible,dated,all_count:n},null,2));
}finally{await sql.end()}
