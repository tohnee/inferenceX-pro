import type { BenchmarkParams } from './benchmark-mapper.js';
import fs from 'node:fs';
import path from 'node:path';

import {
  benchmarkPointKey,
  ROW_SELECTION,
  readBenchmarkArtifacts,
  type BenchmarkArtifactFile,
} from './benchmark-artifacts.js';
import { createSkipTracker } from './skip-tracker.js';

const JOB_ARTIFACT_PREFIXES = [
  'multinode_server_logs_',
  'bmk_agentic_',
  'power_audit_',
  'gpu_metrics_',
  'server_logs_',
  'agentic_',
  'bmk_',
] as const;

const BENCHMARK_PREFIXES = ['bmk_agentic_', 'bmk_'] as const;

export interface RetryArtifactMeta {
  id?: number;
  name: string;
  created_at: string;
}

export interface SupersededCopy {
  suffix: string;
  keptSuffix: string;
  removed: string[];
}

export interface RetryCopySelection {
  superseded: SupersededCopy[];
  unordered: string[];
}

export { benchmarkPointKey } from './benchmark-artifacts.js';

export function perJobPointKeys(files: readonly BenchmarkArtifactFile[]): Set<string> {
  const keys = new Set<string>();
  for (const file of files) {
    if (!file.path.startsWith('bmk_')) continue;
    for (const { mapped, identity } of file.rows) {
      const point = mapped ?? identity;
      if (point) keys.add(benchmarkPointKey(point));
    }
  }
  return keys;
}

/**
 * Drops each row whose point a newer copy withheld, so a withheld retry supersedes the older copies
 * of its point, as `dropSupersededJobCopies` makes it do in CI ingest. `copies` is oldest first.
 */
export function dropPointsWithheldLater(
  copies: { rows: BenchmarkParams[]; withheld: readonly BenchmarkParams[] }[],
): void {
  const withheldLater = new Set<string>();
  for (const copy of copies.toReversed()) {
    copy.rows = copy.rows.filter((row) => !withheldLater.has(benchmarkPointKey(row)));
    for (const row of copy.withheld) withheldLater.add(benchmarkPointKey(row));
  }
}

function benchmarkSuffix(dir: string): string | null {
  const prefix = BENCHMARK_PREFIXES.find((candidate) => dir.startsWith(candidate));
  return prefix ? dir.slice(prefix.length) : null;
}

function jobSuffix(dir: string): string | null {
  const prefix = JOB_ARTIFACT_PREFIXES.find((candidate) => dir.startsWith(candidate));
  return prefix ? dir.slice(prefix.length) : null;
}

interface CopyOrder extends RetryArtifactMeta {
  runAttempt?: number;
}

function newer(a: CopyOrder, b: CopyOrder): boolean {
  if (a.runAttempt !== undefined && b.runAttempt !== undefined && a.runAttempt !== b.runAttempt)
    return a.runAttempt > b.runAttempt;
  const at = Date.parse(a.created_at);
  const bt = Date.parse(b.created_at);
  return at === bt ? (a.id ?? 0) > (b.id ?? 0) : at > bt;
}

export function dropSupersededJobCopies(
  root: string,
  artifacts: Iterable<RetryArtifactMeta>,
  runId: number | string | null = null,
): RetryCopySelection {
  const metaByName = new Map<string, RetryArtifactMeta>();
  for (const artifact of artifacts) metaByName.set(artifact.name, artifact);

  const selectionPath = path.join(root, ROW_SELECTION);
  fs.rmSync(selectionPath, { force: true });
  const invalidPoints = new Set<string>();
  const invalidSuffixes = new Set<string>();
  const pointsBySuffix = new Map<string, Set<string>>();
  const metaBySuffix = new Map<string, CopyOrder>();
  for (const file of readBenchmarkArtifacts(root, { runId, tracker: createSkipTracker() })) {
    const dir = file.path.split('/')[0]!;
    const suffix = benchmarkSuffix(dir);
    if (suffix === null) continue;
    const meta = metaByName.get(dir);
    const attempts = file.rows
      .filter(({ excluded }) => excluded !== 'submission_invalid')
      .map(({ raw }) => raw.run_attempt);
    const runAttempt =
      attempts.length > 0 && attempts.every((value) => Number.isInteger(value))
        ? Math.max(...(attempts as number[]))
        : undefined;
    if (meta) metaBySuffix.set(suffix, { ...meta, runAttempt });
    const points = pointsBySuffix.get(suffix) ?? new Set<string>();
    for (const row of file.rows) {
      if (row.excluded === 'submission_invalid') {
        invalidSuffixes.add(suffix);
        if (row.identity) invalidPoints.add(benchmarkPointKey(row.identity));
      }
      if (row.mapped) points.add(benchmarkPointKey(row.mapped));
    }
    pointsBySuffix.set(suffix, points);
  }

  const suffixesByPoint = new Map<string, string[]>();
  for (const [suffix, points] of pointsBySuffix) {
    for (const point of points) {
      const suffixes = suffixesByPoint.get(point) ?? [];
      suffixes.push(suffix);
      suffixesByPoint.set(point, suffixes);
    }
  }

  const winnerByPoint = new Map<string, string>();
  const unordered: string[] = [];
  for (const [point, suffixes] of suffixesByPoint) {
    if (suffixes.length === 1) {
      winnerByPoint.set(point, suffixes[0]!);
      continue;
    }
    if (suffixes.some((suffix) => !metaBySuffix.has(suffix))) {
      unordered.push(point);
      continue;
    }
    let winner = suffixes[0]!;
    for (const suffix of suffixes.slice(1)) {
      if (newer(metaBySuffix.get(suffix)!, metaBySuffix.get(winner)!)) winner = suffix;
    }
    winnerByPoint.set(point, winner);
  }

  const partial: [string, string[]][] = [];
  const dropped = new Map<string, string>();
  for (const [suffix, points] of pointsBySuffix) {
    const winners = [...points]
      .map((point) => winnerByPoint.get(point))
      .filter((winner) => winner !== undefined);
    const lost = winners.filter((winner) => winner !== suffix);
    if (lost.length === 0) continue;
    // Keep invalid rows for the receipt and to reserve their per-job slots.
    // For a mixed sweep, exclude only the losing points, preserving file hashes.
    if (
      invalidSuffixes.has(suffix) ||
      (lost.length !== points.size && [...points].some((point) => invalidPoints.has(point)))
    ) {
      partial.push([
        suffix,
        [...points].filter((p) => winnerByPoint.has(p) && winnerByPoint.get(p) !== suffix),
      ]);
      continue;
    }
    if (lost.length !== points.size) {
      throw new Error(
        `Retry copy ${suffix} lost only some of its points to newer copies; ` +
          'cannot choose one attempt for the whole file',
      );
    }
    dropped.set(suffix, lost[0]!);
  }
  if (partial.length > 0) fs.writeFileSync(selectionPath, JSON.stringify(partial));
  if (dropped.size === 0) return { superseded: [], unordered };

  const removedBySuffix = new Map<string, string[]>();
  for (const dir of fs.readdirSync(root).toSorted()) {
    const suffix = jobSuffix(dir);
    if (suffix === null || !dropped.has(suffix)) continue;
    fs.rmSync(path.join(root, dir), { recursive: true, force: true });
    const removed = removedBySuffix.get(suffix) ?? [];
    removed.push(dir);
    removedBySuffix.set(suffix, removed);
  }

  const superseded = [...dropped]
    .map(([suffix, keptSuffix]) => ({
      suffix,
      keptSuffix,
      removed: removedBySuffix.get(suffix) ?? [],
    }))
    .toSorted((a, b) => a.suffix.localeCompare(b.suffix));
  return { superseded, unordered };
}

export function describeRetryCopySelection(selection: RetryCopySelection): string[] {
  const lines = selection.superseded.map(
    (copy) =>
      `  Superseded retry copy ${copy.suffix} by newer ${copy.keptSuffix}` +
      ` (removed ${copy.removed.length} artifact(s))`,
  );
  if (selection.unordered.length > 0) {
    lines.push(
      `  WARNING: ${selection.unordered.length} point(s) have several copies without artifact` +
        ' metadata; kept every copy',
    );
  }
  return lines;
}
