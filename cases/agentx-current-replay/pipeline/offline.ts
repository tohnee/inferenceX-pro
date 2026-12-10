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
// The old Kimi K3 bundle has multi-GB auxiliary logs. This built-in limit is
// used only for the full 64-artifact run. Its raw and aggregate ZIPs stay intact.
if (process.env.SOURCE_RUN_ID === '38451594384' &&
    fs.readFileSync(dir+'/38451594384.list','utf8').trim().split('\n').length>5) {
  process.env.SERVER_LOG_MAX_FILE_BYTES='65536';
}
if (process.env.SOURCE_RUN_ID === '31558297538' &&
    fs.readFileSync(dir+'/31558297538.list','utf8').trim().split('\n').length>5) {
  process.env.INGEST_TRACE_WORKERS='4';
}
