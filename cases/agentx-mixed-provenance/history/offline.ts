import fs from 'node:fs';
const dir=process.env.FIXTURE;
globalThis.fetch=(async (req:any, opts:any)=>{
  const u=new URL(req.url??String(req));
  const path=u.pathname;
  if(u.origin==='https://api.github.com'){
    if(path==='/repos/SemiAnalysisAI/InferenceX')return Response.json({private:false,visibility:'public'});
    const m=path.match(/^\/repos\/SemiAnalysisAI\/InferenceX\/actions\/runs\/(\d+)$/);
    if(m)return Response.json(JSON.parse(fs.readFileSync(dir+'/'+m[1]+'.json','utf8')));
  }
  if(u.origin==='http://replay.local.invalid'){
    if(path==='/api/v1/benchmarks'){
      const snapshot=JSON.parse(fs.readFileSync('snapshot.json','utf8'));
      if(u.searchParams.get('runId')!==process.env.SOURCE_RUN_ID)throw Error('unexpected replay run');
      return Response.json(snapshot.exact);
    }
    if(path==='/api/v1/gpu-metrics-point')return new Response('No external telemetry API in local replay',{status:503});
  }
  fs.appendFileSync('unexpected-fetch.txt',path+'\n');throw Error('No external network in local replay');
}) as any;
// Optional controlled ordering. Keep every file and all other directory slots unchanged.
// Only reorder the two target bmk_* dirs; the production reader itself stays unmodified.
if (process.env.IX_ORDER) {
  const names: string[] = JSON.parse(process.env.IX_ORDER);
  const native = fs.readdirSync;
  (fs as any).readdirSync = (...args: any[]) => {
    const out = (native as any)(...args);
    if (String(args[0]) !== process.env.INGEST_ARTIFACTS_PATH) return out;
    const places = out.map((n:string,i:number)=>names.includes(n)?i:-1).filter((i:number)=>i>=0);
    if (places.length === names.length) places.forEach((pos:number,i:number)=>out[pos]=names[i]);
    return out;
  };
}
