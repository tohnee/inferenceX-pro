import { prepareTraceReplay, persistPreparedTraceReplay } from './trace-replay-ingest';
import type { PGlite } from '@electric-sql/pglite';
import { afterAll, afterEach, beforeAll, beforeEach, describe, expect, it } from 'bun:test';

import { stubEnv, unstubAllEnvs } from '../lib/test-helpers';
import { migratedPglite, pgliteDriverSql, type PgliteSql } from '../lib/test-pglite';
import { getBenchmarkPresence } from '../queries/benchmark-presence';
import {
  bulkIngestBenchmarkRows,
  insertServerLog,
  insertServerLogFiles,
  type BenchmarkPersistenceInput,
} from './benchmark-ingest';

let db: PGlite;
let sql: PgliteSql;

beforeAll(async () => {
  db = await migratedPglite();
  sql = await pgliteDriverSql(db);
}, 30_000);

afterAll(async () => {
  await sql?.end();
  await db?.close();
});

beforeEach(async () => {
  await db.exec(`TRUNCATE workflow_runs, configs RESTART IDENTITY CASCADE;
    INSERT INTO workflow_runs (id, github_run_id, run_attempt, name, created_at, date)
    VALUES (1, 34557177019, 1, 'Run Sweep', '2026-09-11T04:00:00Z', '2026-09-11');
    INSERT INTO configs (id, model, hardware, framework, precision, spec_method, disagg,
      is_multinode, prefill_tp, prefill_ep, prefill_dp_attention, prefill_num_workers,
      decode_tp, decode_ep, decode_dp_attention, decode_num_workers,
      num_prefill_gpu, num_decode_gpu)
    VALUES (1, 'dsr1', 'b200', 'sglang', 'fp4', 'none', false, false, 8, 1, false, 0,
              8, 1, false, 0, 8, 8);`);
});

const AUDIT = {
  source: 'power_validation_a_conc48.json',
  window_start_unix: 1,
  window_end_unix: 2,
};
const LATER = {
  source: 'power_validation_b_conc48.json',
  window_start_unix: 3,
  window_end_unix: 4,
};

function row(overrides: Partial<BenchmarkPersistenceInput> = {}): BenchmarkPersistenceInput {
  return {
    configId: 1,
    benchmarkType: 'agentic_traces',
    isl: null,
    osl: null,
    conc: 48,
    offloadMode: 'off',
    image: 'img',
    recipeFingerprint: 'recipe-a',
    agentxSourceSha256: 'a'.repeat(64),
    metrics: { power_valid: 1 },
    ...overrides,
  };
}

async function ingest(...rows: BenchmarkPersistenceInput[]) {
  await bulkIngestBenchmarkRows(sql, rows, 1, '2026-09-11');
  const stored = await db.query<{ power_audit: unknown }>(
    'SELECT power_audit FROM benchmark_results ORDER BY id',
  );
  return stored.rows.map((r) => r.power_audit);
}

describe('bulkIngestBenchmarkRows — power_audit on conflict', () => {
  it('keeps a same-source agentic audit across a copy without one and lets a carried audit replace it', async () => {
    expect(await ingest(row({ powerAudit: AUDIT }))).toEqual([AUDIT]);
    expect(await ingest(row())).toEqual([AUDIT]);
    expect(await ingest(row({ powerAudit: LATER }))).toEqual([LATER]);
  });

  it('still clears a single-turn audit when the fresh artifact carries none', async () => {
    const singleTurn = row({ benchmarkType: 'single_turn', isl: 1024, osl: 1024 });
    expect(await ingest({ ...singleTurn, powerAudit: AUDIT })).toEqual([AUDIT]);
    expect(await ingest(singleTurn)).toEqual([null]);
  });
});

describe('insertServerLog', () => {
  it('publishes log presence for the rows it links', async () => {
    const { insertedIds } = await bulkIngestBenchmarkRows(
      sql,
      [row({ conc: 1 }), row({ conc: 2 }), row({ conc: 4 })],
      1,
      '2026-09-11',
    );
    expect(await getBenchmarkPresence(sql)).toEqual({ trace: [], log: [] });
    await insertServerLog(sql, insertedIds, 'log');
    expect(await getBenchmarkPresence(sql)).toEqual({ trace: [], log: [1, 3] });
  });
});

describe('insertServerLogFiles sanitization', () => {
  afterEach(() => {
    unstubAllEnvs();
  });

  it('stores sanitized text in the primary, child rows and their blocks', async () => {
    await db.exec('TRUNCATE server_logs RESTART IDENTITY CASCADE');
    stubEnv('SERVER_LOG_BLOCKS', '1');
    const { insertedIds } = await bulkIngestBenchmarkRows(sql, [row()], 1, '2026-09-11');
    await insertServerLogFiles(sql, insertedIds, [
      { fileName: 'server.log', logText: 'listening on 198.51.100.7:8000 and 10.0.0.2:8000\n' },
      { fileName: 'router.log', logText: 'HF_TOKEN=hf_abcdefghijklmnopqrstuvwxyzABCDEF12\n' },
    ]);

    const server = 'listening on ***REDACTED***:8000 and 10.0.0.2:8000\n';
    const router = 'HF_TOKEN=***REDACTED***\n';
    expect(await sql`select server_log from server_logs`).toEqual([{ server_log: server }]);
    expect(await sql`select log_text from server_log_files`).toEqual([{ log_text: router }]);
    expect(
      await sql`select file_name, char_count::int from server_log_block_files order by file_name`,
    ).toEqual([
      { file_name: 'router.log', char_count: router.length },
      { file_name: 'server.log', char_count: server.length },
    ]);
  });
});

function candidate(source: string | null, throughput = 1, conc = 48) {
  return { ...row({ metrics: { tput_per_gpu: throughput }, conc }), agentxSourceSha256: source };
}
const saveRows = (...rows: BenchmarkPersistenceInput[]) =>
  bulkIngestBenchmarkRows(sql, rows, 1, '2026-09-11');
const read = async () => {
  const [current] = await sql`select * from benchmark_results`;
  return current!;
};
const prepare = async () => ({
  ...(await prepareTraceReplay(
    Buffer.from(
      [10, 20, 30]
        .map((ms) =>
          JSON.stringify({
            metrics: { full_response_inter_token_latency: { unit: 'ms', value: ms } },
          }),
        )
        .join('\n'),
    ),
    null,
  )),
  cacheHitRates: { gpu: 0.8657529368224487, cpu: 1 / 9 },
});
describe('AgentX source conflicts', () => {
  const A = 'a'.repeat(64);
  const B = 'b'.repeat(64);
  it.each([
    [A, B],
    [A, null],
    [null, A],
    [null, null],
  ])(
    'does not mix fresh metrics into a different or unknown source (%s, %s)',
    async (old, incoming) => {
      const first = await saveRows(candidate(old));
      await insertServerLog(sql, first.insertedIds, 'log from A');
      const trace =
        await sql`insert into agentic_trace_replay(request_count) values (3) returning id`;
      await sql`update benchmark_results set trace_replay_id=${trace[0].id}`;
      const before = await sql`select * from benchmark_results`;
      const result = await saveRows(candidate(incoming, 2));
      expect(await sql`select * from benchmark_results`).toEqual(before);
      expect(result.insertedIds).toEqual([]);
      expect(result.sourceConflicts).toHaveLength(1);
      expect(result.dupCount).toBe(0);
    },
  );
  it('will not authorize late linkers for a different source even before the first linker runs', async () => {
    await saveRows(candidate(A));
    const other = await saveRows(candidate(B));
    expect(other.insertedIds).toEqual([]);
  });
  it('returns the same ID when the complete source is unchanged', async () => {
    const first = await saveRows(candidate(A));
    const repeat = await saveRows(candidate(A));
    expect(repeat.insertedIds).toEqual(first.insertedIds);
    expect(repeat.dupCount).toBe(1);
  });
  it('refuses only the conflicting key in a two-row batch', async () => {
    const first = await saveRows(candidate(A));
    const result = await saveRows(candidate(B, 2), candidate(B, 3, 56));
    expect(result.insertedIds).toHaveLength(1);
    expect(result.insertedIds).not.toContain(first.insertedIds[0]!);
    expect(result.sourceConflicts).toHaveLength(1);
    expect(
      await sql`select (metrics->>'tput_per_gpu')::int as t from benchmark_results order by conc`,
    ).toEqual([{ t: 1 }, { t: 3 }]);
  });
});

describe('same-source AgentX re-ingest', () => {
  const original = {
    median_itl: 0.03,
    median_intvty: 33.33,
    server_cpu_cache_hit_rate: 0.11111,
    server_gpu_cache_hit_rate: 0.85631,
    tput_per_gpu: 123,
  };
  const save = (input: BenchmarkPersistenceInput = row({ metrics: original })) =>
    bulkIngestBenchmarkRows(sql, [input], 1, '2026-09-11');
  it('keeps all trace-derived keys and exact values at the second and third SQL upserts', async () => {
    const prepared = await prepare();
    const first = await save();
    await insertServerLog(sql, first.insertedIds, 'server log');
    await persistPreparedTraceReplay(sql, first.insertedIds, prepared);
    const expected = await read();
    expect(expected.metrics).toMatchObject({
      median_full_response_itl: 0.02,
      median_itl: 0.02,
      median_intvty: 50,
      server_gpu_cache_hit_rate: 0.8657529368224487,
      server_cpu_cache_hit_rate: 1 / 9,
    });
    for (let i = 0; i < 2; i++) {
      const next = await save();
      expect(await read()).toEqual(expected);
      await insertServerLog(sql, next.insertedIds, 'server log');
      await persistPreparedTraceReplay(sql, next.insertedIds, prepared);
      expect(await read()).toEqual(expected);
    }
  });

  it('keeps previously derived metrics while a lost trace link awaits repair', async () => {
    const prepared = await prepare();
    const first = await save();
    await persistPreparedTraceReplay(sql, first.insertedIds, prepared);
    const expected = await read();
    await sql`update benchmark_results set trace_replay_id = null`;

    const retry = await save();
    expect(retry.insertedIds).toEqual(first.insertedIds);
    // If the worker stops after the upsert, these metrics remain visible.
    expect(await read()).toEqual({ ...expected, trace_replay_id: null });
    await persistPreparedTraceReplay(sql, retry.insertedIds, prepared);
    const repaired = await read();
    expect(repaired.trace_replay_id).not.toBeNull();
    expect(repaired.metrics).toEqual(expected.metrics);
  });

  it('refreshes independent aggregate fields while retaining trace cache precision', async () => {
    const rates = {
      ...(await prepare()),
      fullResponseMetrics: {},
      cacheHitRates: { cpu: null, gpu: 0.9285930687281296 },
    };
    const first = await save(row({ metrics: { ...original, obsolete: 42 } }));
    await persistPreparedTraceReplay(sql, first.insertedIds, rates);
    await save(row({ metrics: { ...original, power_valid: 0, median_itl: 0.05 } }));
    const { metrics: got } = await read();
    expect(got).toMatchObject({
      power_valid: 0,
      median_itl: 0.05,
      server_gpu_cache_hit_rate: 0.9285930687281296,
    });
    expect(got).not.toHaveProperty('obsolete');
  });

  it.each(['log', 'trace', 'both'])(
    'finishes a same-source interrupted %s attachment',
    async (missing) => {
      const prepared = await prepare();
      const first = await save();
      if (missing === 'trace') await insertServerLog(sql, first.insertedIds, 'server log');
      if (missing === 'log') await persistPreparedTraceReplay(sql, first.insertedIds, prepared);
      const before = await read();
      const next = await save();
      expect(next.insertedIds).toEqual(first.insertedIds);
      await insertServerLog(sql, next.insertedIds, 'server log');
      await persistPreparedTraceReplay(sql, next.insertedIds, prepared);
      const got = await read();
      expect(got.metrics).toMatchObject({ median_itl: 0.02, server_cpu_cache_hit_rate: 1 / 9 });
      for (const k of ['server_log_id', 'trace_replay_id']) {
        expect(got[k]).not.toBeNull();
        if (before[k] !== null) expect(got[k]).toBe(before[k]);
      }
    },
  );
});

describe('AgentX verdict, dataset binding and cache withdrawal', () => {
  it('binds only accepted rows and rolls back a different slug', async () => {
    const agentxSubmission = {
      submission_valid: null,
      submission_invalid_reasons: [],
      source: 'unknown' as const,
      raw_summary: null,
    };
    await saveRows(row({ datasetSlug: 'first', agentxSubmission }));
    const conflict = await saveRows(
      row({ agentxSourceSha256: 'b'.repeat(64), datasetSlug: 'second' }),
    );
    expect(conflict.insertedIds).toEqual([]);
    await expect(saveRows(row({ conc: 77, datasetSlug: 'second' }))).rejects.toThrow(
      'Conflicting dataset',
    );
    expect(await sql`select dataset_slug from run_datasets`).toEqual([{ dataset_slug: 'first' }]);
    expect(
      await sql`select conc, agentx_submission->'submission_valid' as valid from benchmark_results`,
    ).toEqual([{ conc: 48, valid: null }]);
  });
  it('withdraws both SGLang host aliases and retains tombstones on retry', async () => {
    const input = row({
      metrics: {
        server_gpu_cache_hit_rate: 0.3,
        server_cpu_cache_hit_rate: 0.1,
        server_external_cache_hit_rate: 0.1,
      },
    });
    const saved = await saveRows(input);
    const { writeCacheHitMetrics } = await import('./trace-replay-ingest');
    await writeCacheHitMetrics(sql, saved.insertedIds, { gpu: 0, cpu: 0.2 });
    await saveRows(input);
    const synced = await read();
    expect(synced.metrics).toEqual({
      server_gpu_cache_hit_rate: 0,
      server_cpu_cache_hit_rate: 0.2,
      server_external_cache_hit_rate: 0.2,
    });
    await writeCacheHitMetrics(sql, saved.insertedIds, { gpu: null, cpu: null });
    await saveRows(input);
    const withdrawn = await read();
    expect(withdrawn.metrics).toEqual({
      server_cache_unresolved: 1,
    });
    await sql`update configs set framework='vllm'`;
    await sql`update benchmark_results set metrics='{"server_external_cache_hit_rate":0.2}'`;
    await writeCacheHitMetrics(sql, saved.insertedIds, { gpu: null, cpu: null });
    const otherFramework = await read();
    expect(otherFramework.metrics.server_external_cache_hit_rate).toBe(0.2);
  });
});
