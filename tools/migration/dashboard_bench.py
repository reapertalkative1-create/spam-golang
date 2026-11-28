"""Run the same synthetic authenticated read workload in two fresh API processes."""
import argparse
import asyncio
import hashlib
import json
import os
from pathlib import Path
import secrets
import statistics
import subprocess
import sys
import tempfile
import threading
import time
import uuid

import asyncpg
import httpx
import psutil
from compat import free_port, migrated_database

ROOT=Path(__file__).resolve().parents[2]
PYAPI=ROOT/'build/go-compat/app/apps/api'

async def seed(url, token):
    sys.path.insert(0,str(PYAPI))
    from app.db import make_engine, make_sessionmaker
    from app.models import TelegramAccount
    from sqlalchemy import insert
    db=await asyncpg.connect(url)
    uid=uuid.uuid4()
    try:
        await db.execute("""INSERT INTO users(id,username,password_hash,role,is_active,failed_login_count,created_at,updated_at)
            VALUES($1,'fixture','disabled','admin',true,0,now(),now())""",uid)
        await db.execute("""INSERT INTO web_sessions(id,user_id,token_hash,csrf_token,created_at,last_seen_at,expires_at)
            VALUES($1,$2,$3,$4,now(),now(),now()+ interval '1 day')""",uuid.uuid4(),uid,hashlib.sha256(token.encode()).hexdigest(),secrets.token_hex(24))
        await db.execute("""INSERT INTO workers(id,name,name_key,platform,credential_hash,credential_issued_at,status,health,created_at,updated_at)
            SELECT gen_random_uuid(),'fixture'||n,'fixture'||n,'linux',repeat('x',64),now(),'offline','ok',now(),now()
            FROM generate_series(1,20) n""")
        await db.execute("""INSERT INTO audit_logs(occurred_at,action) SELECT now()-n*interval '1 second','job.fixture'
            FROM generate_series(1,1000) n""")
    finally:
        await db.close()
    engine=make_engine(url.replace('postgresql:','postgresql+asyncpg:'))
    try:
        async with make_sessionmaker(engine)() as db:
            await db.execute(insert(TelegramAccount),[{'name':'bench'+str(i),'name_key':'bench'+str(i),
                'auth_state':'authorized','session_ciphertext':'x'*1024} for i in range(1000)])
            await db.commit()
    finally:
        await engine.dispose()

async def count_connections(url):
    db=await asyncpg.connect(url)
    try:
        return await db.fetchval("SELECT count(*) FROM pg_stat_activity WHERE datname=current_database() AND pid<>pg_backend_pid()")
    finally:
        await db.close()

def run(binary,url,port,token,seconds,directory):
    is_go=binary is not None
    label='go' if is_go else 'python'
    command=[binary,'-listen',f'127.0.0.1:{port}','-sample-interval','1s'] if is_go else [
        sys.executable,'-m','uvicorn','app.main:app','--port',str(port),'--no-access-log']
    env={**os.environ,'TFCC_DATABASE_URL':url if is_go else url.replace('postgresql:','postgresql+asyncpg:'),
        'TFCC_WORKER_SWEEP_INTERVAL_SECONDS':'0','PYTHONPATH':str(PYAPI)}
    env.pop('DEVYN_LEGACY_ORIGIN',None)
    log=directory/(label+'.log')
    with log.open('wb') as file:
        start=time.monotonic()
        process=subprocess.Popen(command,env=env,stdout=file,stderr=file)
    p=psutil.Process(process.pid)
    samples=[]
    latencies=[]
    done=threading.Event()
    paths=['/api/dashboard/summary','/api/workers','/api/queue/metrics','/api/events/recent','/api/jobs']
    try:
        with httpx.Client(base_url=f'http://127.0.0.1:{port}',trust_env=False,timeout=5) as client:
            while True:
                try:
                    health=client.get('/health/ready')
                    if health.status_code==200:break
                except httpx.RequestError:pass
                if process.poll() is not None or time.monotonic()-start>25:raise RuntimeError(label+' startup failed')
                time.sleep(.02)
            startup_ms=(time.monotonic()-start)*1000
            startup_rss=p.memory_info().rss
            time.sleep(1)
            idle=p.memory_info().rss
            client.cookies.set('tfcc_session',token)
            def watch():
                p.cpu_percent()
                while not done.wait(.25):
                    samples.append((p.memory_info().rss,p.cpu_percent()))
            observer=threading.Thread(target=watch)
            observer.start()
            try:
                end=time.monotonic()+seconds
                while time.monotonic()<end:
                    target=paths[len(latencies)%len(paths)]
                    before=time.monotonic()
                    response=client.get(target)
                    response.raise_for_status()
                    elapsed=time.monotonic()-before
                    latencies.append(elapsed*1000)
                    time.sleep(max(0,.05-elapsed))
                connections=asyncio.run(count_connections(url))
            finally:
                done.set()
                observer.join()
    finally:
        stop=time.monotonic()
        process.terminate()
        process.wait(timeout=15)
    stop_ms=(time.monotonic()-stop)*1000
    memory,cpu=zip(*samples)
    latency=sorted(latencies)
    go_samples=[]
    if is_go:
        go_samples=[json.loads(l) for l in log.read_text().splitlines() if '"msg":"resource_sample"' in l]
    return {'seconds':seconds,'requests':len(latencies),'startup_ms':round(startup_ms,2),'stop_ms':round(stop_ms,2),
        'rss_start':startup_rss,'rss_idle':idle,'rss_mean':round(statistics.mean(memory)),'rss_peak_sampled':max(memory),
        'rss_delta':memory[-1]-memory[0],'cpu_mean_pct':round(statistics.mean(cpu),2),'cpu_peak_sampled_pct':max(cpu),
        'latency_ms_p50_p95_p99':[round(latency[int((len(latency)-1)*f)],3) for f in (.5,.95,.99)],
        'db_connections_at_end':connections,'goroutines_sampled_range':[
            min(v['goroutines'] for v in go_samples),max(v['goroutines'] for v in go_samples)] if go_samples else None,
        'api_processes':1}

if __name__=='__main__':
    arg=argparse.ArgumentParser()
    arg.add_argument('binary',type=Path)
    arg.add_argument('--seconds',type=int,default=60)
    opt=arg.parse_args()
    if opt.seconds<5:arg.error('--seconds must be at least 5')
    token=secrets.token_urlsafe(32)
    with migrated_database() as database, tempfile.TemporaryDirectory() as tmp:
        asyncio.run(seed(database,token))
        port=free_port()
        result={name:run(command,database,port,token,opt.seconds,Path(tmp))
            for name,command in [('python',None),('go',opt.binary.resolve())]}
    print(json.dumps(result,indent=2))
