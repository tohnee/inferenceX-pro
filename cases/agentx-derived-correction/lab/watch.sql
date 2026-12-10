-- Observe row-level effects independently of the correction journal.
CREATE SCHEMA ixwatch;
CREATE TABLE ixwatch.phase (name text NOT NULL);
INSERT INTO ixwatch.phase VALUES ('pristine');
CREATE TABLE ixwatch.events (
    seq bigint GENERATED ALWAYS AS IDENTITY, phase text, tx bigint, id bigint,
    op text, fields text[], same_other_columns boolean, statement text
);
CREATE FUNCTION ixwatch.capture() RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE a jsonb; b jsonb; changed text[];
BEGIN
    IF TG_OP!='INSERT' THEN a=to_jsonb(OLD); END IF;
    IF TG_OP!='DELETE' THEN b=to_jsonb(NEW); END IF;
    SELECT array(select key
        from jsonb_object_keys(coalesce(a->'metrics','{}') || coalesce(b->'metrics','{}')) k(key)
        where a->'metrics'->key is distinct from b->'metrics'->key
        order by key collate "C") INTO changed;
    INSERT INTO ixwatch.events (phase,tx,id,op,fields,same_other_columns,statement)
    SELECT name,txid_current(),coalesce((a->>'id')::bigint,(b->>'id')::bigint),TG_OP,
        changed, (a-'metrics') IS NOT DISTINCT FROM (b-'metrics'),
        left(regexp_replace(trim(current_query()),'\s+',' ','g'),8192) FROM ixwatch.phase;
    RETURN NULL;
END $$;
CREATE TRIGGER ixwatch_capture AFTER INSERT OR UPDATE OR DELETE ON benchmark_results
    FOR EACH ROW EXECUTE FUNCTION ixwatch.capture();
