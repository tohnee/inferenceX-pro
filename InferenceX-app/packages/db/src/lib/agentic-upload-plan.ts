import type { ArtifactMeta } from './github-artifacts.js';

export function isAgenticArtifact(name: string) {
  return name.startsWith('bmk_agentic_') || name.startsWith('agentic_');
}

// Same-name uploads can span different attempts. Stage each with its GitHub ID
// so its own aggregate validity can be inspected. IDs deliberately do not pair
// two ambiguous uploads as siblings.
export function stageAgenticUploads(artifacts: readonly ArtifactMeta[]): ArtifactMeta[] {
  const seen = new Set<string>(),
    duplicates = new Set<string>();
  for (const artifact of artifacts) {
    if (artifact.expired || !isAgenticArtifact(artifact.name)) continue;
    if (seen.has(artifact.name)) duplicates.add(artifact.name);
    seen.add(artifact.name);
  }
  return artifacts.map((a) => {
    if (a.expired || !duplicates.has(a.name)) return a;
    if (a.id === null || a.id === undefined)
      throw new Error(`Missing upload ID for repeated AgentX artifact ${a.name}`);
    const name = `${a.name}__upload-${a.id}`;
    if (seen.has(name)) throw new Error(`Ambiguous staged AgentX artifact ${name}`);
    return { ...a, name };
  });
}
