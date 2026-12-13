import path from 'node:path';

import type { SubmissionDecision } from './agentx-submission';
import type postgres from 'postgres';
import {
  isLogFileName,
  readCappedServerLogFile,
  type ServerLogFile,
  type ServerLogFilePath,
} from './server-log-artifacts';
import type { BenchmarkType, PowerAudit, WorkerPower } from './benchmark-mapper';
import { FULL_RESPONSE_STAT_KEYS } from './full-response-interactivity';
import { redactText } from './log-redaction';
import { kvCachePoolTokensFromServerLog } from './server-log-metrics';
import { serverLogBlocksEnabled, writeTextAsBlocks } from './server-log-block-writer';
import {
  capServerLogText,
  maxServerLogFileBytes,
  type CappedServerLogText,
} from './server-log-limits';

// Keys emitted together by fullResponseMetricsFromSamples, including the
// aliases selected by preferFullResponseMetrics. Keep unrelated metrics fresh.
const fullResponseOverlayKeys = [...FULL_RESPONSE_STAT_KEYS, 'std'].flatMap((stat) =>
  ['full_response_itl', 'full_response_intvty', 'itl', 'intvty'].map((key) => `${stat}_${key}`),
);

type Sql = ReturnType<typeof postgres>;

export interface BenchmarkPersistenceInput {
  configId: number;
  benchmarkType: BenchmarkType;
  isl: number | null;
  osl: number | null;
  conc: number;
  offloadMode: string;
  image: string | null;
  recipeFingerprint: string | null;
  metrics: Record<string, number>;
  workers?: WorkerPower[];
  powerInvalidReasons?: string[];
  powerAudit?: PowerAudit;
  agentxSourceSha256?: string | null;
  agentxSubmission?: SubmissionDecision;
  datasetSlug?: string | null;
}

type BenchmarkPointIdentity = Pick<
  BenchmarkPersistenceInput,
  'configId' | 'benchmarkType' | 'isl' | 'osl' | 'conc' | 'offloadMode' | 'recipeFingerprint'
>;

export function benchmarkPointIngestKey(row: BenchmarkPointIdentity): string {
  return JSON.stringify([
    row.configId,
    row.benchmarkType,
    row.isl,
    row.osl,
    row.conc,
    row.offloadMode,
    row.recipeFingerprint,
  ]);
}

export async function bulkIngestBenchmarkRows(
  sql: Sql,
  rows: BenchmarkPersistenceInput[],
  workflowRunId: number,
  date: string,
): Promise<{
  newCount: number;
  dupCount: number;
  insertedIds: number[];
  sourceConflicts?: string[];
  linkedDataset?: string;
}> {
  if (rows.length === 0) return { newCount: 0, dupCount: 0, insertedIds: [] };

  const seen = new Map<string, BenchmarkPersistenceInput>();
  for (const r of rows) {
    seen.set(benchmarkPointIngestKey(r), r);
  }
  const deduped = [...seen.values()];

  const configIds = deduped.map((r) => r.configId);
  const benchmarkTypes = deduped.map((r) => r.benchmarkType);
  const offloadModes = deduped.map((r) => r.offloadMode);
  const isls = deduped.map((r) => r.isl);
  const osls = deduped.map((r) => r.osl);
  const concs = deduped.map((r) => r.conc);
  const images = deduped.map((r) => r.image);
  const recipeFingerprints = deduped.map((r) => r.recipeFingerprint);
  const metricsJsons = deduped.map((r) => {
    if (r.benchmarkType !== 'agentic_traces') return JSON.stringify(r.metrics);
    if (r.agentxSubmission?.submission_valid === false)
      throw new Error('Invalid AgentX submission');
    const m = { ...r.metrics };
    const tiers = [
      'server_gpu_cache_hit_rate',
      'server_cpu_cache_hit_rate',
      'server_external_cache_hit_rate',
    ];
    const invalid = tiers.some(
      (key) => m[key] !== undefined && (!Number.isFinite(m[key]) || m[key]! < 0 || m[key]! > 1),
    );
    if (
      m.server_cache_unresolved ||
      invalid ||
      (m.server_gpu_cache_hit_rate ?? 0) + (m.server_cpu_cache_hit_rate ?? 0) > 1.00001
    ) {
      for (const key of tiers) delete m[key];
      m.server_cache_unresolved = 1;
    }
    return JSON.stringify(m);
  });
  const submissions = deduped.map((r) =>
    r.agentxSubmission
      ? JSON.stringify({
          version: 1,
          aiperf_version: r.agentxSubmission.aiperf_version,
          submission_valid: r.agentxSubmission.submission_valid,
          submission_invalid_reasons: r.agentxSubmission.submission_invalid_reasons,
          source: r.agentxSubmission.source,
        })
      : null,
  );
  const workersJsons = deduped.map((r) =>
    r.workers === undefined ? null : JSON.stringify(r.workers),
  );
  const powerInvalidReasonsJsons = deduped.map((r) =>
    r.powerInvalidReasons === undefined ? null : JSON.stringify(r.powerInvalidReasons),
  );
  const powerAuditJsons = deduped.map((r) =>
    r.powerAudit === undefined ? null : JSON.stringify(r.powerAudit),
  );

  const sources = deduped.map((r) => r.agentxSourceSha256 ?? null);
  const persist = async (connection: Sql | postgres.TransactionSql) => {
    const result = await connection<({ inserted: boolean; id: number } & BenchmarkPointIdentity)[]>`
    insert into benchmark_results (
      workflow_run_id, config_id, benchmark_type, offload_mode, date,
      isl, osl, conc, image, recipe_fingerprint, metrics, workers,
      power_invalid_reasons, power_audit, agentx_source_sha256, agentx_submission
    )
    select
      ${workflowRunId},
      unnest(${configIds}::int[]),
      unnest(${benchmarkTypes}::text[]),
      unnest(${offloadModes}::text[]),
      ${date}::date,
      unnest(${isls}::int[]),
      unnest(${osls}::int[]),
      unnest(${concs}::int[]),
      unnest(${images}::text[]),
      unnest(${recipeFingerprints}::text[]),
      unnest(${metricsJsons}::text[])::jsonb,
      unnest(${workersJsons}::text[])::jsonb,
      unnest(${powerInvalidReasonsJsons}::text[])::jsonb,
      unnest(${powerAuditJsons}::text[])::jsonb,
      unnest(${sources}::text[]),
      unnest(${submissions}::text[])::jsonb
    on conflict (
      workflow_run_id, config_id, benchmark_type, isl, osl, conc, offload_mode,
      recipe_fingerprint
    )
    do update set
      -- Replace metrics with the fresh artifact values, but carry over
      -- kv_cache_pool_tokens: it is derived from the server log at
      -- insertServerLog time (not present in any artifact JSON), so a later
      -- upsert from the aggregated results_bmk artifact would silently wipe it.
      -- Preserve pre-migration source labels as well as exact trace values and withdrawals.
      metrics = (case when benchmark_results.trace_cache_metrics is null and
                        benchmark_results.metrics ? 'server_cache_hit_rate_source'
                   then (excluded.metrics - 'server_gpu_cache_hit_rate' - 'server_cpu_cache_hit_rate')
                       || jsonb_strip_nulls(jsonb_build_object(
                          'server_gpu_cache_hit_rate', benchmark_results.metrics->'server_gpu_cache_hit_rate',
                          'server_cpu_cache_hit_rate', benchmark_results.metrics->'server_cpu_cache_hit_rate',
                          'server_cache_hit_rate_source', benchmark_results.metrics->'server_cache_hit_rate_source'))
                   else excluded.metrics - array(select jsonb_object_keys(benchmark_results.trace_cache_metrics))
                 end)
      || coalesce(jsonb_strip_nulls(benchmark_results.trace_cache_metrics), '{}'::jsonb)
      || jsonb_strip_nulls(
        jsonb_build_object('kv_cache_pool_tokens', benchmark_results.metrics->'kv_cache_pool_tokens')
      ) || case
        -- The source guard below checks the same fingerprint. Linked traces
        -- skip their metric writers. Keep their values in this update, even
        -- while a missing link awaits repair by the normal linker.
        when excluded.benchmark_type = 'agentic_traces'
        then coalesce((
          select jsonb_object_agg(k, v) from jsonb_each(benchmark_results.metrics) as metric(k, v)
          where (benchmark_results.metrics ? 'median_full_response_itl'
                 and k = any(${fullResponseOverlayKeys}::text[]))
        ), '{}'::jsonb)
        else '{}'::jsonb
      end,
      image = excluded.image,
      workers = excluded.workers,
      -- Like workers, the fresh artifact is authoritative for provenance: a
      -- re-ingest from an artifact without the fields deliberately nulls them.
      power_invalid_reasons = excluded.power_invalid_reasons,
      -- Except AgentX provenance, which no result row carries: it is derived
      -- from the telemetry bundle and attached to the per-job sibling before
      -- insert, so an aggregate copy or a re-ingest without it must not clear it.
      -- A row that does carry one (a future producer) still wins.
      power_audit = case
        when excluded.benchmark_type = 'agentic_traces'
          then coalesce(excluded.power_audit, benchmark_results.power_audit)
        else excluded.power_audit
      end
    -- Compare under the conflict row lock. Never return IDs for refused
    -- sources: asynchronous linkers use the IDs returned by this statement.
    where excluded.benchmark_type <> 'agentic_traces'
       or (excluded.agentx_source_sha256 ~ '^[a-f0-9]{64}$'
           and benchmark_results.agentx_source_sha256 = excluded.agentx_source_sha256)
    returning (xmax = 0) as inserted, id, config_id as "configId",
      benchmark_type as "benchmarkType", isl, osl, conc, offload_mode as "offloadMode",
      recipe_fingerprint as "recipeFingerprint"
  `;

    const newCount = result.filter((r) => r.inserted).length;
    const accepted = new Set(result.map(benchmarkPointIngestKey));
    const linked = new Set(
      deduped.flatMap((r) =>
        r.datasetSlug && accepted.has(benchmarkPointIngestKey(r)) ? [r.datasetSlug] : [],
      ),
    );
    if (linked.size > 1) throw new Error('Conflicting dataset provenance in accepted rows');
    const [slug] = linked;
    if (slug) {
      await connection`insert into run_datasets (workflow_run_id,dataset_slug)
      values (${workflowRunId},${slug}) on conflict (workflow_run_id) do nothing`;
      const [existing] = await connection`select dataset_slug from run_datasets
      where workflow_run_id = ${workflowRunId} for update`;
      if (existing?.dataset_slug !== slug)
        throw new Error(`Conflicting dataset provenance for workflow run ${workflowRunId}`);
    }
    const sourceConflicts = [...seen.keys()].filter((key) => !accepted.has(key));
    return {
      ...(slug ? { linkedDataset: slug } : {}),
      ...(sourceConflicts.length > 0 ? { sourceConflicts } : {}),
      newCount,
      dupCount: result.length - newCount,
      insertedIds: result.map((r) => r.id),
    };
  };
  const result = await (deduped.some((r) => r.datasetSlug) ? sql.begin(persist) : persist(sql));
  return result;
}

interface DeferredServerLogFile {
  fileName: string;
  /** Text capped to `maxBytes`; path-backed files never load more than that. */
  readCapped: (maxBytes: number) => CappedServerLogText;
}

function primaryDeferredServerLogFile(
  files: readonly DeferredServerLogFile[],
): DeferredServerLogFile | null {
  return (
    files.find((file) => path.posix.basename(file.fileName).toLowerCase() === 'server.log') ??
    files.find((file) => isLogFileName(file.fileName)) ??
    null
  );
}

async function insertDeferredServerLogFiles(
  sql: Sql,
  benchmarkResultIds: number[],
  files: readonly DeferredServerLogFile[],
): Promise<void> {
  if (benchmarkResultIds.length === 0 || files.length === 0) return;

  const deduped = [...new Map(files.map((file) => [file.fileName, file])).values()];
  const primary = primaryDeferredServerLogFile(deduped);
  if (!primary) return;
  const additional = deduped.filter((file) => file.fileName !== primary.fileName);
  const maxBytes = maxServerLogFileBytes();
  const readStored = (file: DeferredServerLogFile): string => {
    const capped = file.readCapped(maxBytes);
    if (capped.truncated) {
      console.warn(
        `    [WARN] server_logs ${file.fileName}: truncated ${capped.originalBytes} bytes to ` +
          `${capped.storedBytes} (limit ${maxBytes}); full file stays in the artifact`,
      );
    }
    return redactText(capped.text);
  };
  const primaryText = readStored(primary);
  const serverLog =
    primary.fileName.toLowerCase().endsWith('/server.log') ||
    primary.fileName.toLowerCase() === 'server.log'
      ? primaryText
      : null;
  const kvCachePoolTokens = serverLog ? kvCachePoolTokensFromServerLog(serverLog) : null;

  await sql.begin(async (tx) => {
    const rows = await tx<{ id: number; server_log_id: number | null }[]>`
      select id, server_log_id from benchmark_results
      where id = any(${benchmarkResultIds}::bigint[])
      for update
    `;
    const unlinked = rows.filter((row) => row.server_log_id === null);
    const bundleIds = new Set(
      rows.flatMap((row) => (row.server_log_id === null ? [] : [Number(row.server_log_id)])),
    );

    if (unlinked.length > 0) {
      const [{ id: logId }] = await tx<{ id: number }[]>`
        insert into server_logs (server_log, file_name, files_complete)
        values (${primaryText}, ${primary.fileName}, true)
        returning id
      `;
      bundleIds.add(Number(logId));
      await tx`
        update benchmark_results
        set server_log_id = ${logId}
        where id = any(${unlinked.map((row) => row.id)}::bigint[])
      `;
      if (serverLogBlocksEnabled())
        await writeTextAsBlocks(tx, logId, primary.fileName, primaryText);
    }

    for (const logId of bundleIds) {
      await tx`
        update server_logs
        set file_name = case
              when file_name = 'server.log' then ${primary.fileName}
              else file_name
            end,
            files_complete = true
        where id = ${logId}
      `;
      const stored = await tx<{ file_name: string }[]>`
        select file_name from server_log_files where server_log_id = ${logId}
      `;
      const storedNames = new Set(stored.map((row) => row.file_name));
      for (const file of additional) {
        if (storedNames.has(file.fileName)) continue;
        const logText = readStored(file);
        const inserted = await tx`
          insert into server_log_files (server_log_id, file_name, log_text)
          values (${logId}, ${file.fileName}, ${logText})
          on conflict (server_log_id, file_name) do nothing
          returning 1
        `;
        if (inserted.length > 0 && serverLogBlocksEnabled())
          await writeTextAsBlocks(tx, logId, file.fileName, logText);
      }
    }

    if (kvCachePoolTokens !== null) {
      await tx`
        update benchmark_results
        set metrics = jsonb_set(
          metrics,
          '{kv_cache_pool_tokens}',
          to_jsonb(${kvCachePoolTokens}::bigint)
        )
        where id = any(${rows.map((row) => row.id)}::bigint[])
      `;
    }
  });
}

export async function insertServerLogFiles(
  sql: Sql,
  benchmarkResultIds: number[],
  files: readonly ServerLogFile[],
): Promise<void> {
  await insertDeferredServerLogFiles(
    sql,
    benchmarkResultIds,
    files.map((file) => ({
      fileName: file.fileName,
      readCapped: (maxBytes) => capServerLogText(file.logText, maxBytes),
    })),
  );
}

export async function insertServerLogFilePaths(
  sql: Sql,
  benchmarkResultIds: number[],
  files: readonly ServerLogFilePath[],
): Promise<void> {
  await insertDeferredServerLogFiles(
    sql,
    benchmarkResultIds,
    files.map((file) => ({
      fileName: file.fileName,
      readCapped: (maxBytes) => readCappedServerLogFile(file.path, maxBytes),
    })),
  );
}

export async function insertServerLog(
  sql: Sql,
  benchmarkResultIds: number[],
  serverLog: string,
): Promise<void> {
  await insertServerLogFiles(sql, benchmarkResultIds, [
    { fileName: 'server.log', logText: serverLog },
  ]);
}

export async function bulkIngestRunStats(
  sql: Sql,
  rows: { hardware: string; nSuccess: number; total: number }[],
  workflowRunId: number,
  date: string,
): Promise<{ newCount: number; dupCount: number }> {
  if (rows.length === 0) return { newCount: 0, dupCount: 0 };

  const seen = new Map<string, { hardware: string; nSuccess: number; total: number }>();
  for (const r of rows) seen.set(r.hardware, r);
  const deduped = [...seen.values()];

  const result = await sql<{ inserted: boolean }[]>`
    insert into run_stats (workflow_run_id, date, hardware, n_success, total)
    select
      ${workflowRunId},
      ${date}::date,
      unnest(${deduped.map((r) => r.hardware)}::text[]),
      unnest(${deduped.map((r) => r.nSuccess)}::int[]),
      unnest(${deduped.map((r) => r.total)}::int[])
    on conflict (workflow_run_id, hardware)
    do update set n_success = excluded.n_success, total = excluded.total
    returning (xmax = 0) as inserted
  `;

  const newCount = result.filter((r) => r.inserted).length;
  return { newCount, dupCount: deduped.length - newCount };
}

export async function bulkUpsertAvailability(
  sql: Sql,
  rows: {
    model: string;
    isl: number | null;
    osl: number | null;
    precision: string;
    hardware: string;
    framework: string;
    specMethod: string;
    disagg: boolean;
    benchmarkType: string;
  }[],
  date: string,
): Promise<void> {
  if (rows.length === 0) return;

  const seen = new Set<string>();
  const unique: typeof rows = [];
  for (const r of rows) {
    const key = `${r.model}|${r.isl ?? ''}|${r.osl ?? ''}|${r.precision}|${r.hardware}|${r.framework}|${r.specMethod}|${r.disagg}|${r.benchmarkType}|${date}`;
    if (!seen.has(key)) {
      seen.add(key);
      unique.push(r);
    }
  }

  await sql`
    insert into availability (model, isl, osl, precision, hardware, framework, spec_method, disagg, benchmark_type, date)
    select
      unnest(${unique.map((r) => r.model)}::text[]),
      unnest(${unique.map((r) => r.isl)}::int[]),
      unnest(${unique.map((r) => r.osl)}::int[]),
      unnest(${unique.map((r) => r.precision)}::text[]),
      unnest(${unique.map((r) => r.hardware)}::text[]),
      unnest(${unique.map((r) => r.framework)}::text[]),
      unnest(${unique.map((r) => r.specMethod)}::text[]),
      unnest(${unique.map((r) => r.disagg)}::bool[]),
      unnest(${unique.map((r) => r.benchmarkType)}::text[]),
      ${date}::date
    on conflict do nothing
  `;
}
