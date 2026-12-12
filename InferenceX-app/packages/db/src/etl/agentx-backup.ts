import { createHash } from 'node:crypto';
import { createReadStream } from 'node:fs';
import path from 'node:path';
import AdmZip from 'adm-zip';

import { resolveSubmission, summaryConcurrency, type SubmissionSummary } from './agentx-submission';
import { datasetSlugFromBenchmarkRow } from './dataset-provenance';

const artifactName = (filename: string) => filename.replace(/_\d+_\d+\.zip$/u, '');

async function memberDigest(file: string) {
  const hash = createHash('sha256');
  for await (const bytes of createReadStream(file)) hash.update(bytes);
  return [path.basename(file), hash.digest('hex')];
}

/** Pair a backup upload only if its raw counterpart has an unambiguous name.
 * ZIP identity is a separate namespace from prepared CI member identity. */
export async function backupAgentxSource(
  directory: string,
  files: string[],
  aggregate: string,
  log: string | undefined,
  runId: number,
  attempt: number | undefined,
) {
  const name = artifactName(aggregate);
  const rawName = name.replace(/^bmk_/u, '');
  const siblings = files.filter(
    (f) => artifactName(f) === rawName && rawName.startsWith('agentic_'),
  );
  const summaries: (SubmissionSummary & { sha256: string })[] = [];
  if (siblings.length === 1 && files.filter((f) => artifactName(f) === name).length === 1) {
    const zip = new AdmZip(path.join(directory, siblings[0]!));
    for (const member of zip.getEntries()) {
      if (member.name !== 'profile_export_aiperf.json') continue;
      const content = member.getData();
      summaries.push({
        sha256: createHash('sha256').update(content).digest('hex'),
        path: `${siblings[0]}/${member.entryName}`,
        data: JSON.parse(content.toString('utf8')),
      });
    }
  }
  const bundle = [
    'agentx-backup-v1',
    runId,
    attempt,
    await memberDigest(path.join(directory, aggregate)),
    log ? await memberDigest(log) : null,
  ];
  return (row: Record<string, unknown>, index: number, count: number) => {
    const conc = Number(row.users ?? row.conc);
    const matching = summaries.filter((s) => {
      const scope = s.path.match(/\/conc_(?<conc>\d+)\//u)?.groups?.conc;
      const declared = summaryConcurrency(s.data);
      if (scope && Number(scope) !== conc) return false;
      return declared === null ? Boolean(scope) || count === 1 : declared === conc;
    });
    if (matching.length > 1) throw new Error(`Ambiguous AgentX backup summaries for ${name}`);
    const summary = matching[0];
    const declared = row.artifact_sha256;
    if (
      summary &&
      declared &&
      typeof declared === 'object' &&
      Object.hasOwn(declared, 'profile_export_aiperf.json') &&
      (declared as Record<string, unknown>)['profile_export_aiperf.json'] !== summary.sha256
    )
      throw new Error(`AgentX backup summary digest mismatch: ${summary.path}`);
    const agentxSubmission = resolveSubmission(row, summary);
    const agentxSourceSha256 = createHash('sha256')
      .update(JSON.stringify([bundle, index, summary]))
      .digest('hex');
    return { agentxSubmission, agentxSourceSha256, datasetSlug: datasetSlugFromBenchmarkRow(row) };
  };
}
