# Manual Run Ingest

How to load a GitHub Actions benchmark run into a dashboard database by hand. CI already ingests `SemiAnalysisAI/InferenceX` sweeps through the ingest workflows. Use this guide for approved runs that need manual ingestion.

Every path below goes through the same ETL entry point, `packages/db/src/ingest-ci-run.ts`. It has two modes:

| Mode     | Invocation                                     | Reads artifacts from                     |
| -------- | ---------------------------------------------- | ---------------------------------------- |
| Download | `ingest-ci-run.ts --download <run-url> [repo]` | GitHub, into a temp directory it creates |
| CI       | `ingest-ci-run.ts` with `INGEST_*` env vars    | A directory you already populated        |

`bun run admin:db:ingest:run <run-url>` is download mode with the repo-root `.env` loaded. You need Bun at the root `package.json` `packageManager` version (older Bun fails `--frozen-lockfile`), the GitHub CLI, `unzip`, and database credentials supplied through your approved credential channel. Never commit `.env` or paste tokens and database URLs into issues, PRs, or logs.

## AgentX submission decisions

The CI ingest reads `submission_valid` and `submission_invalid_reasons` on each AgentX result. For legacy per-job results it also consults `metadata` in an identifiable sibling `profile_export_aiperf.json`. A boolean `false` from either source excludes that candidate before retry selection. Only string reasons are retained. The presence of a reason alone does not exclude a row. A missing, null or non-boolean verdict is unknown and stays eligible under the existing checks. A more recent unknown retry can still supersede an older `true`. Keep both per-job aggregates and their raw siblings when recovering an older run.

Per-job copies take precedence over rollups for the same mapped benchmark identity. A rejected per-job identity remains reserved, so an unmarked `results_bmk` copy cannot restore it. This also prevents a conflicting rollup marked `true` from overruling the rejection. A rollup with no corresponding job still passes through the same boolean check. If its original verdict cannot be recovered, it stays unknown. Ingest does not delete previously stored results when a candidate is rejected.

Set `DATABASE_WRITE_RECEIPT` to a file path for the version 1 receipt. The ingest workflow retains it as a `database-writes-<source-run-id>` artifact when available. The optional `agenticSubmissions` array describes AgentX object rows inspected during the database ingest. It includes the relative member path, member SHA-256, zero-based index among object rows, concurrency, resolved verdict, reasons, verdict source and raw summary path when paired. Artifacts removed before the database ingest are outside this list. `written` records a successful benchmark upsert in that pass. `submission_invalid`, `superseded` and `covered_by_per_job` identify selection decisions. `not_written` covers other exclusions or errors. Inspect the run report and the receipt's existing `errors` and `warnings` alongside these decisions. A rejected submission alone does not fail a workflow. Later publication checks still apply.

## AgentX re-ingest of an existing point

Apply migrations 030 and 031 before upgrading API readers and writers. Migration 030 adds nullable `agentx_source_sha256` and `agentx_submission` fields to benchmark results. They are returned with the benchmark row. The latter records decision version, verdict, reasons and source. It does not assign identities to existing measurements. CI binds each accepted row to its benchmark file path, file digest, object index, paired summary, selected profile, server metrics and the selected log files. Digests use relative paths and original bytes. Keep the prepared artifact directory private and unchanged during ingest. The hash identifies the inputs the ingester selected and does not attest that an upstream bundle was assembled correctly.

The database permits a conflicting AgentX update only for a matching, non-null fingerprint. The comparison runs inside the upsert and only accepted IDs reach the attachment linkers. A per-job row and a rollup have different source identities. Existing rows with an unknown origin, changed inputs and unbound writers such as direct GCS restore cannot overwrite a conflicting point. CI records a warning and a `source_conflict` decision with the attempted fingerprint. Other points in the batch continue. Repeating the exact same bundle can finish an interrupted attachment write. Adding a previously absent file changes the hash and needs a separate, audited correction. Never backfill a source hash by assuming an old point came from the latest attempt.

When the incoming bundle has the same fingerprint, the benchmark upsert keeps its stored server CPU and GPU cache hit rates. If that trace supplied the full-response latency and interactivity statistics missing from the aggregate, the upsert also preserves those statistics and their public aliases. The fields survive the upsert itself because the trace linker skips linked rows on subsequent passes. Independent fields, including power data, can still refresh. Rows missing a trace still go through the normal linker. Existing values affected by an earlier ingest require separate verification and correction.

This check is specific to the benchmark ingestion upsert. It cannot repair previously mixed points or protect an independent SQL writer. Upgrade all ingestion workers together and review administrative imports or backfills separately.

When the aggregate supplies `artifact_sha256`, ingestion verifies matching attached files against those digests before accepting the row. The workflow ID and attempt participate in the source fingerprint. An archive restored through GCS has its own source namespace. It can supply a raw verdict when a single upload and summary match. The system preserves legacy unknowns and refuses to replace any already bound point with a different archive. Only accepted rows bind a dataset. A conflicting existing binding rolls back the affected benchmark batch.

## Set up a clean checkout

Run ingest from current `origin/master`. Model and hardware mappings live in `packages/constants/src/models.ts` and `gpu-keys.ts`, and a stale checkout can skip rows it cannot map.

```bash
cd InferenceX-app
git fetch origin
git worktree add --detach /tmp/ifx-app-ingest origin/master
cp .env /tmp/ifx-app-ingest/.env
cd /tmp/ifx-app-ingest
CYPRESS_INSTALL_BINARY=0 bun install --frozen-lockfile
```

## Pick the target database

The ingest writes to `DATABASE_WRITE_URL`. Inspect the host without printing credentials, and confirm that it belongs to the intended database:

```bash
bun --env-file=.env -e '
const value = process.env.DATABASE_WRITE_URL;
if (!value) throw new Error("DATABASE_WRITE_URL is required");
console.log(new URL(value).host);
'
```

The host alone does not identify the database. The public database already holds the newest CI-ingested `SemiAnalysisAI/InferenceX` runs, so compare `select max(github_run_id), max(date) from workflow_runs` with the latest run shown on the public dashboard.

Writing to the public database requires explicit publication approval for the run and its artifacts, including server logs and trace payloads. Do not ingest confidential or NDA-covered data into it. A successful ingest is not publication clearance.

Check that the schema is current. `bun run admin:db:check-migrations` exits nonzero and names any file in `packages/db/migrations` that `schema_migrations` does not record. If a listed file's schema is already in the database, record it with `insert into schema_migrations (filename) values ('<file>')`. Otherwise review the files and run `bun run admin:db:migrate` from the repo root after confirming the target.

## Inspect the run

Replace the example run ID with the approved GitHub Actions run ID. Keep `REPO` and `RUN` set in the same shell for the commands below.

```bash
REPO=SemiAnalysisAI/InferenceX
RUN=12345678901 # Placeholder: replace before running.
gh api "repos/$REPO/actions/runs/$RUN" \
  --jq '{display_title, conclusion, run_attempt, created_at, head_branch}'
gh api "repos/$REPO/actions/runs/$RUN/artifacts?per_page=100" --paginate \
  --jq '.artifacts[] | [.name, .size_in_bytes] | @tsv'
```

Things to check:

- **Run attempt:** CI mode needs it as `INGEST_RUN_ATTEMPT`. Download mode reads it from the API.
- **Framework and model:** Read them from the artifact names rather than assuming the requested framework produced the run.
- **Server-log size:** Multinode `multinode_server_logs_*` artifacts can be large. Choose the download path below accordingly.
- **Mappings:** Check `packages/constants/src/models.ts` and `gpu-keys.ts` for the model prefix and hardware in the artifact names. Unmapped rows are skipped; `UNMAPPED_ENTITIES_OUTPUT=<path>` writes a report for review.
- **Artifact availability:** Confirm that the selected artifacts have not expired.

## Ingest

### GitHub authentication

The ingest requires `GITHUB_TOKEN`, and its artifact helpers use `gh`. Use credentials authorized to read the source repository. An exported token can override your stored GitHub CLI login, so verify access with the metadata command above using the credentials you intend to use.

If using your stored `gh` login instead of an existing environment token, the following sets both variables without printing the token. Do not run it with shell tracing enabled.

```bash
T="$(env -u GITHUB_TOKEN -u GH_TOKEN gh auth token)" &&
  export GITHUB_TOKEN="$T" GH_TOKEN="$T"
unset T
```

Re-run the metadata command after changing credentials. Stop if authentication fails.

Repositories in another organization can reject a token that works here. A 404 means the token cannot see the repository. A 403 whose message names an enterprise policy, such as a limit on classic token lifetime, means that token type is blocked; the stored `gh` login usually passes.

### Option A: download mode

Use this when the server logs are small enough to download. It also attaches available server logs to benchmark points.

```bash
cd /tmp/ifx-app-ingest/packages/db
bun --env-file=../../.env src/ingest-ci-run.ts --download \
  "https://github.com/$REPO/actions/runs/$RUN"
```

Download mode cleans up its temporary directory when it finishes. To compare against raw artifacts afterward, download the benchmark artifacts separately into a directory you retain.

### Option B: skip server logs

Download mode fetches the server logs paired with each selected benchmark artifact. For large logs, download the other artifacts yourself, then ingest in CI mode. This uses the same latest-per-logical-name selection for non-log artifacts; it does not inspect retry success before selecting the latest artifact.

```bash
cd /tmp/ifx-app-ingest/packages/db
DEST="$(mktemp -d "/tmp/ifx-ingest-$RUN.XXXXXX")"
bun -e '
import { dedupeArtifactsByLogicalName, downloadArtifact, listRunArtifacts } from "./src/lib/github-artifacts";
const [repo, runId, dest] = process.argv.slice(1);
for (const a of dedupeArtifactsByLogicalName(listRunArtifacts(repo, runId)).values()) {
  if (a.name.startsWith("server_logs_") || a.name.startsWith("multinode_server_logs_")) continue;
  console.log(a.name);
  downloadArtifact(a, dest);
}
' "$REPO" "$RUN" "$DEST"
```

Stop if any download fails. Only after all downloads finish, fetch the attempt number and run ingest:

```bash
ATTEMPT="$(gh api "repos/$REPO/actions/runs/$RUN" --jq '.run_attempt')" &&
INGEST_RUN_ID="$RUN" INGEST_RUN_ATTEMPT="$ATTEMPT" INGEST_ARTIFACTS_PATH="$DEST" INGEST_REPO="$REPO" \
  bun --env-file=../../.env src/ingest-ci-run.ts
```

Skipping server logs preserves trace replay and server metrics only when the `agentic_*` artifacts contain the required AIPerf profile and metrics exports, including `server_metrics_export.json`. Legacy or incomplete direct artifacts may need the server-log tarball as a fallback. Inspect those artifacts before choosing this path, and verify the stored metrics afterward.

### Read the summary

An illustrative summary:

```text
Benchmarks: +7 new, 0 dup
Trace replay: 7 rows linked, 0 agentic point(s) missing sibling artifact
Eval results (agg): +6 new
Skipped: 1 rows
  failed run (0 successful): 1
```

- **`failed run (0 successful)`:** A selected artifact had no successful requests and was skipped. Confirm that the expected successful points were stored; this message alone does not prove a good retry was selected.
- **`Auto-captured unexpected metrics`:** The summary lists numeric artifact fields that are not in `METRIC_KEYS`. Their values are still stored in `metrics` JSONB. Review each key and add it to `METRIC_KEYS` when it should become a first-class metric. The `/api/unofficial-run` overlay maps artifacts with the same code but does not log these keys.
- **`missing sibling artifact`:** A nonzero count means some agentic points have no matching trace-replay sibling. Check that the required `agentic_*` artifacts downloaded. A zero count alone does not establish that every server-metrics export is present.
- **`Changelog: 1 written`:** The run's `changelog-metadata` artifact already produced the changelog entry. Do not add another one by hand.

## Apply overrides and refresh the cache

From `packages/db`, preview the applicable overrides before applying them:

```bash
bun --env-file=../../.env src/apply-overrides.ts --run-id "$RUN" --allow-unregistered-run
```

After reviewing the preview:

```bash
bun --env-file=../../.env src/apply-overrides.ts --run-id "$RUN" --allow-unregistered-run --yes
```

`latest_benchmarks` and availability are current as soon as each ingest transaction commits. The dashboard can keep serving cached responses until the cache is invalidated. From the repo root, choose the option for the approved target:

- **Public dashboard:** Dispatch the Cache Refresh workflow, which invalidates and warms the site set in the `APP_URL` repository variable of the repository it runs in.

  ```bash
  gh workflow run cache-refresh.yml --repo SemiAnalysisAI/InferenceX-app --ref master
  ```

  The job has a 5-minute timeout. If `Invalidate cache` succeeded, a cancelled `Warm up cache` step needs no action; uncached pages fill on first request.

- **Another deployment with `INVALIDATE_SECRET` available:** Use its deployment URL.

  ```bash
  bun run admin:cache:invalidate "https://your-deployment.example"
  ```

Do not dispatch the public cache workflow for an unrelated database or deployment.

## Verify

The query reads `DATABASE_READONLY_URL` and falls back to `DATABASE_WRITE_URL`; make sure whichever is set points to the database you wrote. Compare stored rows with the source artifacts; this query lists each point with headline metrics and whether server-metrics JSON was attached.

```bash
cd /tmp/ifx-app-ingest/packages/db
bun --env-file=../../.env -e '
import { neon } from "@neondatabase/serverless";
const sql = neon(process.env.DATABASE_READONLY_URL ?? process.env.DATABASE_WRITE_URL);
console.table(await sql`
  select br.conc, c.model, c.hardware, c.framework, c.precision, c.disagg, wr.date,
         round((br.metrics->>$$tput_per_gpu$$)::numeric) tput_per_gpu,
         round((br.metrics->>$$mean_ttft$$)::numeric, 3) mean_ttft,
         atr.server_metrics_json_gz is not null server_metrics
  from benchmark_results br
  join workflow_runs wr on wr.id = br.workflow_run_id
  join configs c on c.id = br.config_id
  left join agentic_trace_replay atr on atr.id = br.trace_replay_id
  where wr.github_run_id = ${Number(process.argv[1])}
  order by br.conc`);' "$RUN"
```

For Option B, `DEST` already points to the retained artifacts. For Option A, set `DEST` to your separately downloaded artifact directory. For AgentX benchmark JSON in the following layout:

```bash
for f in "$DEST"/bmk_agentic_*/*.json; do
  jq -r '[.conc, .num_requests_successful, (.request_metrics.throughput.per_gpu.total_tput_tps | round),
          .request_metrics.latency.ttft.mean] | @tsv' "$f"
done | sort -n
```

Compare matching configurations and units, accounting for rounding in the displayed query. Also check output throughput, E2EL, and TPOT where present. Agentic ITL and interactivity can differ from legacy artifact fields because ingest uses full-response metrics and can reconstruct them from the AIPerf profile; do not assume a fixed tolerance for that difference.

Finally, open the target dashboard's model page in the AgentX view and verify the run's points. Model slugs live in `MODEL_REGISTRY` (`packages/constants/src/models.ts`); use a model present in the approved run.

## Preview a run from another repository

`?unofficialrun=<run-id>` looks the run up in `SemiAnalysisAI/InferenceX` and then in each repository listed in `INFERENCEX_SOURCE_REPOS`, using the deployment's `GITHUB_TOKEN`. A link posted by another repository's bot returns 404 on a deployment that does not list that repository or cannot read it. The route is unauthenticated, so never add a confidential repository to the public deployment.

To preview locally, pass the settings on the command line instead of editing `.env`. Next.js runs one dev server per directory, so stop any existing one first.

```bash
cd packages/app
INFERENCEX_SOURCE_REPOS="$REPO" GITHUB_TOKEN="$(gh auth token)" \
  bun --env-file=../../.env next dev --turbopack
# Open http://localhost:3000/infx/inference?unofficialrun=<run-id>
```

The official curves still need `DATABASE_READONLY_URL`.

A run whose model or GPU is not registered yet still previews. The overlay keeps the raw model prefix and runner base as identities and labels them as unregistered, and the official curves for such a model are empty. See [Adding Entities](./adding-entities.md) for what the overlay does and why ingest still skips those rows.

## Behavior to expect

- **Dates:** A run is dated by its `created_at`, not by when a later attempt ran.
- **Re-ingest:** The pipeline uses conflict handling for existing rows. Re-ingest is not a database reset and does not guarantee replacement of already-linked trace payloads.
- **Newer runs of the same config:** A new run does not delete an older run's points. Latest-view selection follows the snapshot and append-only rules in [Data Pipeline](./data-pipeline.md). Removing old data is a separate, explicit step through the run-override registry.
- **Cleanup:** Retained artifacts can consume substantial disk space. After verification, remove only the download directory and temporary worktree you created, including the copied `.env`.
