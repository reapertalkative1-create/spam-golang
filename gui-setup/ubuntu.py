"""Provision a separate Ubuntu 24.04 preview instance from the desktop wizard."""
import base64
import fcntl
import hashlib
import json
import os
from pathlib import Path
import pwd
import re
import secrets
import shutil
import socket
import subprocess
import sys
import time
import urllib.request

USER = 'devyngopreview'
APP = Path('/opt/devyn-go-preview')
CONF = Path('/etc/devyn-go-preview')
DATA = Path('/var/lib/devyn-go-preview')
UNITS = Path('/etc/systemd/system')
NAMES = ('companion', 'api', 'worker', 'tunnel')
SOURCE = Path(__file__).resolve().parents[2]
CF_SHA = '97bb3b02d23a5980fc9c15a1a270e692da1923f103f920d5b16d4931d5ab55e7'


def run(*args, **options):
    return subprocess.run(list(map(str, args)), check=True, **options)


def private_file(path, content):
    tmp = path.with_suffix('.new')
    with tmp.open('w', encoding='utf-8') as output:
        output.write(content)
    os.replace(tmp, path)


def pg(sql):
    return run('runuser', '-u', 'postgres', '--', 'psql', '-XAt', '-v', 'ON_ERROR_STOP=1',
               input=sql, capture_output=True, text=True).stdout.strip()


def unit(name, command, envfile=None):
    deps = {'api':'devyn-go-preview-companion.service', 'worker':'devyn-go-preview-api.service',
            'tunnel':'devyn-go-preview-api.service', 'companion':'postgresql.service'}
    return f"""[Unit]
Description=DEVYN GO preview {name}
After=network.target {deps[name]}

[Service]
User={USER}
WorkingDirectory={DATA}
{f'EnvironmentFile={CONF}/{envfile}' if envfile else ''}
ExecStart={command}
Restart=always
RestartSec=5
TimeoutStopSec=45
UMask=0077
NoNewPrivileges=true
ProtectSystem=strict
ProtectHome=true
ReadWritePaths={DATA}
PrivateTmp=true

[Install]
WantedBy=multi-user.target
"""


def cloudflared():
    binary = APP/'cloudflared'
    if binary.exists():
        with binary.open('rb') as existing:
            if hashlib.file_digest(existing, 'sha256').hexdigest() == CF_SHA:
                return
    tmp = APP/'cloudflared.part'
    url = 'https://github.com/cloudflare/cloudflared/releases/download/2026.11.1/cloudflared-linux-amd64'
    try:
        with urllib.request.urlopen(url, timeout=60) as resp, tmp.open('wb') as out:
            shutil.copyfileobj(resp, out)
        with tmp.open('rb') as downloaded:
            if hashlib.file_digest(downloaded,'sha256').hexdigest() != CF_SHA:
                raise ValueError('Tệp Cloudflare tải về không đúng checksum.')
        os.replace(tmp, binary)
    finally:
        tmp.unlink(missing_ok=True)
    binary.chmod(0o755)


def install(values):
    os.umask(0o077)
    if os.geteuid() != 0 or os.uname().machine != 'x86_64':
        raise ValueError('Bộ cài cần VPS Ubuntu 24.04 x64 và quyền sudo.')
    if values.get('token'):
        if not re.fullmatch(r'[A-Za-z0-9+/=_-]{20,8192}', values['token']) or not re.fullmatch(
            r'https://(?:[a-zA-Z0-9-]+\.)+[a-zA-Z0-9-]+', values['dashboard']
        ):
            raise ValueError('Địa chỉ web hoặc mã Cloudflare Tunnel không hợp lệ.')
    elif values.get('dashboard') != 'http://localhost:8788':
        raise ValueError('Chế độ cục bộ chỉ dùng địa chỉ localhost.')
    if not re.fullmatch('[a-f0-9]{32}',values.get('install_id','')):
        raise ValueError('Mã nhận dạng bộ cài không hợp lệ.')
    if (CONF/'installed').exists():
        identity=json.loads((CONF/'identity.json').read_text())
        run('systemctl', 'is-active', '--quiet', *(f'devyn-go-preview-{n}' for n in NAMES if n!='tunnel' or values.get('token')))
        print('DEVYN_SETUP_ID='+identity['id'], flush=True)
        return
    state = CONF/'identity.json'
    if not state.exists():
        reserved = [APP, DATA, CONF, *(UNITS/f'devyn-go-preview-{name}.service' for name in NAMES)]
        if any(p.exists() for p in reserved):
            raise ValueError('Thư mục hoặc dịch vụ thử nghiệm đã tồn tại. Bộ cài đã giữ nguyên dữ liệu.')
    for port in (8788,18787):
        with socket.socket() as sock:
            sock.bind(('127.0.0.1',port))
    print('Đang cài PostgreSQL và Python trên VPS…', flush=True)
    run('apt-get','update')
    run('apt-get','install','-y','python3-venv','postgresql','postgresql-client','ca-certificates')
    run('systemctl','enable','--now','postgresql')
    if not state.exists():
        try:
            pwd.getpwnam(USER)
        except KeyError:
            pass
        else:
            raise ValueError('Tài khoản hệ thống của bản thử đã tồn tại.')
        if pg(f"SELECT 1 FROM pg_roles WHERE rolname='{USER}'") or pg(f"SELECT 1 FROM pg_database WHERE datname='{USER}'"):
            raise ValueError('Tên database thử nghiệm đã được dùng. Hãy chọn VPS sạch.')
        CONF.mkdir(mode=0o700)
        private_file(state, json.dumps(dict(id=values['install_id'], secret=secrets.token_hex(32), key=base64.urlsafe_b64encode(os.urandom(32)).decode())))
    identity = json.loads(state.read_text())
    try:
        user = pwd.getpwnam(USER)
    except KeyError:
        run('useradd','--system','--home-dir',DATA,'--no-create-home','--shell','/usr/sbin/nologin',USER)
        user = pwd.getpwnam(USER)
    for folder in (DATA, DATA/'media'):
        folder.mkdir(exist_ok=True)
        os.chown(folder, user.pw_uid, user.pw_gid)
    if not pg(f"SELECT 1 FROM pg_roles WHERE rolname='{USER}'"):
        pg(f'CREATE ROLE {USER} LOGIN')
    owner = pg(f"SELECT pg_get_userbyid(datdba) FROM pg_database WHERE datname='{USER}'")
    if owner and owner != USER:
        raise ValueError('Chủ sở hữu database không khớp.')
    if not owner:
        run('runuser', '-u','postgres','--','createdb','--owner',USER,USER)
    APP.mkdir(mode=0o755, exist_ok=True)
    APP.chmod(0o755)  # os.umask(0o077) otherwise prevents the service user entering its program directory.
    shutil.copytree(SOURCE, APP/'app', dirs_exist_ok=True)
    # Code and dependencies are root-owned. The worker can write only its data.
    run('chmod','-R','a+rX',APP/'app')
    go = APP/'app/devyngo'
    go.chmod(0o755)
    py = APP/'venv/bin/python'
    old_mask = os.umask(0o022)
    try:
        run(sys.executable,'-m','venv',APP/'venv')
        run(py,'-m','pip','install',APP/'app/apps/api',APP/'app/workers/telegram-worker')
    finally:
        os.umask(old_mask)
    if values.get('token'):
        cloudflared()
    env = dict(DEVYN_INSTALLATION_ID=identity['id'], TFCC_ENV='production',TFCC_COOKIE_SECURE='true', TFCC_ALLOWED_ORIGINS=values['dashboard'],
               TFCC_DATABASE_URL=f'postgresql+asyncpg://{USER}@/{USER}?host=/var/run/postgresql',
               TFCC_SECRET_KEY=identity['secret'], TFCC_SESSION_ENCRYPTION_KEY=identity['key'],
               TFCC_MEDIA_DIR=str(DATA/'media'), DEVYN_LEGACY_ORIGIN='http://127.0.0.1:18787')
    private_file(CONF/'api.env', ''.join(f'{k}={v}\n' for k,v in env.items()))
    child_env = {'PATH':'/usr/sbin:/usr/bin:/sbin:/bin','HOME':str(DATA),'PYTHONUTF8':'1',**env}
    setup = APP/'app/deploy/oneclick/initialize.py'
    worker_file = DATA/'worker.json'
    request = dict(username='admin',password=values['password'],platform='linux',worker_state=str(worker_file))
    def initialize(*args):
        run('runuser','-u',USER,'--',py,setup,*args,env=child_env,cwd=APP/'app',text=True,input=json.dumps(request))
    initialize()
    credential = json.loads(worker_file.read_text())['credential']
    private_file(CONF/'worker.env','TFCC_WORKER_CONTROL_PLANE_URL=http://127.0.0.1:8788\nTFCC_WORKER_CREDENTIAL='+credential+'\n')
    specs = [
        ('companion', f'{py} -m uvicorn app.main:app --host 127.0.0.1 --port 18787 --no-access-log --no-proxy-headers','api.env'),
        ('api',f'{go} -listen 127.0.0.1:8788 -dashboard-dir {APP}/app/dashboard','api.env'),
        ('worker',f'{py} -m worker.main run','worker.env'),
    ]
    if values.get('token'):
        private_file(CONF/'tunnel.env', 'TUNNEL_TOKEN='+values['token']+'\n')
        specs.append(('tunnel', f'{APP}/cloudflared --no-autoupdate tunnel run', 'tunnel.env'))
    units = []
    for name,cmd,envfile in specs:
        service = 'devyn-go-preview-'+name+'.service'
        (UNITS/service).write_text(unit(name,cmd,envfile))
        (UNITS/service).chmod(0o644)
        units.append(service)
    run('systemctl','daemon-reload')
    try:
        run('systemctl','enable','--now',*units)
        initialize('--wait-online')
        run('systemctl','is-active','--quiet',*units)
    except Exception:
        run('systemctl','disable','--now',*units)
        raise
    private_file(CONF/'installed','1\n')
    print('DEVYN_SETUP_ID='+identity['id'], flush=True)


if __name__ == '__main__':
    request = Path(sys.argv[1])
    values = json.loads(request.read_text())
    request.unlink()
    with open('/run/devyn-go-preview-install.lock','a') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        install(values)
