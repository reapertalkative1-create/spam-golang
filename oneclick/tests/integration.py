"""Auto-provision admin + worker; on Windows use the downloaded private PostgreSQL, not a service."""
import asyncio
import json
import os
from pathlib import Path
import secrets
import subprocess
import sys
import tempfile
import time
import httpx

ROOT=Path(__file__).resolve().parents[2]/'build/oneclick/app'
sys.path[:0]=[str(ROOT/'deploy/oneclick'),str(ROOT/'deploy/windows-full'),str(ROOT/'apps/api'),str(ROOT/'workers/telegram-worker')]
import launcher as base
import portable_pg
from database import provision

with tempfile.TemporaryDirectory(prefix='devyn-oneclick-') as temporary:
    base.STATE=Path(temporary)
    cfg=base.new_config('https://app.pages.dev','https://api.example.com',portable_pg.free_port(),18789)
    owned=False;api=worker=None
    try:
        if os.name=='nt':
            admin=portable_pg.initialize(base.STATE,cfg['pg_port'])
            owned=True
            # Restarting must preserve the initialized data and generated admin password.
            again=portable_pg.initialize(base.STATE,cfg['pg_port'])
            assert admin==again
        else:
            cfg['pg_port']=5432;admin={'user':'postgres','password':os.environ['PGPASSWORD']}
        asyncio.run(provision(cfg,admin['user'],admin['password']))
        env=base.api_env(cfg)
        env['PYTHONPATH']=os.pathsep.join([str(ROOT/'apps/api'),str(ROOT/'workers/telegram-worker')])
        subprocess.run([sys.executable,'-m','alembic','upgrade','head'],cwd=ROOT,env=env,check=True)
        pw='Test-Auto-'+secrets.token_hex(12)
        state=base.STATE/'worker.json'
        request={'username':'installeradmin','password':pw,'platform':'windows' if os.name=='nt' else 'linux','worker_state':str(state)}
        def bootstrap(data,check=True):
            return subprocess.run([sys.executable,str(ROOT/'deploy/oneclick/accounts.py')],input=json.dumps(data),
                                  text=True,cwd=ROOT,env=env,check=check)
        bootstrap(request);before=state.read_bytes();bootstrap(request)
        assert state.read_bytes()==before,'Rerun rotated the worker token'
        bad=dict(request,password='A-Different-Password-123')
        assert bootstrap(bad,check=False).returncode!=0
        assert state.read_bytes()==before
        api=subprocess.Popen([sys.executable,'-m','uvicorn','app.main:app','--host','127.0.0.1','--port','18789'],cwd=ROOT,env=env)
        with httpx.Client(base_url='http://127.0.0.1:18789',trust_env=False,timeout=10) as client:
            for _ in range(60):
                try:
                    if client.get('/health/ready').status_code==200:break
                except httpx.HTTPError:pass
                time.sleep(.5)
            else:raise AssertionError('API not ready')
            login=client.post('/api/auth/login',json={'username':'installeradmin','password':pw})
            assert login.status_code==200,login.text
            headers={'Cookie':login.headers['set-cookie'].split(';',1)[0]}
            saved=json.loads(before)
            wenv=base.worker_env(cfg,saved['credential']);wenv['PYTHONPATH']=env['PYTHONPATH']
            worker=subprocess.Popen([sys.executable,'-m','worker.main','run'],cwd=ROOT,env=wenv,
                creationflags=subprocess.CREATE_NEW_PROCESS_GROUP if os.name=='nt' else 0)
            for _ in range(60):
                reply=client.get('/api/workers',headers=headers)
                assert reply.status_code==200,reply.text
                rows=reply.json()['items']
                if any(row['id']==saved['id'] and row['status']=='online' for row in rows):break
                time.sleep(.5)
            else:raise AssertionError('Auto-created worker not Online')
            assert len(rows)==1,'Installer duplicated the worker'
            print('PASS: auto database + admin + worker; rerun preserves data/credentials; wrong admin password rejected; worker Online.')
    finally:
        base.stop_process(worker)
        if api:
            api.terminate();api.wait(timeout=45)
        if owned:portable_pg.stop(base.STATE)
