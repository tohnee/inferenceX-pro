import assert from 'node:assert/strict';
import path from 'node:path';
const root = path.resolve(process.argv[2]);
const load = (p: string) => import(path.join(root, 'packages', p));
const { perPoolThroughputPatch: split } = await load('db/src/etl/disagg-throughput.ts');
const { fullResponseMetricsFromProfile: stats } = await load(
  'db/src/etl/full-response-interactivity.ts',
);
const {
  computeTierReads: tiers,
  computeTcoFeed: feed,
  computeTcoScores: scores,
  DEFAULT_WORKLOADS: workloads,
} = await load('app/src/lib/calculator/tco-feed.ts');
const { benchmarkCurveScope: scope } = await load('constants/src/benchmark-curve.ts');
const pool = split({ input_tput_per_gpu: 200, output_tput_per_gpu: 75, tput_per_gpu: 275 }, 2, 6);
assert.equal(pool.input_tput_per_gpu, 800);
assert.equal(pool.output_tput_per_gpu, 100);
assert.equal(split(pool, 2, 6), null);
const intvty = stats(
  [10, 30]
    .map((v) =>
      JSON.stringify({ metrics: { full_response_inter_token_latency: { value: v, unit: 'ms' } } }),
    )
    .join('\n'),
);
assert.equal(intvty.mean_intvty, 50);
const points = [
  { interactivity: 40, throughput: 200, date: '2026-01-01' },
  { interactivity: 60, throughput: 100, date: '2026-01-02' },
];
const reads = tiers(points, [30, 40, 50, 70]);
assert.deepEqual(
  reads.map((r: any) => r.throughput_per_gpu),
  [200, 200, 140.625, 0],
);
const mk = (hardware: string, isl: number, output_tput_per_gpu: number) => ({
  hardware,
  isl,
  osl: 1024,
  metrics: { median_intvty: 50, output_tput_per_gpu },
  date: '2026-01-01',
});
const sparse = [mk('A', 8192, 100), mk('B', 8192, 110), mk('B', 1024, 110)];
const score = (ws: any[], a = 0.25) =>
  scores(
    feed(sparse, ws, [50]),
    ws,
    [50],
    [1],
    ws.map(() => 1 / ws.length),
    a,
  );
const full = score(workloads),
  shared = score(workloads.slice(1)),
  zeroAlpha = score(workloads, 0);
assert.deepEqual(
  full.map((r: any) => r.score),
  [300, 233.75],
);
assert.deepEqual(
  shared.map((r: any) => r.score),
  [300, 330],
);
assert.deepEqual(
  zeroAlpha.map((r: any) => r.score),
  [100, 110],
);
const curve = (kind: string, spec_method: string, disagg: boolean) =>
  scope({
    model: 'example',
    hardware: 'test',
    framework: 'test',
    precision: 'fp8',
    benchmark_type: kind,
    spec_method,
    disagg,
  });
const folded = (kind: string) => curve(kind, 'off', false) === curve(kind, 'mtp', true);
assert.equal(folded('agentic_traces'), true);
assert.equal(folded('single_turn'), false);
console.log(
  JSON.stringify(
    {
      synthetic: true,
      pool,
      intvty,
      reads,
      workloads,
      sparse,
      full,
      shared,
      zeroAlpha,
      scopeFolded: { agentic: folded('agentic_traces'), fixed: folded('single_turn') },
    },
    null,
    2,
  ),
);
