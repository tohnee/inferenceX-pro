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
import { GET as NORMALIZED } from "@/app/api/v1/derived-agentic-metrics/route";
import { GET as STATS } from "@/app/api/v1/agentic-aggregates/route";
import { GET as SERVER } from "@/app/api/v1/trace-server-metrics/route";
import { createHash } from "node:crypto";
import { existsSync, mkdirSync, writeFileSync } from "node:fs";
import { gzipSync, gunzipSync } from "node:zlib";
import { strict as assert } from "node:assert";
type Row = Record<string, any>;
const [stage, out] = Bun.argv.slice(2);
assert(/^[a-z0-9-]+$/.test(stage));
const url = new URL(process.env.DATABASE_READONLY_URL!);
assert.equal(url.hostname, "127.0.0.1");
assert.equal(url.pathname, "/derived_lab");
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
assert.equal(context.database, url.pathname.slice(1));
assert.equal(context.can_write, false);
assert.equal(context.rows, 980);
mkdirSync(out + "/objects", { recursive: true });
const routes: Record<string, (request: NextRequest) => Promise<Response>> = {
  "views/inference": VIEW,
  benchmarks: BENCH,
  "benchmarks/history": HISTORY,
  "benchmark-siblings": SIBLINGS,
  "request-timeline": TIMELINE,
  "request-chart-data": CHART,
  "trace-availability": TRACE,
  "derived-agentic-metrics": NORMALIZED,
  "agentic-aggregates": STATS,
  "trace-server-metrics": SERVER,
};

const points = await db`
  select br.id::text,wr.github_run_id::text as run, br.date::text, c.model, c.hardware,c.precision,
         to_jsonb(br) as row
  from benchmark_results br
  join workflow_runs wr on wr.id=br.workflow_run_id join configs c on c.id=br.config_id
  where br.id in (439242,440062,445010) order by br.id
`;
assert.deepEqual(
  points.map((p) => p.id),
  ["439242", "440062", "445010"],
);
const requests = new Set<string>();
const spec: Row = {};
for (const s of points) {
  const paths: Row = {};
  spec[s.id] = { ...s, paths };
  const run = "runId=" + s.run,
    date = "date=" + s.date,
    model = "model=" + s.model;
  const query = (label: string, url: string) => {
    paths[label] = "/api/v1/" + url;
    requests.add(paths[label]);
  };
  query("run", "benchmarks?" + model + "&" + run + "&exactRun=true");
  query("date", "benchmarks?" + model + "&" + date);
  query("history", "benchmarks/history?" + model + "&benchmarkType=agentic_traces");
  query("siblings", "benchmark-siblings?id=" + s.id);
  query("timeline", "request-timeline?id=" + s.id);
  query("chart", "request-chart-data?id=" + s.id);
  query("availability", "trace-availability?ids=" + s.id);
  query("server", "trace-server-metrics?id=" + s.id);
  query("stats", "agentic-aggregates?ids=" + s.id);
  query("normalized", "derived-agentic-metrics?ids=" + s.id);
  const base = "views/inference?" + model + "&scenario=agentic-traces";
  const series = base + "&metric=y_tpPerGpu&gpus=" + s.hardware + "&precisions=" + s.precision;
  for (const [scope, filters] of Object.entries({ date: "&" + date, run: "&" + run, latest: "" })) {
    query(scope + "-default", base + filters);
    for (const p of ["p75", "p90"])
      for (const best of [false, true]) {
        query(
          scope + "-" + p + (best ? "-front" : "-all"),
          series + filters + "&percentile=" + p + "&best=" + best + "&optimal=" + best,
        );
      }
  }
  for (const axis of ["ttft", "e2e"])
    query(
      "date-" + axis + "-all",
      series + "&" + date + "&xmode=" + axis + "&best=false&optimal=false",
    );
}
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
    response.status === 200,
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
  JSON.stringify({ stage, spec, context, responses }, null, 2) + "\n",
);
console.log(stage, context.rows, "stored points,", requests.size, "actual GET responses");
process.exit(0);
