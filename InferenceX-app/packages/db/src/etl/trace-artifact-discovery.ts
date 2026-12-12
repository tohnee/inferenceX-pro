import { execFileSync } from 'node:child_process';
import fs from 'node:fs';
import path from 'node:path';

import { profileDirectory } from './agentx-submission';

export interface TraceReplayArtifactPaths {
  profileJsonl: string | null;
  serverMetricsCsv: string | null;
  serverMetricsJson: string | null;
}

const AGENTIC_PREFIX = /^agentic_/u;
const MULTINODE_PREFIX = /^multinode_server_logs_/u;
const CONC_DIR_PATTERN = /^conc_(?<conc>\d+)$/u;
const SUFFIX_CONC_PATTERN = /(?:^|_)conc(?<conc>\d+)(?:_|$)/u;

function traceFilesIn(dir: string): TraceReplayArtifactPaths | null {
  const traceDir = profileDirectory(dir);
  if (!traceDir) return null;
  const member = (name: string) => {
    const candidate = path.join(traceDir, name);
    return fs.existsSync(candidate) ? candidate : null;
  };
  const profileJsonl = member('profile_export.jsonl');
  const serverMetricsCsv = member('server_metrics_export.csv');
  const serverMetricsJson = member('server_metrics_export.json');
  if (!profileJsonl && !serverMetricsCsv && !serverMetricsJson) return null;
  return { profileJsonl, serverMetricsCsv, serverMetricsJson };
}

function extractMultinodeArchive(artifactDir: string): string | null {
  const archivePath = path.join(artifactDir, 'multinode_server_logs.tar.gz');
  const extractedDir = path.join(artifactDir, 'multinode_server_logs');

  if (!fs.existsSync(extractedDir) && fs.existsSync(archivePath)) {
    fs.mkdirSync(extractedDir, { recursive: true });
    execFileSync('tar', ['-xzf', archivePath, '-C', extractedDir], { stdio: 'ignore' });
  }

  return fs.existsSync(extractedDir) ? extractedDir : null;
}

export function discoverTraceReplayArtifacts(
  artifactsDir: string,
): Map<string, TraceReplayArtifactPaths> {
  const discovered = new Map<string, TraceReplayArtifactPaths>();
  if (!fs.existsSync(artifactsDir)) return discovered;

  const entries = fs.readdirSync(artifactsDir);

  for (const entry of entries) {
    if (!entry.startsWith('agentic_')) continue;
    const artifactDir = path.join(artifactsDir, entry);
    if (!fs.statSync(artifactDir).isDirectory()) continue;
    const suffix = entry.replace(AGENTIC_PREFIX, '');
    const trace = traceFilesIn(artifactDir);
    if (trace) discovered.set(suffix, trace);

    for (const concEntry of fs.readdirSync(artifactDir)) {
      const match = concEntry.match(CONC_DIR_PATTERN);
      if (!match?.groups?.conc) continue;
      const concTrace = traceFilesIn(path.join(artifactDir, concEntry));
      if (concTrace) discovered.set(`${suffix}|${match.groups.conc}`, concTrace);
    }
  }

  for (const entry of entries) {
    if (!entry.startsWith('multinode_server_logs_')) continue;
    const suffix = entry.replace(MULTINODE_PREFIX, '');
    const suffixConc = suffix.match(SUFFIX_CONC_PATTERN)?.groups?.conc;
    const direct =
      (suffixConc ? discovered.get(`${suffix}|${suffixConc}`) : undefined) ??
      discovered.get(suffix);
    if (suffixConc && direct?.profileJsonl && direct.serverMetricsCsv && direct.serverMetricsJson) {
      continue;
    }

    const artifactDir = path.join(artifactsDir, entry);
    if (!fs.statSync(artifactDir).isDirectory()) continue;
    const extractedDir = extractMultinodeArchive(artifactDir);
    if (!extractedDir) continue;

    const agenticDir = path.join(extractedDir, 'agentic');
    if (!fs.existsSync(agenticDir) || !fs.statSync(agenticDir).isDirectory()) continue;

    for (const concEntry of fs.readdirSync(agenticDir)) {
      const match = concEntry.match(CONC_DIR_PATTERN);
      if (!match?.groups?.conc) continue;
      const trace = traceFilesIn(path.join(agenticDir, concEntry));
      if (trace) discovered.set(`${suffix}|${match.groups.conc}`, trace);
    }
  }

  return discovered;
}
