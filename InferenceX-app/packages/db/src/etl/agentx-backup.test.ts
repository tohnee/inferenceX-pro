import { mkdtempSync, rmSync } from 'node:fs';
import { tmpdir } from 'node:os';
import path from 'node:path';
import AdmZip from 'adm-zip';
import { expect, it } from 'bun:test';
import { backupAgentxSource } from './agentx-backup';
import { resolveSubmission } from './agentx-submission';

it('respects an explicit invalid summary even when another field says valid', () => {
  const result = resolveSubmission(
    { submission_valid: true },
    {
      path: 'summary.json',
      data: {
        submission_valid: false,
        submission_invalid_reasons: ['cancelled'],
        metadata: { submission_valid: true },
      },
    },
  );
  expect(result.submission_valid).toBe(false);
  expect(result.submission_invalid_reasons).toEqual(['cancelled']);
});

it('reads the matching archive verdict, binds the archived member, and leaves an unpaired concurrency unknown', async () => {
  const root = mkdtempSync(path.join(tmpdir(), 'agentx-backup-'));
  try {
    const files = ['bmk_agentic_config_12_100.zip', 'agentic_config_12_101.zip'];
    const make = (valid: boolean) => {
      for (const file of files) {
        const zip = new AdmZip();
        if (file.startsWith('bmk_')) zip.addFile('result.json', Buffer.from('{}'));
        else
          zip.addFile(
            'conc_2/aiperf_artifacts/profile_export_aiperf.json',
            Buffer.from(
              JSON.stringify({ aiperf_version: '0.8', metadata: { submission_valid: valid } }),
            ),
          );
        zip.writeZip(path.join(root, file));
      }
      return backupAgentxSource(root, files, files[0]!, undefined, 12, 1);
    };
    const first = await make(false);
    expect(first({ conc: 2 }, 0, 2).agentxSubmission.submission_valid).toBe(false);
    expect(first({ conc: 3 }, 1, 2).agentxSubmission.submission_valid).toBeNull();
    expect(first({ conc: 2 }, 0, 2).agentxSubmission.aiperf_version).toBe('0.8');
    expect(() => first({ conc: 2, aiperf_version: '0.9' }, 0, 2)).toThrow('version mismatch');
    expect(() =>
      first({ conc: 2, artifact_sha256: { 'profile_export_aiperf.json': 'bad' } }, 0, 2),
    ).toThrow('digest mismatch');
    const next = await make(true);
    expect(next({ conc: 2 }, 0, 2).agentxSourceSha256).not.toBe(
      first({ conc: 2 }, 0, 2).agentxSourceSha256,
    );
  } finally {
    rmSync(root, { recursive: true, force: true });
  }
});
