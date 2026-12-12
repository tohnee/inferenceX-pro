-- SQL NULL means no trace decision. A JSON null withdraws a contradicted tier.
ALTER TABLE benchmark_results ADD COLUMN IF NOT EXISTS trace_cache_metrics jsonb;
ALTER TABLE benchmark_results ADD COLUMN IF NOT EXISTS trace_cache_evidence jsonb;
