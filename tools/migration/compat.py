"""Exercise Go, Python, native sessions and WebSocket on a disposable 0022 DB.

Use only TFCC_TEST_DATABASE_URL. Creates a new test database and drops only that database at the end.
"""
from contextlib import contextmanager
from urllib.parse import urlsplit,urlunsplit
from cryptography.fernet import Fernet
import asyncio
import json
import os
from pathlib import Path
import secrets
import socket
import subprocess
import sys
import time
import tempfile
import uuid
from datetime import datetime

import asyncpg
import httpx
from argon2 import PasswordHasher
from websockets.sync.client import connect

root=Path(os.environ.get('DEVYN_TEST_BUNDLE', Path(__file__).resolve().parents[2])).resolve()
sys.path.insert(0,str(root/'build/go-compat/app/apps/api'))
admin_url=os.environ['TFCC_TEST_DATABASE_URL'].replace('postgresql+asyncpg://','postgresql://')
password=secrets.token_urlsafe(20)
suffix=secrets.token_hex(5)
def free_port():
    with socket.socket() as s:
        s.bind(('127.0.0.1',0))
        return s.getsockname()[1]

async def record_event(url):
    db=await asyncpg.connect(url)
    try:
        await db.execute("INSERT INTO audit_logs(occurred_at,action) VALUES(now(),'job.test_stream')")
    finally:
        await db.close()

async def fixture(url):
    db=await asyncpg.connect(url)
    try:
        await db.execute((root/'backend-go/migrations/001_target_review.sql').read_text(encoding='utf-8'))
        await db.execute("""INSERT INTO workers(id,name,name_key,platform,credential_hash,credential_issued_at,
            status,health,created_at,updated_at,last_heartbeat_at)
            VALUES ($1,$2,$2,'linux',$3,now(),'online','ok',now(),now(),now())""",
            uuid.uuid4(),'worker'+suffix,'x'*64)
        for role in ('admin','operator'):
            await db.execute('INSERT INTO users(id,username,password_hash,role,is_active,failed_login_count,created_at,updated_at) VALUES($1,$2,$3,$4,true,0,now(),now())',uuid.uuid4(),role+suffix,PasswordHasher().hash(password),role)
    finally:
        await db.close()

def wait(port, proc):
    deadline=time.monotonic()+30
    with httpx.Client(trust_env=False,timeout=1) as c:
        while time.monotonic()<deadline:
            if proc.poll() is not None: raise RuntimeError('server exited')
            try:
                if c.get(f'http://127.0.0.1:{port}/health/ready').status_code==200:return
            except httpx.HTTPError:pass
            time.sleep(.03)
    raise RuntimeError('server startup timeout')

def normalize(obj):
    if isinstance(obj,list):return [normalize(v) for v in obj]
    if isinstance(obj,dict):return {k:normalize(v) for k,v in obj.items()}
    if isinstance(obj,str) and 'T' in obj:
        try:return datetime.fromisoformat(obj)
        except ValueError:pass
    return obj

@contextmanager
def empty_database():
    name='devyn_test_'+uuid.uuid4().hex
    parsed=urlsplit(admin_url)
    url=urlunsplit(parsed._replace(path='/'+name))
    async def provision(create):
        db=await asyncpg.connect(admin_url)
        try:
            # The SQL identifier only contains an internal UUID and a fixed prefix.
            await db.execute(('CREATE' if create else 'DROP')+' DATABASE '+name)
        finally:
            await db.close()
    asyncio.run(provision(True))
    try:
        yield url
    finally:
        asyncio.run(provision(False))


@contextmanager
def migrated_database():
    with empty_database() as url:
        app=root/'build/go-compat/app'
        env={**os.environ,'PYTHONPATH':str(app/'apps/api'),
             'TFCC_DATABASE_URL':url.replace('postgresql:','postgresql+asyncpg:')}
        subprocess.run([sys.executable,'-m','alembic','upgrade','head'],env=env,cwd=app,check=True)
        yield url


@contextmanager
def servers(url, media_dir, key_file=None):
    python_port = free_port()
    py = f'http://127.0.0.1:{python_port}'
    env={**os.environ,'TFCC_DATABASE_URL':url.replace('postgresql://','postgresql+asyncpg://'),
         'TFCC_MEDIA_DIR':media_dir,'TFCC_COOKIE_SECURE':'false','TFCC_WORKER_SWEEP_INTERVAL_SECONDS':'0',
         'TFCC_SESSION_ENCRYPTION_KEY_FILE':str(key_file) if key_file else '',
         'TFCC_SESSION_ENCRYPTION_KEY':'' if key_file else Fernet.generate_key().decode(),
         'PYTHONPATH':str(root/'build/go-compat/app/apps/api')}
    processes=[]
    try:
        processes.append(subprocess.Popen([sys.executable,'-m','uvicorn','app.main:app','--port',str(python_port)],env=env,stdout=subprocess.DEVNULL))
        wait(python_port, processes[-1])
        go_port = free_port()
        go = f'http://127.0.0.1:{go_port}'
        processes.append(subprocess.Popen([sys.argv[1],'-listen',f'127.0.0.1:{go_port}'],env={**env,'DEVYN_LEGACY_ORIGIN':py}))
        wait(go_port,processes[-1])
        yield py, go
    finally:
        for p in reversed(processes):
            p.terminate();p.wait(timeout=15)


def main(url,media_dir):
    asyncio.run(fixture(url))
    with servers(url,media_dir) as (py,go):
        with httpx.Client(trust_env=False) as client:
            assert client.get(go+'/api/auth/me').status_code==401
            assert client.get(go+'/debug/pprof/').status_code==404
            for role in ('admin','operator'):
                login=client.post(go+'/api/auth/login',json={'username':role+suffix,'password':password})
                assert login.status_code==200,login.status_code
                auth=login.json()
                for path in ['/api/auth/me','/api/jobs','/api/queue/metrics','/api/users/'+auth['user']['id'],'/api/users?q='+suffix,'/api/audit?page_size=3']:
                    a,b=client.get(py+path),client.get(go+path)
                    expected=403 if role=='operator' and path.startswith(('/api/users','/api/audit')) else 200
                    assert a.status_code==b.status_code==expected,(path,a.status_code,b.status_code)
                    if expected==200:assert normalize(a.json())==normalize(b.json()),path
                workers=client.get(go+'/api/workers',params={'q':suffix}).json()
                assert workers['total']==1,workers
                worker_id=workers['items'][0]['id']
                for path in ('/api/workers?q='+suffix, '/api/workers/'+worker_id, '/api/workers?status=offline',
                             '/api/account-groups'):
                    a,b=client.get(py+path),client.get(go+path)
                    assert a.status_code==b.status_code==200 and normalize(a.json())==normalize(b.json()),path
                h={'X-CSRF-Token':auth['csrf_token']}
                settings='/api/settings/telegram-api'
                if role=='admin':
                    for origin,other in ((py,go),(go,py)):
                        config={'api_id':123456,'api_hash':secrets.token_hex(16)}
                        stored=client.put(origin+settings,headers=h,json=config)
                        assert stored.status_code==200,stored.status_code
                        assert 'api_hash' not in stored.json()
                        view=client.get(other+settings)
                        assert view.status_code==200 and normalize(stored.json())==normalize(view.json())
                    created=client.post(go+'/api/account-groups',headers=h,json={'name':'A Straße '+suffix})
                    assert created.status_code==201,created.text
                    gid=created.json()['id']
                    assert client.post(py+'/api/account-groups',headers=h,json={'name':'A STRASSE '+suffix}).status_code==409
                    renamed=client.patch(go+'/api/account-groups/'+gid,headers=h,json={'name':'  Nhóm   '+suffix})
                    assert renamed.json()=={'id':gid,'name':'Nhóm '+suffix}
                    assert client.delete(go+'/api/account-groups/'+gid,headers=h).json()=={'accounts_kept':0}
                else:
                    assert client.get(go+settings).status_code==403
                    assert client.post(go+'/api/account-groups',headers=h,json={'name':'test'}).status_code==403
                assert client.post(go+'/api/auth/logout-others',headers=h).json()=={'revoked':0}
                left=client.get(py+'/api/dashboard/summary').json()
                right=client.get(go+'/api/dashboard/summary').json()
                for payload in (left,right):payload.pop('server_time')
                assert normalize(left)==normalize(right),'summary'
                from media_check import check as media
                media(client,go,py,auth,url,media_dir,role)
                from review_check import check
                check(client,go,auth,role,url)
                from worker_admin_check import check as worker_admin
                worker_admin(client,go,py,auth,role)
                if role=='admin':
                    from user_check import check as users
                    users(client,go,py,auth)
                    from restart_check import check as restart
                    restart(client,go,auth,url)
                token=client.cookies['tfcc_session']
                with connect(go.replace('http:','ws:')+'/api/ws/events',origin=go,
                             additional_headers={'Cookie':'tfcc_session='+token},open_timeout=5) as ws:
                    hello=json.loads(ws.recv(timeout=5))
                    assert hello['type']=='hello' and hello['role']==role
                    asyncio.run(record_event(url))
                    event=json.loads(ws.recv(timeout=5))
                    assert any(e['action']=='job.test_stream' for e in event['events'])
                    assert not any(e['action'].startswith('auth.') for e in event['events']) if role=='operator' else True
                assert client.post(go+'/api/auth/logout').status_code==403
                assert client.post(go+'/api/auth/logout',headers={'X-CSRF-Token':auth['csrf_token']}).status_code==204
                assert client.get(py+'/api/auth/me',headers={'Cookie':'tfcc_session='+token}).status_code==401
        # A Python-issued session must also authorize the Go endpoints.
            legacy=client.post(py+'/api/auth/login',json={'username':'operator'+suffix,'password':password}).json()
            assert client.get(go+'/api/auth/me').json()['csrf_token']==legacy['csrf_token']
            # Unknown usernames and a bad password share the same error code.
            for name in ('missing'+suffix,'operator'+suffix):
                bad=client.post(go+'/api/auth/login',json={'username':name,'password':'wrong'})
                assert bad.status_code==401,bad.text
        print('PASS synthetic login, roles, native queries, WS upgrade/hello, consent/revoke/revision, CSRF, cross-runtime revocation')

if __name__=='__main__':
    with migrated_database() as fixture_url, tempfile.TemporaryDirectory() as media_dir:
        main(fixture_url,media_dir)
