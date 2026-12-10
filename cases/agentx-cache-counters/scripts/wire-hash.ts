// Recreate the producer's Linux gzip stream from the extracted member, independent of ZIP compression.
import {createReadStream, writeFileSync} from 'node:fs';
import {createGzip} from 'node:zlib';
import {createHash} from 'node:crypto';
import {once} from 'node:events';
const [input,output]=process.argv.slice(2), result:any={};
const size=1<<20;
for(const id of ['445706','445708','445709','445710']){
  result[id]={};
  for(const [field,file] of Object.entries({profile_hash:'profile_export.jsonl',server_hash:'server_metrics_export.json'})){
    const hash=createHash('md5'), gzip=createGzip({chunkSize:size});
    let bytes=0;
    gzip.on('data',(chunk:Buffer)=>{if(!bytes)chunk[9]=3;bytes+=chunk.length;hash.update(chunk)});
    const done=once(gzip,'end');
    for await(const chunk of createReadStream(input+'/'+id+'/'+file,{highWaterMark:size})){
      if(!gzip.write(chunk))await once(gzip,'drain');
    }
    gzip.end();await done;
    result[id][field]=hash.digest('hex');
  }
}
writeFileSync(output,JSON.stringify(result,null,2)+'\n');
