import { readFileSync,appendFileSync } from 'node:fs';
const inventory=JSON.parse(readFileSync(process.env.REPLAY_INVENTORY!,'utf8'));
const stem='https://api.github.com/repos/SemiAnalysisAI/InferenceX';
globalThis.fetch=async function(input:Request|string|URL){
 const url=String((input as Request)?.url ?? input);
 const tail=url.substring((stem+'/actions/runs/').length);
 if(url===stem)return Response.json(inventory.repository);
 if(url.startsWith(stem+'/actions/runs/') && inventory[tail])return Response.json(inventory[tail].metadata);
 appendFileSync(process.env.REPLAY_UNKNOWN!,new URL(url).origin+new URL(url).pathname+'\n');
 throw Error('Network access disabled in replay');
} as typeof fetch;
