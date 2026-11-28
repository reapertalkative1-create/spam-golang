"""Disposable API database for stop/restart regressions; never contacts Telegram."""
import asyncio
import os
from pathlib import Path
from types import SimpleNamespace
import uuid
import sys
APP=Path(__file__).resolve().parents[2]/'build/oneclick/app'
sys.path[:0]=[str(APP/'apps/api'),str(APP/'workers/telegram-worker')]
import pytest
from cryptography.fernet import Fernet
from fastapi.testclient import TestClient
from app.config import Settings
from app.db import Base, make_engine, make_sessionmaker
from app.main import create_app
from app.models import Role, User, TelegramAccount
from app.security import hash_password
from app.types import utcnow
from datetime import timedelta


def run_db(settings, function):
    async def go():
        engine = make_engine(settings.database_url)
        try:
            async with make_sessionmaker(engine)() as db:
                result = await function(db)
                await db.commit()
                return result
        finally:
            await engine.dispose()
    return asyncio.run(go())


@pytest.fixture(params=['sqlite', 'postgres'])
def queue_env(request, tmp_path):
    url = f'sqlite+aiosqlite:///{tmp_path / "queue.db"}'
    if request.param == 'postgres':
        url = os.environ.get('TFCC_TEST_DATABASE_URL')
        if not url:
            pytest.skip('TFCC_TEST_DATABASE_URL not configured')
    settings = Settings(database_url=url, env='development', secret_key='x'*32,
        session_encryption_key=Fernet.generate_key().decode(), cookie_secure=False,
        worker_sweep_interval_seconds=0, media_dir=str(tmp_path/'media'))
    async def reset():
        engine = make_engine(url)
        try:
            async with engine.begin() as connection:
                await connection.run_sync(Base.metadata.drop_all)
                await connection.run_sync(Base.metadata.create_all)
        finally:
            await engine.dispose()
    asyncio.run(reset())
    async def seed(db):
        db.add(User(username='queueadmin', password_hash=hash_password('Queue-Test-Password-123'),
                    role=Role.ADMIN, is_active=True))
    run_db(settings, seed)
    with TestClient(create_app(settings), base_url='http://testserver') as client:
        login = client.post('/api/auth/login', json={'username':'queueadmin','password':'Queue-Test-Password-123'})
        headers = {'X-CSRF-Token':login.json()['csrf_token']}
        worker = client.post('/api/workers', headers=headers, json={'name':'testworker','platform':'linux'}).json()
        wh = {'Authorization':'Bearer '+worker['credential']}
        assert client.post('/api/worker/v1/register', headers=wh,
            json={'platform':'linux','version':'test','hostname':'fixture'}).status_code == 200
        ids = []
        async def accounts(db):
            for i in range(3):
                account = TelegramAccount(name=f'sender{i}', name_key=f'sender{i}',
                    auth_state='authorized', desired_state='running', session_ciphertext='synthetic-fixture',
                    assigned_worker_id=uuid.UUID(worker['id']), lease_worker_id=uuid.UUID(worker['id']),
                    lease_expires_at=utcnow()+timedelta(hours=1), lease_epoch=1)
                db.add(account)
                await db.flush()
                ids.append(str(account.id))
        run_db(settings, accounts)
        yield SimpleNamespace(client=client, headers=headers, wh=wh, ids=ids, settings=settings)
