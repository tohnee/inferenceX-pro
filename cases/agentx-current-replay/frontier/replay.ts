// Run from a temporary copy of packages/app with the source commit pinned in run.sh.
import { NextRequest } from "next/server";
import { GET } from "@/app/api/v1/views/inference/route";
import { GET as BENCHMARKS } from "@/app/api/v1/benchmarks/route";
import { getDb } from "@semianalysisai/inferencex-db/connection";
import { createHash } from "node:crypto";
import { readFileSync, writeFileSync, existsSync } from "node:fs";
import { strict as assert } from "node:assert";
import { gzipSync, gunzipSync } from "node:zlib";
type Row = Record<string, any>;
const [base, pipeline, out] = Bun.argv.slice(2);
const read = (path: string) => JSON.parse(readFileSync(path, "utf8"));
const sha = (bytes: any) => createHash("sha256").update(bytes).digest("hex");
const source = read(base + "/http.json");
const grab = (path: string) => {
  const ref = source.responses[path];
  const data = gunzipSync(readFileSync(base + "/" + ref.sha256 + ".json.gz"));
  assert.equal(sha(data), ref.sha256);
  return JSON.parse(data.toString());
};
const cfgFields =
  "hardware framework model precision spec_method disagg is_multinode prefill_tp prefill_ep prefill_dp_attention prefill_num_workers decode_tp decode_ep decode_dp_attention decode_num_workers num_prefill_gpu num_decode_gpu".split(
    " ",
  );
const slotFields = [
  ...cfgFields,
  "benchmark_type",
  "isl",
  "osl",
  "conc",
  "offload_mode",
  "recipe_fingerprint",
];
const slot = (r: Row) => JSON.stringify(slotFields.map((k) => r[k] ?? null));
const measure = (r: Row) =>
  JSON.stringify(
    [
      "duration_seconds",
      "total_requests_completed",
      "total_prompt_tokens",
      "total_generation_tokens",
    ].map((k) => r.metrics[k] ?? null),
  );
const stamp = (r: Row) => [
  r.id,
  r.conc,
  r.metrics.duration_seconds,
  r.metrics.total_requests_completed,
  r.metrics.total_prompt_tokens,
  r.metrics.total_generation_tokens,
  r.metrics.p90_intvty,
  r.metrics.tput_per_gpu,
];
const opts = read(base + "/anonymous-runs.json");
const points: Map<string, Row> = new Map();
const hist: Row[] = grab(source.history);
const appendOnly = new Set(
  hist
    .filter((r) => r.workflow_run_id !== r.curve_workflow_run_id)
    .map((r) => r.curve_workflow_run_id),
);
for (const r of hist) points.set(r.id, r);
for (const url of Object.keys(source.responses).filter((x) =>
  x.startsWith("/api/v1/benchmarks?"),
)) {
  // The history endpoint strips ten latency statistics. Restore the full metric object for queried snapshots.
  for (const r of grab(url))
    if (r.benchmark_type === "agentic_traces") {
      assert(points.has(r.id));
      points.set(r.id, r);
    }
}
const cfgs = new Map<string, Row>();
const workflows = new Map<string, Row>();
function remember(r: Row) {
  const src = r.run_url?.match(/^(.*\/runs\/(\d+))\/attempts\/(\d+)$/);
  const meta = src
    ? { html_url: src[1], github_run_id: src[2], run_attempt: src[3] }
    : opts[r.workflow_run_id];
  assert(meta);
  workflows.set(r.workflow_run_id, {
    ...meta,
    id: r.workflow_run_id,
    date: r.date,
    name: "frontier-replay",
    conclusion: "published",
    created_at: r.run_started_at ?? r.date,
    run_started_at: r.run_started_at,
    append_only: appendOnly.has(r.workflow_run_id),
  });
}
function record(r: Row) {
  const config = Object.fromEntries(cfgFields.map((k) => [k, r[k]]));
  const key = JSON.stringify(config);
  if (!cfgs.has(key)) cfgs.set(key, { ...config, id: cfgs.size + 1 });
  return { ...r, config_id: cfgs.get(key)!.id };
}
const sql = getDb();
const [db] = await sql`SELECT current_database() AS name`;
assert.equal(db.name, "frontier_replay", "must use dedicated disposable database");
assert.equal((await sql`SELECT * FROM workflow_runs LIMIT 1`).length, 0);
for (const r of points.values()) remember(r);
async function put(rows: Row[]) {
  const data = rows.map(record);
  await sql`INSERT INTO configs SELECT * FROM jsonb_populate_recordset(null::configs, ${JSON.stringify([...cfgs.values()])}::text::jsonb) ON CONFLICT DO NOTHING`;
  await sql`INSERT INTO benchmark_results SELECT * FROM jsonb_populate_recordset(null::benchmark_results, ${JSON.stringify(data)}::text::jsonb)`;
}
await sql`INSERT INTO workflow_runs SELECT * FROM jsonb_populate_recordset(null::workflow_runs, ${JSON.stringify([...workflows.values()])}::text::jsonb)`;
await put([...points.values()]);
const sort = (a: Row, b: Row) => Number(a.id) - Number(b.id);
const pack = (result: Row) => ({
  xField: result.xAxis.field,
  metric: result.metric.configKey,
  precisions: result.params.precisions,
  optimal: result.params.optimal,
  best: result.params.best,
  direction: result.frontier.direction,
  points: result.series
    .flatMap((s: Row) =>
      s.points.map((p: Row) => ({
        id: String(p.id),
        x: p.x,
        y: p.y,
        hwKey: s.hwKey,
        frontier: p.frontier,
        bestPerSku: p.bestPerSku,
        conc: p.concurrency,
      })),
    )
    .sort(sort),
});
const ids = (rows: Row[]) =>
  rows
    .filter((r) => r.benchmark_type === "agentic_traces")
    .sort(sort)
    .map((r) => r.id);
async function query(path: string, isRows: boolean) {
  const req = new NextRequest("http://127.0.0.1" + path);
  const resp = await (isRows ? BENCHMARKS(req) : GET(req));
  assert.equal(resp.status, 200);
  const data = await resp.json();
  return isRows ? ids(data) : pack(data);
}
const output: Row = {
  sources: points.size,
  workflows: workflows.size,
  appendOnly: [...appendOnly],
  snapshotDate: source.responses[source.history].utc.slice(0, 10),
  baselineChecks: 0,
  files: {},
  targets: {},
};
const snapshots: Row = {};
const internal = (r: Row, id: string, orig: Row): Row => ({
  ...r,
  id,
  workflow_run_id: orig.workflow_run_id,
  run_started_at: orig.run_started_at,
  run_url: orig.run_url,
  date: orig.date,
});
const tests: Row = {};
for (const file of ["database", "selectedRuns", "regenerated"]) {
  const path = pipeline + "/" + file + ".json";
  if (existsSync(path)) {
    tests[file] = read(path);
    output.files[file] = Object.fromEntries(
      Object.keys(source.queries)
        .filter((id) => tests[file][id])
        .map((id) => [id, sha(JSON.stringify(tests[file][id]))]),
    );
  }
}
for (const [id, urls] of Object.entries(source.queries) as [string, Record<string, string>][]) {
  const orig = points.get(id)!;
  const before = [...points.values()].filter((r) => r.workflow_run_id === orig.workflow_run_id);
  const trial: Row = { original: stamp(orig), historicalDate: orig.date, scenarios: {} };
  output.targets[id] = trial;
  async function evaluate(
    key: string,
    rows: Row[],
    replacement: Row | undefined,
    check = false,
    retime = false,
  ) {
    await sql`DELETE FROM benchmark_results WHERE workflow_run_id=${orig.workflow_run_id}`;
    await put(retime ? rows.map((r) => ({ ...r, date: output.snapshotDate })) : rows);
    if (retime)
      await sql`UPDATE workflow_runs SET run_started_at=${output.snapshotDate + "T23:59:59Z"}, date=${output.snapshotDate} WHERE id=${orig.workflow_run_id}`;
    let payload: Row = {};
    let summary: Row = {};
    for (const [name, url] of Object.entries(urls)) {
      if (retime && !name.startsWith("latest-")) continue;
      const isRows = name.endsWith("-rows");
      const got: any = await query(url, isRows);
      if (check) {
        const pub = grab(url);
        assert.deepEqual(got, isRows ? ids(pub) : pack(pub), String(url));
        output.baselineChecks++;
      }
      payload[name] = got;
      const targetId = replacement?.id;
      const picked = isRows ? null : (got.points.find((p: Row) => p.id === targetId) ?? null);
      summary[name] = isRows
        ? { n: got.length, found: got.includes(targetId) }
        : { n: got.points.length, picked };
    }
    if (retime)
      await sql`UPDATE workflow_runs SET run_started_at=${orig.run_started_at}, date=${orig.date} WHERE id=${orig.workflow_run_id}`;
    const digest = sha(JSON.stringify(payload));
    snapshots[digest] = payload;
    trial.scenarios[key] = {
      projection: digest,
      sameMeasurement: replacement ? measure(replacement) === measure(orig) : false,
      selected: replacement ? stamp(replacement) : null,
      runPoints: rows.length,
      views: summary,
    };
  }
  await evaluate("public", before, orig, true);
  // Observe each date on which any AgentX series in the model group changed. Keep transition dates.
  trial.transitions = [];
  let previous = "";
  for (const date of [...new Set(hist.map((r: Row) => r.date))]
    .filter((date) => date >= orig.date)
    .sort()) {
    const all: any = await query(urls["historical-all"].replace(orig.date, date), false);
    const physical: any = await query(urls["historical-rows"].replace(orig.date, date), true);
    const k = all.points.find((p: Row) => p.id === id);
    const flags = {
      inSql: physical.includes(id),
      inSeries: !!k,
      frontier: k?.frontier ?? false,
      bestPerSku: k?.bestPerSku ?? false,
    };
    if (JSON.stringify(flags) !== previous) {
      trial.transitions.push({
        date,
        ...flags,
        skuFront: all.points.filter((p: Row) => p.frontier && p.bestPerSku).map((p: Row) => p.id),
      });
      previous = JSON.stringify(flags);
    }
  }
  for (const [method, results] of Object.entries(tests) as [string, any][]) {
    if (!results[id]) {
      assert(process.env.ALLOW_PARTIAL === "1", "incomplete " + method + " " + id);
      continue;
    }
    for (const flag of ["true", "false", "missing"]) {
      assert(flag in results[id]);
      const data = results[id][flag];
      let rows: Row[] = [];
      let target: Row | undefined;
      if (method === "selectedRuns") {
        const parsed: Row[] = data.filter(
          (r: Row) =>
            r.benchmark_type === "agentic_traces" && ["glm5.2", "glm5.3"].includes(r.model),
        );
        parsed.sort((a: Row, b: Row) => slot(a).localeCompare(slot(b)));
        for (const [n, r] of parsed.entries()) {
          const old = before.find((q) => slot(q) === slot(r) && measure(q) === measure(r));
          const pt = internal(r, old?.id ?? String(9000000 + n), orig);
          rows.push(pt);
          if (slot(r) === slot(orig)) {
            assert(!target);
            target = pt;
          }
        }
      } else {
        rows = before.filter((p) => p.id !== id);
        if (data) {
          target = internal(data, id, orig);
          rows.push(target);
        }
      }
      const name = method + "/" + flag;
      await evaluate(name, rows, target);
      if (method === "selectedRuns" || method === "database")
        await evaluate("retime/" + name, rows, target, false, true);
    }
  }
  for (const key of Object.keys(trial.scenarios).filter((s) => s.endsWith("/false"))) {
    const branch = key.slice(0, -5);
    for (const flag of ["true", "missing"])
      assert.deepEqual(trial.scenarios[key], trial.scenarios[branch + flag], branch + flag);
  }
  await sql`DELETE FROM benchmark_results WHERE workflow_run_id=${orig.workflow_run_id}`;
  await put(before);
}
writeFileSync(out + "/outcomes.json", JSON.stringify(output, null, 2) + "\n");
writeFileSync(out + "/projections.json.gz", gzipSync(JSON.stringify(snapshots)));
console.log(
  "baseline verified",
  output.baselineChecks,
  "routes;",
  Object.keys(snapshots).length,
  "distinct projections",
);
process.exit(0);
