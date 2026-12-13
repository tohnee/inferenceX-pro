import type { MetricsMap, RawMetric } from './compute-chart-series';

type Counter = NonNullable<RawMetric['series']>[number];
const IDENTITY = [
  'model_name',
  'engine_type',
  'component',
  'dynamo_component',
  'disaggregation_mode',
  'worker_id',
  'dp_rank',
  'tp_rank',
  'pp_rank',
  'ep_rank',
  'moe_ep_rank',
];
function meter(row: Counter) {
  return JSON.stringify([row.endpoint_url, ...IDENTITY.map((key) => row.labels?.[key])]);
}

export function sameSglangMeter(first: Counter, second: Counter): boolean {
  return meter(first) === meter(second);
}

// Only the unique prefill work counter may add explicit rank zero to an unranked
// endpoint. The hit and prompt observations themselves must share a strict identity.
export function sameSglangWorker(worker: Counter, endpoint: Counter): boolean {
  return (
    worker.endpoint_url === endpoint.endpoint_url &&
    IDENTITY.every(
      (key) =>
        worker.labels?.[key] === endpoint.labels?.[key] ||
        (key.endsWith('_rank') &&
          endpoint.labels?.[key] === undefined &&
          worker.labels?.[key] === '0'),
    )
  );
}

function windowOf(row: Counter, carry: number) {
  let start: number | undefined, end: number | undefined, first: number | undefined;
  let count = 0;
  for (const bucket of row.timeslices ?? []) {
    const { start_ns: a, end_ns: b } = bucket;
    if (
      a === undefined ||
      b === undefined ||
      !Number.isInteger(a) ||
      !Number.isInteger(b) ||
      a >= b
    )
      return null;
    const tokens = bucket.total ?? (bucket.rate ?? NaN) * ((b - a) / 1e9);
    if (
      !Number.isFinite(tokens) ||
      tokens < 0 ||
      tokens > Number.MAX_SAFE_INTEGER ||
      (bucket.total != null && !Number.isSafeInteger(tokens))
    )
      return null;
    if (carry) {
      if (tokens) {
        if (tokens !== carry) return null;
        carry = 0;
      }
      continue;
    }
    if (end !== undefined && a !== end) return null;
    start ??= a;
    if (tokens > 0) first ??= b;
    end = b;
    count += tokens;
  }
  if (start === undefined || end === undefined || carry) return null;
  return { start, end, first, count };
}

/** Compare physical profiling intervals before using a cross-engine total.
 * Plot alignment can hide gaps, and equal sums cannot prove common origin.
 */
export function sglangWindowConflict(profile: MetricsMap, carry = 0): boolean {
  const prompts = profile['sglang:prompt_tokens']?.series ?? [];
  const cached = (profile['sglang:cached_tokens']?.series ?? []).filter(
    (s) => s.timeslices?.length || s.stats?.total !== undefined,
  );
  if (!cached.length) return false;
  const keys = new Set([...prompts, ...cached].map(meter));
  for (const key of keys) {
    const p = prompts.filter((s) => meter(s) === key);
    const h = cached.filter((s) => meter(s) === key);
    if (!p.length || !h.length) return true;
    const denominators = p.map((row) => ({ row, span: windowOf(row, 0) }));
    const active = denominators.filter((d) => d.span?.count !== 0);
    let prompt = 0;
    for (const { span } of denominators) {
      if (!span) return true;
      prompt += span.count;
    }
    const layers = new Map<string, number>();
    for (const hit of h) {
      const layer = hit.labels?.cache_source ?? 'total';
      const span = windowOf(hit, carry);
      if (!span || layers.has(layer)) return true;
      layers.set(layer, span.count);
      for (const { row, span: den } of active.length ? active : denominators) {
        if (!den || den.end !== span.end) return true;
        if (den.start === span.start) continue;
        // Ignore only proved leading zeros up to the first request bucket.
        if (
          den.start < span.start &&
          den.first !== undefined &&
          span.start < den.first &&
          den.first < den.end &&
          row.timeslices?.some((b) => b.total === 0 && (b.end_ns ?? Infinity) <= span.start)
        )
          continue;
        if (
          carry &&
          den.start <= span.start &&
          span.start < den.end &&
          span.start <= (row.timeslices?.[0]?.end_ns ?? -Infinity)
        )
          continue;
        return true;
      }
    }
    const total = layers.get('total');
    layers.delete('total');
    const hits = [...layers.values()].reduce((sum, value) => sum + value, 0);
    if (total !== undefined && layers.size && hits !== total) return true;
    if ((total ?? hits) > prompt * (1 + 1e-9)) return true;
  }
  return false;
}
