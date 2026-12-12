// Called by check-agentx.py with a freshly verified, temporary artifact bundle.
import assert from "node:assert/strict";
import path from "node:path";
import { readBenchmarkArtifacts } from "../InferenceX-app/packages/db/src/etl/benchmark-artifacts";
import { createSkipTracker } from "../InferenceX-app/packages/db/src/etl/skip-tracker";
import { prepareTraceReplay } from "../InferenceX-app/packages/db/src/etl/trace-replay-ingest";

const [mode, folder, ...parameters] = process.argv.slice(2);
if (!folder) throw new Error("Use publication/check-agentx.py");
if (mode === "invalid") {
  const [runId, id] = parameters;
  const rows = readBenchmarkArtifacts(folder, {
    runId: Number(runId),
    tracker: createSkipTracker(),
  }).flatMap((file) => file.rows);
  assert.equal(rows.length, 1);
  assert.equal(rows[0]?.excluded, "submission_invalid");
  assert.equal(rows[0]?.submission?.submission_valid, false);
  assert.ok(!rows[0]?.mapped);
  console.log(id, "submission_invalid");
} else if (mode === "cache") {
  const [id, hits, prompt, removed] = parameters.map(Number);
  const result = await prepareTraceReplay(
    path.join(folder, "profile_export.jsonl"),
    path.join(folder, "server_metrics_export.csv"),
    path.join(folder, "server_metrics_export.json"),
    { framework: "sglang" },
  );
  assert.equal(result.cacheEvidence?.prefixCacheHits, hits);
  assert.equal(result.cacheEvidence?.prompt, prompt);
  assert.equal(result.cacheEvidence?.removedWarmup?.hits ?? 0, removed);
  assert.equal(result.cacheHitRates?.gpu, hits! / prompt!);
  console.log(id, result.cacheHitRates?.gpu, "deducted warmup hits", removed);
} else throw new Error("Unknown check");
