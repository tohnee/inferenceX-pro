// Fingerprint one profile with the historical ETL's Bun gzip stream and Linux header.
import { createReadStream } from "node:fs";
import { createGzip } from "node:zlib";
import { createHash } from "node:crypto";
const size=1024*1024;
const digest=createHash('md5');
let bytes=0;
for await (const chunk of createReadStream(process.argv[2],{highWaterMark:size}).pipe(createGzip({chunkSize:size}))) {
  if(bytes===0){
    if(chunk.length<10 || chunk[0]!==0x1f || chunk[1]!==0x8b || chunk[3]!==0)
      throw Error("unexpected gzip header");
    // RFC 1952 OS marker. Historical Ubuntu runner uses 3 (Unix); local macOS uses 19.
    chunk[9]=3;
  }
  bytes+=chunk.length;
  digest.update(chunk);
}
console.log(JSON.stringify({linux_gzip_bytes:bytes,linux_gzip_md5:digest.digest("hex")}));
