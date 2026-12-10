// Executed in a snapshot of packages/db at the actual release commit.
import { mapBenchmarkRow } from './src/etl/benchmark-mapper';
import { createSkipTracker } from './src/etl/skip-tracker';
import {readFileSync} from 'node:fs';
const values=JSON.parse(readFileSync(process.argv[2],'utf8'));
const keys=(x:string)=>/_(itl|intvty)$/.test(x)&&!x.includes('norm')||/^server_(gpu|cpu)_cache_hit_rate$/.test(x);
const result=values.map(([id,run,r]:any)=>{
 const p=mapBenchmarkRow(r,createSkipTracker(),null,run);
 if(!p)return {id,ok:false};
 return {id,ok:true,metrics:Object.fromEntries(Object.entries(p.metrics).filter(([k])=>keys(k)))};
});
console.log(JSON.stringify(result))
