// Compare independent request tuples against the public, start-ordered timeline.
import {readFileSync,writeFileSync} from 'node:fs';
import {createHash} from 'node:crypto';
const tuples=new Map<string,Set<number>>();
const key=(wid:string,start:number,end:number)=>wid+'|'+start+'|'+end;
for(const row of new TextDecoder().decode(Bun.gunzipSync(readFileSync(import.meta.dir+'/heads.jsonl.gz'))).trim().split('\n')){
 const {id,tuples:xs}=JSON.parse(row);
 for(const x of xs??[]){
  const k=key(x[0],x[1],x[2]);if(!tuples.has(k))tuples.set(k,new Set());tuples.get(k)!.add(id);
 }
}
for(const file of process.argv.slice(3)){
 const id=file.split('/').pop()!.split('.')[0];
 try{
 const b=Bun.gunzipSync(readFileSync(file));
 const tl=JSON.parse(new TextDecoder().decode(b));
 const matches:any={};
 const seen=new Set<string>();
 let n=0;
 for(const r of tl.requests){
   const k=key(r.wid,tl.startNs+r.start,tl.startNs+r.end);
   if(tuples.has(k)&&!seen.has(k)){seen.add(k);for(const raw of tuples.get(k)!)matches[raw]=(matches[raw]??0)+1}
   if (r.phase==='profiling')n++;
 }
 writeFileSync(process.argv[2]+'/'+id+'.json',JSON.stringify({id,start:tl.startNs,count:tl.requests.length,profiling:n,matches,sha:createHash('sha256').update(b).digest('hex')}));
 }catch(e){console.error(file,e.message?.slice(0,40))}
}
