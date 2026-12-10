"""Two real CI writers contend for a slot. A SQL barrier holds the trace enrichment transaction open until the second upsert blocks."""
import concurrent.futures,subprocess,tempfile,time

def race(r,out):
    db='race'
    point='439242'
    subprocess.run(['createdb','-T','seed',db],check=True)
    r.migrate(db)
    sql=lambda s:r.query(db,s)
    sql((r.ROOT/'history/observe.sql').read_text()+"""
    create function ixobs.pause() returns trigger language plpgsql as $$
    begin perform pg_advisory_xact_lock(721013); return null; end $$;
    create trigger z_pause after update of trace_replay_id on benchmark_results for each row execute function ixobs.pause();""")
    holder=subprocess.Popen(['psql','-XAtq','-d',db,'-v','ON_ERROR_STOP=1'],stdin=subprocess.PIPE,stdout=subprocess.PIPE,text=True)
    def call(which):
        with tempfile.TemporaryDirectory(dir=r.W) as folder:
            return r.run(db,point,which,'app',r.Path(folder))
    def poll(query):
        stop=time.monotonic()+60
        while time.monotonic()<stop:
            answer=sql(query).decode()
            if answer:return answer
            time.sleep(.12)
        raise TimeoutError('missing competing writer')
    with concurrent.futures.ThreadPoolExecutor(2) as pool:
        try:
            holder.stdin.write("begin;do $$begin perform pg_advisory_xact_lock(721013);end$$; select 'ready';\n")
            holder.stdin.flush()
            assert holder.stdout.readline().strip()=='ready'
            b=pool.submit(call,'B')
            pid=int(poll("select pid from pg_locks where locktype='advisory' and objid=721013 and not granted"))
            a=pool.submit(call,'B')
            stmt=poll(f"""select left(regexp_replace(query,'\\s+',' ','g'),170) from pg_stat_activity
                         where {pid}=any(pg_blocking_pids(pid)) and datname='race'""")
        finally:
            holder.communicate('commit;\n',timeout=10)
        stages=[b.result(),a.result()]
    events=r.j(db,'select json_agg(x order by seq) from ixobs.events x')
    ref=r.catalog(point);cache={}
    def classify(row):return r.classify(row,db,ref,cache)
    for e in events:
        for key in ('old_state','new_state'):e[key]=classify(e[key])
    final=classify(r.j(db,'select ixobs.stamp(t) from benchmark_results t'))
    r.save(out/'race.json',dict(point=point,blocked_statement=stmt,events=events,writers=stages,final=final))
    print('race',stmt,final['sources'])

