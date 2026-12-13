import { createHash } from 'node:crypto';
import fs from 'node:fs';
import path from 'node:path';

import { resolveSubmission, siblingSummary, type SubmissionDecision } from './agentx-submission.js';
import { configCacheKey } from './config-cache.js';
import {
  isAgenticRow,
  mapBenchmarkRow,
  requiredPowerFailure,
  type BenchmarkParams,
} from './benchmark-mapper.js';
import { createSkipTracker, type SkipTracker } from './skip-tracker.js';

export function benchmarkPointKey(row: BenchmarkParams): string {
  return JSON.stringify([
    configCacheKey(row.config),
    row.benchmarkType,
    row.isl,
    row.osl,
    row.conc,
    row.offloadMode,
    row.recipeFingerprint,
  ]);
}

export const ROW_SELECTION = 'agentx-retry-selection.json';

export function isBenchmarkArtifactDir(name: string): boolean {
  return name.startsWith('bmk_') || name.startsWith('results_');
}

export function sha256Hex(data: Buffer | string): string {
  return createHash('sha256').update(data).digest('hex');
}

export interface BenchmarkArtifactRow {
  raw: Record<string, unknown>;
  mapped: BenchmarkParams | null;
  failed: boolean;
  /** Why ingest must not publish this mapped point; it still identifies the point for retry copies. */
  withheld: string | null;
  identity?: BenchmarkParams;
  excluded?: 'submission_invalid' | 'superseded' | 'covered_by_per_job';
  submission?: SubmissionDecision;
}

export interface BenchmarkArtifactFile {
  path: string;
  sha256: string;
  bytes: number;
  rows: BenchmarkArtifactRow[];
  nonObjectRows: number;
  unreadable?: string;
}

function exclude(row: BenchmarkArtifactRow, reason: NonNullable<BenchmarkArtifactRow['excluded']>) {
  row.identity = row.mapped ?? undefined;
  row.mapped = null;
  row.excluded = reason;
  row.failed = true;
}

function applySubmissionDecisions(
  root: string,
  files: BenchmarkArtifactFile[],
  runId: string | number | null,
) {
  const selectionPath = path.join(root, ROW_SELECTION);
  const superseded = new Map<string, string[]>(
    fs.existsSync(selectionPath) ? JSON.parse(fs.readFileSync(selectionPath, 'utf8')) : [],
  );
  const counts = new Map<string, number>();
  const blocked = new Set<string>();
  for (const file of files) {
    const dir = path.posix.dirname(file.path);
    counts.set(dir, (counts.get(dir) ?? 0) + file.rows.length);
    for (const row of file.rows) {
      const key = `${dir}/${Number(row.raw.users ?? row.raw.conc)}`;
      counts.set(key, (counts.get(key) ?? 0) + 1);
    }
  }
  for (const file of files) {
    const dir = path.posix.dirname(file.path);
    const perJob = dir.startsWith('bmk_');
    const suffix = dir.replace(/^bmk_(?:agentic_)?/u, '');
    for (const row of file.rows) {
      if (!isAgenticRow(row.raw) && !dir.startsWith('bmk_agentic_')) continue;
      const conc = Number(row.raw.users ?? row.raw.conc);
      const summary =
        perJob && Number.isSafeInteger(conc) && conc > 0 && counts.get(`${dir}/${conc}`) === 1
          ? siblingSummary(root, suffix, conc, counts.get(dir) === 1)
          : null;
      row.submission = resolveSubmission(row.raw, summary);
      const key = row.mapped && benchmarkPointKey(row.mapped);
      if (row.submission.submission_valid === false) {
        exclude(row, 'submission_invalid');
        // Reconstruct a tombstone key only. This never restores row.mapped.
        if (!row.identity)
          row.identity =
            mapBenchmarkRow(
              {
                ...row.raw,
                submission_valid: undefined,
                benchmark_outcome: undefined,
                num_requests_successful: undefined,
              },
              createSkipTracker(),
              undefined,
              runId,
            ) ?? undefined;
        if (perJob && row.identity) blocked.add(benchmarkPointKey(row.identity));
      } else if (key && perJob && superseded.get(suffix)?.includes(key)) {
        exclude(row, 'superseded');
      } else if (key && !perJob && blocked.has(key)) {
        // Files are sorted, so every bmk_* is visited before any results_*.
        exclude(row, 'covered_by_per_job');
      }
    }
  }
}

export function readBenchmarkArtifacts(
  root: string,
  options: { runId: number | string | null; tracker: SkipTracker },
): BenchmarkArtifactFile[] {
  const files: BenchmarkArtifactFile[] = [];
  if (!fs.existsSync(root)) return files;
  for (const dir of fs.readdirSync(root).toSorted()) {
    if (!isBenchmarkArtifactDir(dir) || !fs.statSync(path.join(root, dir)).isDirectory()) continue;
    for (const name of fs.readdirSync(path.join(root, dir)).toSorted()) {
      if (!name.endsWith('.json')) continue;
      const contents = fs.readFileSync(path.join(root, dir, name));
      const file: BenchmarkArtifactFile = {
        path: path.posix.join(dir, name),
        sha256: sha256Hex(contents),
        bytes: contents.length,
        rows: [],
        nonObjectRows: 0,
      };
      files.push(file);
      let data: unknown;
      try {
        data = JSON.parse(contents.toString('utf8'));
      } catch (error) {
        file.unreadable = error instanceof Error ? error.message : String(error);
        continue;
      }
      for (const value of Array.isArray(data) ? data : [data]) {
        if (!value || typeof value !== 'object' || Array.isArray(value)) {
          file.nonObjectRows++;
          continue;
        }
        const raw = value as Record<string, unknown>;
        const failedBefore = options.tracker.skips.failedRun;
        const mapped = mapBenchmarkRow(raw, options.tracker, undefined, options.runId);
        file.rows.push({
          raw,
          mapped,
          failed: options.tracker.skips.failedRun !== failedBefore,
          withheld: mapped && requiredPowerFailure(raw, mapped),
        });
      }
    }
  }
  applySubmissionDecisions(root, files, options.runId);
  return files;
}
