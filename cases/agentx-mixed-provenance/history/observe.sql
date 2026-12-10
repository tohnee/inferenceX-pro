-- Install in a fresh, migrated, disposable local database. An optional concentration filter
-- keeps the witness small during a whole workflow. No changes to any production schema file.
CREATE SCHEMA ixobs;
CREATE TABLE ixobs.settings (conc integer);
INSERT INTO ixobs.settings VALUES (null);
CREATE TABLE ixobs.events (
  seq bigserial primary key, tx bigint not null, op text not null,
  point_id bigint, conc integer, old_state jsonb, new_state jsonb, query text not null
);
CREATE TABLE ixobs.payloads (gz_sha text PRIMARY KEY, data bytea);
CREATE FUNCTION ixobs.stamp(b public.benchmark_results) RETURNS jsonb LANGUAGE plpgsql AS $$
DECLARE payload bytea; th text; lh text; j jsonb;
BEGIN
  IF b.id IS NULL THEN RETURN NULL; END IF;
  IF b.trace_replay_id IS NOT NULL THEN
    SELECT profile_export_jsonl_gz INTO payload FROM public.agentic_trace_replay WHERE id=b.trace_replay_id;
    IF payload IS NULL AND to_regclass('public.agentic_trace_profile_chunks') IS NOT NULL THEN
      EXECUTE $x$SELECT string_agg(data,''::bytea ORDER BY part) FROM public.agentic_trace_profile_chunks WHERE trace_replay_id=$1$x$ INTO payload USING b.trace_replay_id;
    END IF;
    IF payload IS NOT NULL THEN
      th=encode(sha256(payload),'hex');
      INSERT INTO ixobs.payloads VALUES(th,payload) ON CONFLICT DO NOTHING;
    END IF;
  END IF;
  IF b.server_log_id IS NOT NULL THEN
    SELECT encode(sha256(convert_to(server_log,'UTF8')),'hex') INTO lh FROM public.server_logs WHERE id=b.server_log_id;
  END IF;
  j=to_jsonb(b);
  RETURN jsonb_build_object('id',b.id,'workflow_run_id',b.workflow_run_id,
    'config_id',b.config_id,'conc',b.conc,'isl',b.isl,'osl',b.osl,
    'offload_mode',b.offload_mode,'benchmark_type',b.benchmark_type,
    'recipe_fingerprint',j->'recipe_fingerprint','metrics',b.metrics,
    'trace_replay_id',b.trace_replay_id,'profile_gz_sha256',th,
    'server_log_id',b.server_log_id,'server_log_sha256',lh);
END $$;
CREATE FUNCTION ixobs.capture() RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE n integer; want integer; oid bigint; a jsonb; b jsonb;
BEGIN
  IF TG_OP='DELETE' THEN n=OLD.conc; oid=OLD.id; ELSE n=NEW.conc; oid=NEW.id; END IF;
  SELECT conc INTO want FROM ixobs.settings;
  IF want IS NOT NULL AND n!=want THEN RETURN NULL; END IF;
  IF TG_OP!='INSERT' THEN a=ixobs.stamp(OLD); END IF;
  IF TG_OP!='DELETE' THEN b=ixobs.stamp(NEW); END IF;
  INSERT INTO ixobs.events(tx,op,point_id,conc,old_state,new_state,query)
   VALUES(txid_current(),TG_OP,oid,n,a,b,left(regexp_replace(trim(current_query()),'\s+',' ','g'),240));
  RETURN NULL;
END $$;
CREATE TRIGGER ixobs_capture AFTER INSERT OR UPDATE OR DELETE ON public.benchmark_results
 FOR EACH ROW EXECUTE FUNCTION ixobs.capture();
