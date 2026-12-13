import { describe, expect, it } from 'bun:test';
import { computeChartDataFromMetricPhases } from './compute-chart-series';
import { cacheHitRatesFromPromptTokenTotals } from './trace-replay-ingest';

function series(
  endpoint_url: string,
  counts: number[],
  start = 10,
  labels: Record<string, string> = {},
) {
  return {
    endpoint_url,
    labels: { model_name: 'm', engine_type: 'unified', ...labels },
    timeslices: counts.map((total, i) => ({
      start_ns: (start + i) * 1e9,
      end_ns: (start + i + 1) * 1e9,
      total,
      rate: total,
    })),
  };
}
const device = (endpoint: string, counts: number[]) =>
  series(endpoint, counts, 10, { cache_source: 'device' });
type Counter = ReturnType<typeof series>;
function rates(prompts: Counter[], cached: Counter[], disagg = false) {
  const data = computeChartDataFromMetricPhases(
    {
      'sglang:prompt_tokens': { series: prompts },
      'sglang:cached_tokens': { series: cached },
    },
    {},
    { framework: 'sglang', disagg },
  );
  return cacheHitRatesFromPromptTokenTotals(data.promptTokenTotals);
}
const unknown = { gpu: null, cpu: null };
describe('SGLang meter alignment', () => {
  it.each([
    series('b', [100, 100]),
    series('b', [100, 100], 20),
    series('a', [100, 100], 20),
    series('a', [100, 100], 11),
    series('a', [100, 100], 10, { model_name: 'other' }),
    series('a', [100, 100], 10, { engine_type: 'decode' }),
    series('a', [100, 100], 10, { dp_rank: '1' }),
    series('a', [100, 100, 0]),
  ])('rejects mismatched counter %j', (other) => {
    expect(rates([other], [device('a', [80, 80])])).toEqual(unknown);
  });
  it('checks every endpoint even if the grand total fits', () => {
    const prompts = [series('a', [100]), series('b', [200])];
    const first = device('a', [80]),
      second = device('b', [100]);
    expect(rates(prompts, [second, first])).toEqual({ gpu: 0.6, cpu: null });
    expect(rates(prompts, [first])).toEqual(unknown);
    expect(rates(prompts, [first, second, series('c', [5], 10, { cache_source: 'host' })])).toEqual(
      unknown,
    );
    expect(rates(prompts, [device('a', [101]), second])).toEqual(unknown);
    expect(rates([series('b', [100])], [first], true)).toEqual(unknown);
  });
  it('rejects gaps and partial host sampling', () => {
    const prompt = series('a', [100, 100, 100]),
      hits = device('a', [50, 50, 50]);
    expect(rates([prompt], [hits, series('a', [10], 10, { cache_source: 'host' })])).toEqual(
      unknown,
    );
    hits.timeslices.splice(1, 1);
    expect(rates([prompt], [hits])).toEqual(unknown);
  });
});

it('keeps the 80% control and rejects duplicate, overlapping and negative counter samples', () => {
  const p = series('a', [100, 100]),
    h = device('a', [80, 80]);
  expect(rates([p], [h])).toEqual({ gpu: 0.8, cpu: null });
  expect(rates([p], [h, h])).toEqual(unknown);
  expect(rates([p], [device('a', [80, -2])])).toEqual(unknown);
  h.timeslices[1]!.start_ns -= 1;
  const data = computeChartDataFromMetricPhases(
    { 'sglang:prompt_tokens': { series: [p] }, 'sglang:cached_tokens': { series: [h] } },
    {},
    { framework: 'sglang' },
  );
  expect(cacheHitRatesFromPromptTokenTotals(data.promptTokenTotals)).toEqual(unknown);
  expect(data.series.prefixCacheHitRate).toEqual([]);
  for (const source of data.series.metricSources) expect(source.prefixCacheHitRate).toEqual([]);
});
