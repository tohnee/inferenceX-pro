// Reproduce the uploader's Linux gzip stream including input buffer boundaries.
import {createReadStream,writeFileSync} from 'node:fs';
import {createGzip,createGunzip} from 'node:zlib';
import {createHash} from 'node:crypto';
import {once} from 'node:events';
const n=1048576;
for(const f of process.argv.slice(3)){
 const id=Number(f.split('/').pop()!.split('.')[0]);
 const d=createHash('md5'),sha=createHash('sha256');
 const enc=createGzip({chunkSize:n});let bytes=0;
 enc.on('data',(b:Buffer)=>{if(!bytes)b[9]=3;bytes+=b.length;d.update(b)});
 const done=once(enc,'end');let buf=Buffer.alloc(0);
 for await(const b of createReadStream(f).pipe(createGunzip({chunkSize:n}))){
   sha.update(b);buf=buf.length?Buffer.concat([buf,b]):b;
   while(buf.length>=n){if(!enc.write(buf.subarray(0,n)))await once(enc,'drain');buf=buf.subarray(n);}
 }
 if(buf.length)enc.write(buf);enc.end();await done;
 writeFileSync(process.argv[2]+'/'+id+'.json',JSON.stringify({id,md5:d.digest('hex'),sha:sha.digest('hex'),bytes}));
}
