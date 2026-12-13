// Run only via regression.py. The fresh cluster has no TCP listener.
import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";
import { createHash } from "node:crypto";
import postgres from "../../InferenceX-app/packages/db/node_modules/postgres";
import { writeChartSeriesBackfill } from "../../InferenceX-app/packages/db/src/lib/backfill-chart-series-row";
import { runMigrations } from "../../InferenceX-app/packages/db/src/lib/migration-runner";
import { readBenchmarkArtifacts } from "../../InferenceX-app/packages/db/src/etl/benchmark-artifacts";
import { createSkipTracker } from "../../InferenceX-app/packages/db/src/etl/skip-tracker";
import { dropSupersededJobCopies } from "../../InferenceX-app/packages/db/src/etl/retry-copies";
import { bindAgentxSource } from "../../InferenceX-app/packages/db/src/etl/agentx-source";
import { createConfigCache } from "../../InferenceX-app/packages/db/src/etl/config-cache";
import {
  bulkIngestBenchmarkRows,
  insertServerLogFilePaths,
} from "../../InferenceX-app/packages/db/src/etl/benchmark-ingest";
import {
  prepareTraceReplay,
  persistPreparedTraceReplay,
  cacheHitRatesFromPromptTokenTotals,
  writeCacheHitMetrics,
} from "../../InferenceX-app/packages/db/src/etl/trace-replay-ingest";
import {
  CHART_SERIES_VERSION,
  computeChartDataFromMetricPhases,
} from "../../InferenceX-app/packages/db/src/etl/compute-chart-series";
import { getBenchmarksForRun } from "../../InferenceX-app/packages/db/src/queries/benchmarks";
import { buildReplayTimeline } from "../../InferenceX-app/packages/app/src/components/inference/replay/buildReplayTimeline";
import { buildFrameData } from "../../InferenceX-app/packages/app/src/components/inference/replay/replayFrameData";

const temp = fs.realpathSync(process.argv[2]!);
const port = 55439;
assert.ok(
  /^ixpg-[a-z0-9_]+$/.test(path.basename(temp)) &&
    fs.statSync(path.join(temp, ".s.PGSQL." + port)).isSocket(),
);
const connection = {
  host: temp,
  port,
  user: "replay",
  database: "postgres",
  ssl: false,
  max: 1,
  onnotice: () => {},
} as const;
const sql = postgres(connection);
const cases = JSON.parse(fs.readFileSync(path.join(temp, "cases.json"), "utf8"));
const sha = (data: string | Buffer) => createHash("sha256").update(data).digest("hex");
const results: any[] = [];
const workflow = new Map<number, number>();
const date = "2026-10-21";
try {
  const [info] =
    await sql`select current_setting('data_directory') as dir, current_setting('server_version') as version,
  inet_server_addr() is null and current_setting('listen_addresses') = '' as isolated`;
  assert.equal(info!.dir, path.join(temp, "pg"));
  assert.ok(info!.isolated);
  const all = path.resolve(import.meta.dir, "../../InferenceX-app/packages/db/migrations");
  const migrations = await runMigrations(sql, all);
  const upgrades = [];
  for (const version of ["official", "pro"]) {
    const db = "prior_" + version;
    await sql.unsafe("create database " + db);
    const prior = postgres({ ...connection, database: db });
    try {
      const subset = path.join(temp, db);
      fs.mkdirSync(subset);
      for (const name of fs.readdirSync(all).filter((n) => n.endsWith(".sql"))) {
        const addon = /^(030_agentx|031_trace)/.test(name);
        const upstream = name.startsWith("030_append_");
        if (version === "official" ? addon : upstream) continue;
        fs.copyFileSync(path.join(all, name), path.join(subset, name));
      }
      const initial = await runMigrations(prior, subset);
      const spec = cases["445706"];
      const item = readBenchmarkArtifacts(path.join(temp, "445706"), {
        runId: spec.run,
        tracker: createSkipTracker(),
      })[0]!.rows[0]!.mapped!;
      const cid = await createConfigCache(prior).getOrCreateConfig(item.config);
      await prior`insert into workflow_runs(id,github_run_id,run_attempt,name,created_at,date)
        values(1,${spec.run},1,'Upgrade probe','2026-10-21T00:00:00Z',${date})`;
      await prior`insert into benchmark_results(workflow_run_id,config_id,benchmark_type,date,conc,metrics)
        values(1,${cid},'agentic_traces',${date},${item.conc},${prior.json(item.metrics)}::jsonb)`;
      const snapshot = async () =>
        Array.from(
          await prior`select id,metrics,trace_replay_id,server_log_id from benchmark_results`,
        );
      const original = await snapshot();
      const added = await runMigrations(prior, all);
      assert.equal(initial + added, migrations);
      assert.equal(await runMigrations(prior, all), 0);
      assert.deepEqual(await snapshot(), original);
      const [legacy] =
        await prior`select agentx_source_sha256,agentx_submission from benchmark_results`;
      assert.equal(legacy!.agentx_source_sha256, null);
      assert.equal(legacy!.agentx_submission, null);
      upgrades.push({ version, initial, added, idempotent: true, legacyUnchanged: true });
    } finally {
      await prior.end();
    }
  }
  const configs = createConfigCache(sql);
  const read = async (id: number) =>
    (
      await sql`select id,trace_replay_id,server_log_id,agentx_source_sha256,agentx_submission,metrics,trace_cache_metrics,trace_cache_evidence from benchmark_results where id=${id}`
    )[0]!;
  const rows = async () =>
    await sql`select id,trace_replay_id,server_log_id,metrics from benchmark_results order by id`;
  for (const point of Object.keys(cases)) {
    console.log("checking", point);
    const spec = cases[point],
      root = path.join(temp, point);
    const readRows = () =>
      readBenchmarkArtifacts(root, { runId: spec.run, tracker: createSkipTracker() }).flatMap(
        (file) => file.rows.map((row) => ({ file, row })),
      );
    const initial = readRows();
    if (spec.kind !== "cache") {
      const bad = initial.filter((r) => r.row.excluded === "submission_invalid");
      assert.equal(bad.length, 1);
      assert.equal(bad[0]!.row.submission?.submission_valid, false);
      assert.ok(!bad[0]!.row.mapped);
    }
    // Deliberately give the invalid copy the latest timestamp, also check the rollup path.
    const metas = initial.map(({ file, row }) => ({
      name: file.path.split("/")[0]!,
      created_at: row.mapped ? "2026-10-01T00:00:00Z" : "2026-10-02T00:00:00Z",
    }));
    if (spec.kind !== "cache") {
      const bad = initial.find((r) => r.row.excluded === "submission_invalid")!;
      fs.mkdirSync(path.join(root, "results_bmk"));
      fs.copyFileSync(path.join(root, bad.file.path), path.join(root, "results_bmk", "copy.json"));
    }
    const selected = dropSupersededJobCopies(root, metas, spec.run);
    assert.equal(selected.unordered.length, 0);
    const after = readRows(),
      accepted = after.filter((r) => r.row.mapped);
    assert.equal(accepted.length, spec.kind === "invalid" ? 0 : 1);
    if (!accepted.length) {
      results.push({ point, decision: "submission_invalid", accepted: 0 });
      continue;
    }
    const { file, row } = accepted[0]!;
    assert.equal(file.path.split("/")[0], spec.winner);
    if (spec.kind === "retry") assert.equal(row.submission?.submission_valid, true);
    const mapped = row.mapped!;
    const configId = await configs.getOrCreateConfig(mapped.config);
    const raw = path.join(root, spec.raw, "aiperf_artifacts");
    const trace = {
      profileJsonl: path.join(raw, "profile_export.jsonl"),
      serverMetricsCsv: path.join(raw, "server_metrics_export.csv"),
      serverMetricsJson: path.join(raw, "server_metrics_export.json"),
    };
    const logs = [{ fileName: path.basename(spec.log), path: path.join(root, spec.log) }];
    const attempt = Number(row.raw.run_attempt ?? 1);
    const bind = await bindAgentxSource(root, file, trace, logs, { id: spec.run, attempt });
    const fingerprint = await bind(
      0,
      path.relative(root, path.join(raw, "profile_export_aiperf.json")),
    );
    const input = {
      ...mapped,
      configId,
      agentxSourceSha256: fingerprint,
      agentxSubmission: row.submission,
    };
    const prep = await prepareTraceReplay(
      trace.profileJsonl,
      trace.serverMetricsCsv,
      trace.serverMetricsJson,
      mapped.config,
    );
    assert.ok(prep.timelineRequests > 0);
    assert.equal(sha(fs.readFileSync(trace.profileJsonl)), spec.profileSha);
    if (spec.requests) assert.equal(prep.timelineRequests, spec.requests);
    if (spec.kind === "cache") {
      assert.equal(prep.cacheEvidence?.prefixCacheHits, spec.hits);
      assert.equal(prep.cacheEvidence?.prompt, spec.prompt);
      assert.equal(prep.cacheEvidence?.removedWarmup?.hits ?? 0, spec.deducted);
    }
    if (!workflow.has(spec.run)) {
      const [wr] =
        await sql`INSERT INTO workflow_runs(github_run_id,run_attempt,name,created_at,date)
       VALUES(${spec.run},${attempt},'Local regression','2026-10-21T00:00:00Z',${date}) returning id`;
      workflow.set(spec.run, Number(wr!.id));
    }
    const wr = workflow.get(spec.run)!;
    let first: any, firstAPI: any, coords: any;
    async function api(id: number) {
      const points = await getBenchmarksForRun(sql, mapped.config.model, spec.run);
      const row = points.find((p) => Number(p.id) === id);
      assert.ok(row, "local API query omitted " + point);
      return row;
    }
    const previous = Array.from(await rows());
    // Simulate interruption after upsert but before either linker.
    const partial = await bulkIngestBenchmarkRows(sql, [input], wr, date);
    const partialId = Number(partial.insertedIds[0]);
    const unlinked = await read(partialId);
    assert.equal(unlinked.trace_replay_id, null);
    assert.equal(unlinked.server_log_id, null);
    for (const pass of [1, 2, 3]) {
      const write = await bulkIngestBenchmarkRows(sql, [input], wr, date);
      assert.equal(write.insertedIds.length, 1);
      const id = Number(write.insertedIds[0]);
      assert.equal(id, partialId);
      if (first) assert.deepEqual(await read(id), first);
      await persistPreparedTraceReplay(sql, write.insertedIds, prep);
      await insertServerLogFilePaths(sql, write.insertedIds, logs);
      const stored = await read(id);
      assert.equal(stored.agentx_source_sha256, fingerprint);
      assert.ok(stored.trace_replay_id && stored.server_log_id);
      const visible = await api(id);
      const chart = { chartType: "interactivity", x: "median_intvty", y: "tput_per_gpu" } as const;
      const frames = buildFrameData(
        buildReplayTimeline(
          [visible],
          chart,
          "y_tpPerGpu",
          null,
          [visible.precision],
          "total",
          "total",
          "p90",
        ),
        0,
      );
      const xy = frames.map(({ x, y }) => [x, y]);
      assert.ok(xy.length > 0 && xy.flat().every(Number.isFinite));
      for (const [k, v] of Object.entries(spec.fields)) {
        const value = stored.metrics[k];
        assert.ok(
          typeof v === "number" && Math.abs(value - v) <= 1e-12 * Math.max(1, Math.abs(v)),
          point + " " + k + " expected " + v + " got " + value,
        );
        assert.equal(visible.metrics[k], value, k);
      }
      if (pass === 1) {
        first = stored;
        firstAPI = visible;
        coords = xy;
      } else {
        assert.deepEqual(stored, first);
        assert.deepEqual(visible, firstAPI);
        assert.deepEqual(xy, coords);
      }
    }
    // Recompute via the same backfill writer, including retained null decisions.
    const chart = JSON.parse(prep.chartSeriesJson!.toString());
    assert.equal(
      await writeChartSeriesBackfill(
        sql,
        first.trace_replay_id,
        chart,
        prep.cacheHitRates,
        prep.cacheEvidence,
      ),
      true,
    );
    assert.deepEqual(await read(first.id), first);
    assert.deepEqual(await api(Number(first.id)), firstAPI);
    const before = Array.from(await rows());
    assert.deepEqual(before.slice(0, -1), previous);
    const conflict = await bulkIngestBenchmarkRows(
      sql,
      [{ ...input, agentxSourceSha256: sha(fingerprint), metrics: { tput_per_gpu: 0 } }],
      wr,
      date,
    );
    assert.equal(conflict.insertedIds.length, 0);
    assert.equal(conflict.sourceConflicts?.length, 1);
    assert.deepEqual(Array.from(await rows()), before);
    assert.deepEqual(await read(first.id), first);
    const probes: string[] = [];
    if (point === "445706") {
      for (const kind of ["endpoint", "interval"]) {
        const json = JSON.parse(fs.readFileSync(trace.serverMetricsJson, "utf8"));
        const device = json.metrics["sglang:cached_tokens"].series[0];
        if (kind === "endpoint") device.endpoint_url += "/unrelated";
        else
          for (const bucket of device.timeslices) {
            bucket.start_ns += 1e9;
            bucket.end_ns += 1e9;
          }
        const data = computeChartDataFromMetricPhases(
          json.metrics,
          json.warmup_metrics,
          mapped.config,
        );
        assert.deepEqual(data.series.prefixCacheHitRate, []);
        const rates = cacheHitRatesFromPromptTokenTotals(data.promptTokenTotals);
        assert.deepEqual(rates, { gpu: null, cpu: null });
        await sql`begin`;
        try {
          await writeCacheHitMetrics(
            sql,
            [first.id],
            rates,
            { newlyLinked: false },
            data.promptTokenTotals,
          );
          await bulkIngestBenchmarkRows(sql, [input], wr, date);
          const withdrawn = await api(Number(first.id));
          assert.equal(withdrawn.metrics.server_cache_unresolved, 1);
          for (const tier of ["gpu", "cpu", "external"])
            assert.equal(withdrawn.metrics["server_" + tier + "_cache_hit_rate"], undefined);
        } finally {
          await sql`rollback`;
        }
        assert.deepEqual(await read(first.id), first);
        probes.push(kind);
      }
    }
    results.push({
      point,
      decision: spec.kind,
      accepted: 1,
      source: fingerprint,
      profileSha: spec.profileSha,
      requests: prep.timelineRequests,
      verdict: row.submission?.submission_valid,
      localId: first.id,
      trace: first.trace_replay_id,
      log: first.server_log_id,
      passes: 3,
      backfillStable: true,
      apiChart: coords,
      sourceConflictRejected: true,
      repairedLinks: true,
      withdrawalProbes: probes,
      sourceOfRate: first.metrics.server_cache_hit_rate_source,
      checked: spec.fields,
    });
  }
  assert.equal((await rows()).length, 7);
  fs.writeFileSync(
    path.join(temp, "results.json"),
    JSON.stringify(
      {
        postgres: info!.version,
        isolated: info!.isolated,
        migrations,
        upgrades,
        chartVersion: CHART_SERIES_VERSION,
        results,
      },
      null,
      2,
    ) + "\n",
  );
} finally {
  await sql.end();
}
