create schema ixfix;
create table ixfix.batch (
 singleton boolean primary key check(singleton),
 approved jsonb not null,
 state text not null check(state in ('before','after'))
);
create table ixfix.events (
 n integer primary key,
 operation text not null,
 digest text not null,
 changed_rows integer not null,
 changed_fields integer not null
);
create function ixfix.digest(value jsonb) returns text language sql immutable strict
as $$ select encode(sha256(convert_to(value::text,'UTF8')),'hex') $$;
create or replace function ixfix.links(point bigint) returns jsonb language sql stable as $$
 select coalesce(jsonb_agg(to_jsonb(g) order by series_id),'[]'::jsonb)
 from benchmark_result_gpu_metrics g where benchmark_result_id=point
$$;

create or replace function ixfix.dep_hash(j jsonb,g jsonb) returns text language sql stable as $$
 with ids as (select (j->>'trace_replay_id')::bigint tr,(j->>'server_log_id')::bigint lg),
 series as (select (v->>'series_id')::bigint s from jsonb_array_elements(g) v),
 parts as (
 select 'trace' k,sha256(record_send(x)) h from agentic_trace_replay x,ids where x.id=tr
 union all select 'chunks',sha256(record_send(x)) from agentic_trace_profile_chunks x,ids where trace_replay_id=tr
 union all select 'log',sha256(record_send(x)) from server_logs x,ids where x.id=lg
 union all select 'log_files',sha256(record_send(x)) from server_log_files x,ids where server_log_id=lg
 union all select 'log_blocks',sha256(record_send(x)) from server_log_blocks x,ids where server_log_id=lg
 union all select 'log_block_files',sha256(record_send(x)) from server_log_block_files x,ids where server_log_id=lg
 union all select 'run',sha256(record_send(x)) from workflow_runs x where x.id=(j->>'workflow_run_id')::bigint
 union all select 'config',sha256(record_send(x)) from configs x where x.id=(j->>'config_id')::bigint
 union all select 'gpu',sha256(record_send(x)) from gpu_metric_series x,series where x.id=s
 union all select 'gpu_samples',sha256(record_send(x)) from gpu_metric_samples x,series where series_id=s
 union all select 'gpu_blobs',sha256(record_send(x)) from gpu_metric_sample_blobs x,series where series_id=s
 )
 select ixfix.digest(jsonb_agg(jsonb_build_array(k,encode(h,'hex')) order by k,h)) from parts
$$;

create function ixfix.attachment_hash(j jsonb) returns text language sql stable as $$
  select ixfix.digest(jsonb_build_array(ixfix.dep_hash(j,g),g))
  from (select ixfix.links((j->>'id')::bigint) as g) t
$$;
