do $$ begin 
  if current_database()<>'history_lab' or current_user<>'replay' or inet_server_addr() is not null
    or current_setting('data_directory') !~ '^(/private)?/tmp/ixhist[.][A-Za-z0-9]{8}/pg$'
    or current_setting('lab.instance_token',true) is null
    or current_setting('lab.instance_token',true) is distinct from (select token from lab.guard)
  then raise exception 'refusing non-lab connection'; end if;
end $$;

-- Objects are installed exclusively in the disposable lab schema. No application migrations.
create table if not exists lab.correction_batch(
  singleton bool primary key check(singleton),
  plan jsonb not null,
  snapshot jsonb not null,
  state text not null check(state in ('before','after'))
);
create table if not exists lab.correction_events(
  event integer primary key,
  command text not null,
  plan_sha256 text not null,
  occurred_at timestamptz not null default transaction_timestamp()
);

create or replace function lab.digest(value jsonb) returns text language sql immutable strict
as $$ select encode(sha256(convert_to(value::text,'UTF8')),'hex') $$;

create or replace function lab.slot(j jsonb) returns jsonb language sql immutable as $$
 select jsonb_object_agg(k,j->k) from unnest(array['workflow_run_id','config_id','benchmark_type',
    'isl','osl','conc','offload_mode','recipe_fingerprint']) k
$$;

create or replace function lab.links(point bigint) returns jsonb language sql stable as $$
 select coalesce(jsonb_agg(to_jsonb(g) order by series_id),'[]'::jsonb)
 from benchmark_result_gpu_metrics g where benchmark_result_id=point
$$;

-- Explicitly fingerprint both sides of the replacement, including retained detached
-- records. record_send avoids hex-encoding entire large bytea fields into JSON.
create or replace function lab.dep_hash(j jsonb,g jsonb) returns text language sql stable as $$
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
 select lab.digest(jsonb_agg(jsonb_build_array(k,encode(h,'hex')) order by k,h)) from parts
$$;

create or replace function lab.current_plan() returns jsonb language sql stable as $$
 with candidates as (
   select point_id,role,jsonb_build_object(
     'id',row_data->'id','slot',lab.slot(row_data),
     'row_sha256',lab.digest(row_data),'dependencies_sha256',lab.dep_hash(row_data,gpu_links),
     'links_sha256',lab.digest(gpu_links),'binding',binding,
     'github_run_id',wr.github_run_id,'run_attempt',wr.run_attempt,
     'completed',row_data#>'{metrics,total_requests_completed}',
     'tput',row_data#>'{metrics,tput_per_gpu}','median_ttft',row_data#>'{metrics,median_ttft}'
   ) evidence from lab.candidates c left join workflow_runs wr on wr.id=(c.row_data->>'workflow_run_id')::bigint
 ), slots as (
   select point_id,jsonb_object_agg(role,evidence) e from candidates group by point_id
 )
 select jsonb_build_object('version',1,'candidate_count',(select count(*) from lab.candidates),
  'instance',lab.digest((select to_jsonb(token) from lab.guard)),
  'entries',jsonb_agg(jsonb_build_object('point_id',point_id,'original',e->'original',
    'replacement',e->'replacement','action',case when e ? 'replacement' then 'replace' else 'withdraw' end) order by point_id)) from slots
$$;

create or replace function lab.snapshot() returns jsonb language sql stable as $$
 select jsonb_agg(to_jsonb(c) order by point_id,role) from lab.candidates c
$$;

create or replace function lab.assert_state(phase text) returns void language plpgsql as $$
declare c record; active text; j jsonb; id_ bigint;
begin
  active:=case when phase='before' then 'original' else 'replacement' end;
  for c in select * from lab.candidates loop
    id_:=(c.row_data->>'id')::bigint;
    select to_jsonb(br) into j from benchmark_results br where br.id=id_;
    if c.role=active then
      if j is distinct from c.row_data or lab.links(id_) is distinct from c.gpu_links then
        raise exception 'live row or GPU links drift at %',id_;
      end if;
    elsif j is not null then raise exception 'unexpected active ID %',id_;
    end if;
  end loop;
  -- In particular, a withdrawn slot must stay vacant before rollback/no-op.
  if exists(select 1 from lab.candidates c2 join benchmark_results br
      on br.workflow_run_id=(c2.row_data->>'workflow_run_id')::bigint
      and br.config_id=(c2.row_data->>'config_id')::integer and br.conc=(c2.row_data->>'conc')::integer
      where lab.slot(to_jsonb(br))=lab.slot(c2.row_data)
      and not exists(select 1 from lab.candidates x where x.role=active and (x.row_data->>'id')::bigint=br.id)) then
    raise exception 'unexpected row occupies a target slot';
  end if;
end $$;

create or replace function lab.transition(approved jsonb,cmd text) returns jsonb language plpgsql as $$
declare
  batch lab.correction_batch; phase text; target text; source_role text; target_role text;
  removed int; added int; saved jsonb; hash text:=lab.digest(approved);
begin

  if current_database()<>'history_lab' or current_user<>'replay' or inet_server_addr() is not null
    or current_setting('data_directory') !~ '^(/private)?/tmp/ixhist[.][A-Za-z0-9]{8}/pg$'
    or current_setting('lab.instance_token',true) is null
    or current_setting('lab.instance_token',true) is distinct from (select token from lab.guard)
  then raise exception 'refusing non-lab connection'; end if;
  if cmd not in ('apply','rollback') then raise exception 'unknown command'; end if;
  -- Short lived, conservative lab locks. Readers can continue; competing writers wait.
  lock table lab.guard,lab.candidates,lab.correction_batch,lab.correction_events,
    benchmark_results,benchmark_result_gpu_metrics,configs,workflow_runs,
    agentic_trace_replay,agentic_trace_profile_chunks,
    server_logs,server_log_files,server_log_blocks,server_log_block_files,
    gpu_metric_series,gpu_metric_samples,gpu_metric_sample_blobs in share row exclusive mode;
  if lab.current_plan() is distinct from approved then raise exception 'plan or dependencies drift'; end if;
  select * into batch from lab.correction_batch;
  if found then
    if batch.plan is distinct from approved or batch.snapshot is distinct from lab.snapshot() then
      raise exception 'journal mismatch';
    end if;
  elsif cmd='rollback' then raise exception 'no applied journal'; end if;
  phase:=coalesce(batch.state,'before');
  target:=case when cmd='apply' then 'after' else 'before' end;
  perform lab.assert_state(phase);
  if phase=target then
    return jsonb_build_object('status','noop','state',phase,'changed',0,'deleted',0,'inserted',0,'plan_sha256',hash);
  end if;
  saved:=coalesce(batch.snapshot,lab.snapshot());
  if batch.state is null then insert into lab.correction_batch values(true,approved,saved,phase); end if;
  source_role:=case when phase='before' then 'original' else 'replacement' end;
  target_role:=case when target='before' then 'original' else 'replacement' end;
  delete from benchmark_results br using lab.candidates old
    where old.role=source_role and br.id=(old.row_data->>'id')::bigint;
  get diagnostics removed=row_count;
  -- New IDs prevent an old historical URL from pointing at a different measurement.
  insert into benchmark_results
    select row_.* from jsonb_array_elements(saved) c
      cross join lateral jsonb_populate_record(null::benchmark_results,c->'row_data') row_
      where c->>'role'=target_role;
  get diagnostics added=row_count;
  insert into benchmark_result_gpu_metrics
    select link.* from jsonb_array_elements(saved) c
      cross join lateral jsonb_populate_recordset(null::benchmark_result_gpu_metrics,c->'gpu_links') link
      where c->>'role'=target_role;
  if removed<>(case when phase='before' then 7 else 3 end) or removed+added<>10 then
    raise exception 'unexpected change cardinality';
  end if;
  perform lab.assert_state(target);
  update lab.correction_batch set state=target;
  insert into lab.correction_events(event,command,plan_sha256)
    select coalesce(max(event),0)+1,cmd,hash from lab.correction_events;
  return jsonb_build_object('status',case when cmd='apply' then 'applied' else 'rolled_back' end,
      'state',target,'changed',7,'deleted',removed,'inserted',added,'plan_sha256',hash);
end $$;
