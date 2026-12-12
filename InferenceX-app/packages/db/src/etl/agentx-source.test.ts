import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import { afterEach, describe, expect, it } from 'bun:test';
import { bindAgentxSource } from './agentx-source';
const dirs: string[] = [];
afterEach(() => dirs.splice(0).forEach((d) => fs.rmSync(d, { recursive: true, force: true })));
function bundle() {
  const root = fs.mkdtempSync(path.join(os.tmpdir(), 'agentx-source-'));
  dirs.push(root);
  const names = [
    'profile.jsonl',
    'csv',
    'metrics.json',
    'server.log',
    'router.log',
    'summary.json',
  ];
  for (const name of names) fs.writeFileSync(path.join(root, name), 'A');
  const trace = {
    profileJsonl: path.join(root, names[0]!),
    serverMetricsCsv: path.join(root, names[1]!),
    serverMetricsJson: path.join(root, names[2]!),
  };
  const logs = names.slice(3, 5).map((fileName) => ({ fileName, path: path.join(root, fileName) }));
  const file = { path: 'bmk_agentic_x/result.json', sha256: 'sha-of-bmk' };
  const fingerprint = async (index = 0) =>
    (await bindAgentxSource(root, file, trace, logs))(index, 'summary.json');
  return { root, trace, logs, file, fingerprint };
}
describe('AgentX source identity', () => {
  it('is stable across extraction roots and binds one specific row', async () => {
    const a = bundle(),
      b = bundle();
    const id = await a.fingerprint();
    expect(id).toMatch(/^[a-f0-9]{64}$/u);
    expect(await b.fingerprint()).toBe(id);
    expect(await a.fingerprint(1)).not.toBe(id);
  });
  it.each(['profile.jsonl', 'server.log', 'router.log', 'metrics.json', 'csv', 'summary.json'])(
    'rejects a same-name changed %s even under identical metrics',
    async (name) => {
      const a = bundle();
      const first = await a.fingerprint();
      fs.writeFileSync(path.join(a.root, name), 'B');
      expect(await a.fingerprint()).not.toBe(first);
    },
  );
  it('distinguishes a rollup or a changed payload from the original file', async () => {
    const a = bundle(),
      first = await a.fingerprint();
    a.file.sha256 = 'different';
    expect(await a.fingerprint()).not.toBe(first);
    a.file.sha256 = 'sha-of-bmk';
    a.file.path = 'results_bmk/result.json';
    expect(await a.fingerprint()).not.toBe(first);
  });
  it('binds absence of attachments and fails to trust a file that vanished', async () => {
    const a = bundle(),
      first = await a.fingerprint();
    a.logs.pop();
    expect(await a.fingerprint()).not.toBe(first);
    fs.unlinkSync(a.trace.profileJsonl);
    await expect(a.fingerprint()).rejects.toThrow();
  });
});

it('binds the run attempt and checks producer digests before allowing links', async () => {
  const a = bundle();
  const scoped = (attempt: number) =>
    bindAgentxSource(a.root, a.file, a.trace, a.logs, { id: 33, attempt });
  const first = await scoped(1),
    retry = await scoped(2);
  expect(await first(0, null)).not.toBe(await retry(0, null));
  await expect(first(0, null, { 'profile_export.jsonl': 'f'.repeat(64) })).rejects.toThrow(
    'digest mismatch',
  );
});
