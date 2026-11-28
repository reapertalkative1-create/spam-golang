"""Create the initial administrator and local worker, preserving credentials on rerun."""
import asyncio
import json
import os
from pathlib import Path
import sys
from sqlalchemy import select
from app.config import get_settings
from app.db import make_engine, make_sessionmaker
from app.models import AuditLog, Role, User, Worker
from app.schemas import normalize_username
from app.security import hash_password, verify_password, validate_password_policy
from app.services.workers import create_worker, credential_matches, parse_credential_worker_id, rotate_credential, effective_status
from app.types import utcnow


def save_private(path, value):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix('.tmp')
    fd = os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, 'w', encoding='utf-8') as stream:
        json.dump(value, stream)
    os.replace(temporary, path)
    if os.name != 'nt': path.chmod(0o600)


async def provision(request):
    username = normalize_username(request['username'])
    password = request['password']
    platform = request['platform']
    if platform not in {'linux', 'windows'}: raise ValueError('He dieu hanh khong hop le.')
    problem = validate_password_policy(password, username)
    if problem: raise ValueError(problem)
    state_path = Path(request['worker_state'])
    credential = request.get('existing_credential', '')
    if state_path.exists():
        credential = json.loads(state_path.read_text(encoding='utf-8-sig')).get('credential', '')
    engine = make_engine(get_settings().database_url)
    try:
        async with make_sessionmaker(engine)() as db:
            user = (await db.execute(select(User).where(User.username == username))).scalar_one_or_none()
            if user is not None:
                if user.role != Role.ADMIN or not user.is_active or not verify_password(user.password_hash, password):
                    raise ValueError('Tai khoan quan tri hien tai hoac mat khau khong dung. Khong doi mat khau cu.')
            else:
                another = (await db.execute(select(User.id).where(User.role == Role.ADMIN).limit(1))).scalar_one_or_none()
                if another is not None:
                    raise ValueError('Da co admin. Hay nhap tai khoan va mat khau quan tri hien tai de cap nhat.')
                user = User(username=username, password_hash=hash_password(password), role=Role.ADMIN)
                db.add(user); await db.flush()
                db.add(AuditLog(actor_username='installer', action='user.create', target_type='user',
                                target_id=str(user.id), details={'username': username, 'role':'admin'}))
            wid = parse_credential_worker_id(credential)
            worker = await db.get(Worker, wid) if wid else None
            if worker is not None:
                if worker.platform != platform or worker.revoked_at is not None:
                    raise ValueError('Worker cu da bi thu hoi hoac sai he dieu hanh. Kiem tra dashboard.')
                if not credential_matches(worker, credential, utcnow()):
                    credential = rotate_credential(worker, 0)
            else:
                name = 'DEVYN-Auto-' + platform
                worker = (await db.execute(select(Worker).where(Worker.name_key == name.lower()))).scalar_one_or_none()
                if worker is not None:
                    if worker.revoked_at is not None or worker.platform != platform:
                        raise ValueError('Worker tu dong da bi thu hoi hoac sai he dieu hanh. Kiem tra tren dashboard.')
                    credential = rotate_credential(worker, 0)
                else:
                    worker, credential = create_worker(db, name, platform, user.id)
                await db.flush()
                db.add(AuditLog(actor_username=username, action='worker.installer_configured', target_type='worker',
                                target_id=str(worker.id), details={'platform':platform}))
            await db.commit()
            save_private(state_path, {'credential':credential, 'id':str(worker.id)})
            return str(worker.id)
    finally:
        await engine.dispose()



async def wait_online(request):
    saved = json.loads(Path(request['worker_state']).read_text())
    wid = parse_credential_worker_id(saved['credential'])
    engine = make_engine(get_settings().database_url)
    try:
        for _ in range(60):
            async with make_sessionmaker(engine)() as db:
                worker = await db.get(Worker, wid)
                if worker and effective_status(worker, utcnow(), 60) in {'online', 'degraded'}:
                    print('Worker da ket noi Online.')
                    return
            await asyncio.sleep(1)
        raise ValueError('Worker chua Online. Kiem tra log worker truoc khi chay cum.')
    finally:
        await engine.dispose()

if __name__ == '__main__':
    try:
        request=json.load(sys.stdin)
        if '--wait-online' in sys.argv:
            asyncio.run(wait_online(request))
        else:
            wid = asyncio.run(provision(request))
            print('Admin va worker da san sang. Worker ID: ' + wid)
    except Exception as exc:
        print(str(exc) if isinstance(exc, ValueError) else type(exc).__name__, file=sys.stderr)
        raise SystemExit(1)
