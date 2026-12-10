import { createHash } from 'node:crypto';
import { createReadStream } from 'node:fs';
import path from 'node:path';

import type { ServerLogFilePath } from './server-log-artifacts';
import type { TraceReplayArtifactPaths } from './trace-artifact-discovery';

const digest = (v: unknown) => createHash('sha256').update(JSON.stringify(v)).digest('hex');

// Inputs are the actual files selected for the later linkers. Private prepared
// artifact directories must remain immutable for the duration of ingestion.
export async function bindAgentxSource(
  root: string,
  aggregate: { path: string; sha256: string },
  trace: TraceReplayArtifactPaths | undefined,
  logs: readonly ServerLogFilePath[],
) {
  const describe = async (file: string | null | undefined) => {
    if (!file) return null;
    const hash = createHash('sha256');
    for await (const bytes of createReadStream(file, { highWaterMark: 1024 * 1024 }))
      hash.update(bytes);
    return [path.relative(root, file).split(path.sep).join('/'), hash.digest('hex')];
  };
  const logDigests = [];
  for (const log of logs) logDigests.push([log.fileName, await describe(log.path)]);
  const bundle = digest([
    'agentx-source-v1',
    aggregate.path,
    aggregate.sha256,
    await describe(trace?.profileJsonl),
    await describe(trace?.serverMetricsCsv),
    await describe(trace?.serverMetricsJson),
    logDigests,
  ]);
  return async (objectIndex: number, summary: string | null) =>
    digest([bundle, objectIndex, await describe(summary ? path.join(root, summary) : null)]);
}
