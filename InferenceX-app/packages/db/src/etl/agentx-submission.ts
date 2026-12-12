import fs from 'node:fs';
import { createHash } from 'node:crypto';
import path from 'node:path';

export interface SubmissionDecision {
  submission_valid: boolean | null;
  submission_invalid_reasons: string[];
  source: 'aggregate' | 'raw' | 'both' | 'unknown';
  raw_summary: string | null;
  aiperf_version?: string;
}

export interface SubmissionSummary {
  path: string;
  data: unknown;
}

function object(data: unknown): Record<string, unknown> {
  return data && typeof data === 'object' && !Array.isArray(data)
    ? (data as Record<string, unknown>)
    : {};
}

export function resolveSubmission(
  row: Record<string, unknown>,
  summary?: SubmissionSummary | null,
): SubmissionDecision {
  const summaryData = object(summary?.data);
  if (summaryData.benchmark_id && row.benchmark_id && summaryData.benchmark_id !== row.benchmark_id)
    throw new Error(`AgentX benchmark_id mismatch: ${summary?.path}`);
  const raw = object(summaryData.metadata);
  const version = summaryData.aiperf_version ?? row.aiperf_version;
  if (
    typeof summaryData.aiperf_version === 'string' &&
    typeof row.aiperf_version === 'string' &&
    summaryData.aiperf_version !== row.aiperf_version
  )
    throw new Error(`AgentX AIPerf version mismatch: ${summary?.path}`);
  const aggregated = typeof row.submission_valid === 'boolean' ? row.submission_valid : null;
  const verdicts = [raw.submission_valid, summaryData.submission_valid].filter(
    (value): value is boolean => typeof value === 'boolean',
  );
  const original = verdicts.length > 0 ? verdicts.every(Boolean) : null;
  const reasons = [
    row.submission_invalid_reasons,
    raw.submission_invalid_reasons,
    summaryData.submission_invalid_reasons,
  ].flatMap((value) =>
    Array.isArray(value) ? value.filter((s): s is string => typeof s === 'string') : [],
  );
  return {
    submission_valid: aggregated === false || original === false ? false : (aggregated ?? original),
    submission_invalid_reasons: [...new Set(reasons)],
    source:
      aggregated === null
        ? original === null
          ? 'unknown'
          : 'raw'
        : original === null
          ? 'aggregate'
          : 'both',
    raw_summary: summary?.path ?? null,
    ...(typeof version === 'string' && version.length > 0 ? { aiperf_version: version } : {}),
  };
}

function phaseConcurrencies(data: unknown): number[] {
  const phases = object(object(data).input_config).phases;
  if (!Array.isArray(phases)) return [];
  return [
    ...new Set(
      phases
        .map((p) => Number(object(p).concurrency))
        .filter((c) => Number.isSafeInteger(c) && c > 0),
    ),
  ];
}

export function summaryConcurrency(data: unknown): number | null {
  const concs = phaseConcurrencies(data);
  return concs.length === 1 ? concs[0]! : null;
}

function memberHash(filename: string) {
  if (!fs.existsSync(filename)) return null;
  const hash = createHash('sha256');
  const fd = fs.openSync(filename, 'r');
  const data = Buffer.allocUnsafe(64 * 1024);
  try {
    for (;;) {
      const n = fs.readSync(fd, data);
      if (!n) break;
      hash.update(data.subarray(0, n));
    }
    return hash.digest('hex');
  } finally {
    fs.closeSync(fd);
  }
}

// Select a single physical attempt for the summary, JSONL and both server exports.
// A leftover single file in another attempt is enough to make the bundle ambiguous.
export function profileDirectory(dir: string): string | null {
  const candidates = [dir];
  for (const subdir of ['aiperf_artifacts', 'trace_replay']) {
    const base = path.join(dir, subdir);
    if (!fs.existsSync(base) || !fs.statSync(base).isDirectory()) continue;
    candidates.push(base);
    for (const child of fs.readdirSync(base, { withFileTypes: true })) {
      if (!child.isDirectory()) continue;
      const folder = path.join(base, child.name);
      if (child.name === 'profile_runs') {
        for (const run of fs.readdirSync(folder))
          if (run.startsWith('run_')) candidates.push(path.join(folder, run));
      } else candidates.push(folder);
    }
  }
  const members = [
    'profile_export.jsonl',
    'profile_export_aiperf.json',
    'server_metrics_export.csv',
    'server_metrics_export.json',
  ];
  const attempts = candidates.filter((folder) =>
    members.some((name) => fs.existsSync(path.join(folder, name))),
  );
  if (attempts.length > 1) {
    // The upload tool can mirror the direct export at trace_replay/.
    const duplicate =
      attempts.length === 2 &&
      attempts[0] === path.join(dir, 'aiperf_artifacts') &&
      attempts[1] === path.join(dir, 'trace_replay') &&
      members.every(
        (name) =>
          memberHash(path.join(attempts[0]!, name)) === memberHash(path.join(attempts[1]!, name)),
      );
    if (!duplicate) throw new Error(`Ambiguous AgentX profile directories: ${attempts.join(', ')}`);
  }
  return attempts[0] ?? null;
}

// A summary belongs to one point in one upload. Never match by model, by
// flattened retry identity, or by concurrency across suffixes.
export function siblingSummary(
  root: string,
  suffix: string,
  conc: number,
  singleRow: boolean,
): SubmissionSummary | null {
  const base = `agentic_${suffix}`;

  for (const scope of [`conc_${conc}`, '']) {
    const dir = profileDirectory(path.join(root, base, scope));
    if (!dir) continue;
    const filename = path.join(dir, 'profile_export_aiperf.json');
    if (!fs.existsSync(filename)) return null;
    const data: unknown = JSON.parse(fs.readFileSync(filename, 'utf8'));
    const declared = phaseConcurrencies(data);
    if (declared.some((value) => value !== conc)) return null;
    if (!scope && !singleRow && declared.length === 0) return null;
    return { data, path: path.relative(root, filename).split(path.sep).join('/') };
  }
  return null;
}
