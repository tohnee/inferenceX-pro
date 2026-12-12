// Reproduce the observed deployment, cache and date cases through App replay functions.
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import path from "node:path";
import { buildReplayTimeline } from "../InferenceX-app/packages/app/src/components/inference/replay/buildReplayTimeline";
import { buildFrameData } from "../InferenceX-app/packages/app/src/components/inference/replay/replayFrameData";
import type { ChartDefinition } from "../InferenceX-app/packages/app/src/components/inference/types";
import type { BenchmarkRow } from "../InferenceX-app/packages/app/src/lib/api/api";

const file = path.join(import.meta.dir, "../cases/agentx-validity-history/population/points.jsonl");
const rows = new Map<string, BenchmarkRow>();
for (const line of readFileSync(file, "utf8").trim().split("\n")) {
  const row = JSON.parse(line) as BenchmarkRow;
  rows.set(String(row.id), row);
}
const chart = {
  chartType: "interactivity",
  x: "median_intvty",
  y: "tput_per_gpu",
} as ChartDefinition;
function replay(ids: number[], axis = "y_tpPerGpu", basis: "uncached" | "total" = "total") {
  const data = ids.map((id) => {
    const row = rows.get(String(id));
    assert.ok(row);
    return row;
  });
  return buildReplayTimeline(data, chart, axis, null, ["fp4"], basis, "total", "p90");
}
const deployed = buildFrameData(replay([439309], "y_outputTputPerGpu"), 0)[0]!;
const uncached = buildFrameData(replay([439222], "y_tpPerGpu", "uncached"), 0)[0]!;
assert.ok(Math.abs(deployed.y - 34.74697) < 1e-6);
assert.ok(Math.abs(uncached.y - 115.39848) < 1e-5);
const timeline = replay([439228, 439270, 439524]);
const first = buildFrameData(timeline, 0);
const last = buildFrameData(timeline, 1);
assert.deepEqual(
  first.map((p) => String(p.id)),
  ["439228"],
);
assert.equal(first[0]?.y, 10833.10515);
assert.ok(!last.some((p) => String(p.id) === "439228"));
assert.equal(last.find((p) => String(p.id) === "439524")?.y, 10965.61491);
console.log("Replay samples OK", deployed.y, uncached.y, timeline.dates);
