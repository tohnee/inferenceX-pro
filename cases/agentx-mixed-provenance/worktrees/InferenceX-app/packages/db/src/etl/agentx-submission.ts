import fs from 'node:fs';
import path from 'node:path';

export interface SubmissionDecision {
  submission_valid: boolean | null;
  submission_invalid_reasons: string[];
  source: 'aggregate' | 'raw' | 'both' | 'unknown';
  raw_summary: string | null;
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
  const raw = object(object(summary?.data).metadata);
  const aggregated = typeof row.submission_valid === 'boolean' ? row.submission_valid : null;
  const original = typeof raw.submission_valid === 'boolean' ? raw.submission_valid : null;
  const reasons = [row.submission_invalid_reasons, raw.submission_invalid_reasons].flatMap(
    (value) =>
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

// A summary belongs to one point in one upload. Never match by model, by
// flattened retry identity, or by concurrency across suffixes.
export function siblingSummary(
  root: string,
  suffix: string,
  conc: number,
  singleRow: boolean,
): SubmissionSummary | null {
  const base = 'agentic_' + suffix;

  for (const scope of ['conc_' + conc, '']) {
    for (const subdir of ['aiperf_artifacts', 'trace_replay', '']) {
      const member = path.posix.join(base, scope, subdir, 'profile_export_aiperf.json');
      const filename = path.join(root, member);
      if (!fs.existsSync(filename)) continue;
      // Fail preparation on corrupt JSON instead of passing it as a missing flag.
      const data: unknown = JSON.parse(fs.readFileSync(filename, 'utf8'));
      const declared = phaseConcurrencies(data);
      if (declared.some((value) => value !== conc)) continue;
      if (!scope && !singleRow && !declared.length) continue;
      return { data, path: member };
    }
  }
  return null;
}
