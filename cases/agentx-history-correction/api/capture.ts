import "next/dist/server/node-environment-baseline";
// Called from the isolated App checkout once per committed database state.
// No fixtures, write APIs, mocks, or SQL mutations.
import { NextRequest } from "next/server";
import { IncrementalCache } from "next/dist/server/lib/incremental-cache";
import { getDb, FIXTURES_MODE } from "@semianalysisai/inferencex-db/connection";
import { GET as VIEW } from "@/app/api/v1/views/inference/route";
import { GET as BENCH } from "@/app/api/v1/benchmarks/route";
import { GET as HISTORY } from "@/app/api/v1/benchmarks/history/route";
import { GET as SIBLINGS } from "@/app/api/v1/benchmark-siblings/route";
import { GET as TIMELINE } from "@/app/api/v1/request-timeline/route";
import { GET as CHART } from "@/app/api/v1/request-chart-data/route";
import { GET as TRACE } from "@/app/api/v1/trace-availability/route";
import { createHash } from "node:crypto";
import { existsSync, mkdirSync, readFileSync, writeFileSync } from "node:fs";
import { gzipSync, gunzipSync } from "node:zlib";
import { strict as assert } from "node:assert";
type Row = Record<string, any>;
const [base, out, stage] = Bun.argv.slice(2);
assert(
  ["before", "dry-run", "after", "idempotent", "rollback", "rollback-idempotent"].includes(stage),
);
const url = new URL(process.env.DATABASE_READONLY_URL!);
assert.equal(url.hostname, "127.0.0.1");
assert.equal(url.pathname, "/history_lab");
assert(!FIXTURES_MODE);
// Next's unstable_cache expects a request-serving runtime. Supply the actual
// framework's ephemeral cache with no disk/backend in this standalone caller.
(globalThis as any).__incrementalCache = new IncrementalCache({
  dev: true,
  flushToDisk: false,
  requestHeaders: { "cache-control": "no-cache" },
  previewProps: { previewModeId: "history-lab" } as any,
  prerenderManifest: { routes: {}, notFoundRoutes: [] } as any,
});
const db = getDb();
const [context] =
  await db`SELECT current_database() AS database, current_user AS reader, (SELECT COUNT(*)::int FROM benchmark_results) AS rows, has_table_privilege('benchmark_results', 'INSERT, UPDATE, DELETE, TRUNCATE') AS can_write`;
assert.equal(context.database, "history_lab");
assert(context.rows > 0);
mkdirSync(out + "/objects", { recursive: true });
const history = JSON.parse(readFileSync(base + "/http.json", "utf8"));
const routes: Record<string, (request: NextRequest) => Promise<Response>> = {
  "views/inference": VIEW,
  benchmarks: BENCH,
  "benchmarks/history": HISTORY,
  "benchmark-siblings": SIBLINGS,
  "request-timeline": TIMELINE,
  "request-chart-data": CHART,
  "trace-availability": TRACE,
};
const ids = ["439242", "439301", "439555", "439560", "439567", "440062", "445010"];
const runIDs = [
  "31141585420",
  "31229823255",
  "31558297538",
  "31558297538",
  "31558297538",
  "31765309673",
  "38451594384",
];
const models = ["glm5.2", "glm5.2", "minimaxm3", "minimaxm3", "minimaxm3", "glm5.2", "kimik3"];
const idsToRead = [...ids, ...ids.map((n) => String(9000000 + Number(n)))];
const requests = new Set<string>();
for (const urls of Object.values(history.queries) as Record<string, string>[])
  for (const url of Object.values(urls)) requests.add(url);
for (let i = 0; i < ids.length; i++) {
  requests.add("/api/v1/benchmarks/history?model=" + models[i] + "&benchmarkType=agentic_traces");
  requests.add("/api/v1/benchmarks?model=" + models[i] + "&runId=" + runIDs[i] + "&exactRun=true");
}
for (const id of idsToRead)
  for (const route of ["benchmark-siblings", "request-timeline", "request-chart-data"])
    requests.add("/api/v1/" + route + "?id=" + id);
requests.add("/api/v1/trace-availability?ids=" + idsToRead.join(","));
const stable = (v: any): any =>
  Array.isArray(v)
    ? v.map(stable)
    : v && typeof v === "object"
      ? Object.fromEntries(
          Object.keys(v)
            .sort()
            .map((k) => [k, stable(v[k])]),
        )
      : v;
const responses: Row = {};
for (const url of [...requests].sort()) {
  const route = url.split("?")[0].slice("/api/v1/".length);
  const response = await routes[route](new NextRequest("http://127.0.0.1" + url));
  const buf = Buffer.from(await response.arrayBuffer());
  let data = JSON.parse((buf[0] === 0x1f && buf[1] === 0x8b ? gunzipSync(buf) : buf).toString());
  assert(
    [200, 404].includes(response.status),
    url + " returned " + response.status + " " + JSON.stringify(data).slice(0, 100),
  );
  // SQL set ordering has no meaning for benchmark arrays. Preserve order of all requests and chart series.
  if ((route === "benchmarks" || route === "benchmarks/history") && Array.isArray(data))
    data.sort((a: Row, b: Row) => Number(a.id) - Number(b.id));
  const raw = JSON.stringify(stable(data));
  const sha256 = createHash("sha256").update(raw).digest("hex");
  responses[url] = { status: response.status, sha256 };
  const path = out + "/objects/" + sha256 + ".json.gz";
  if (!existsSync(path)) writeFileSync(path, gzipSync(raw));
}
writeFileSync(
  out + "/" + stage + ".json",
  JSON.stringify({ stage, context, responses }, null, 2) + "\n",
);
console.log(stage, context.rows, "stored points,", requests.size, "actual GET responses");
process.exit(0);
