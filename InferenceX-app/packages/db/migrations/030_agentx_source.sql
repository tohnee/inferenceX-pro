set local lock_timeout = '5s';

-- No inferred backfill: legacy rows may themselves contain mixed sources.
alter table benchmark_results add column if not exists agentx_source_sha256 text;
-- Keep the nullable original verdict distinct from a positively validated submission.
alter table benchmark_results add column if not exists agentx_submission jsonb;
