"""A private PostgreSQL instance for the Windows edition. Never touches system PostgreSQL."""
import hashlib
import csv
import json
import os
from pathlib import Path
import secrets
import re
import shutil
import socket
import subprocess
import urllib.request
import zipfile

URL = 'https://get.enterprisedb.com/postgresql/postgresql-16.16-2-windows-x64-binaries.zip'
SHA256 = 'add1de261b150e6923266abee293f05050795e73f5356158aee4221a2170c073'


def private_json(path, value):
    from launcher import secret_file
    secret_file(path, json.dumps(value))


def free_port(preferred=54329):
    with socket.socket() as sock:
        try: sock.bind(('127.0.0.1', preferred))
        except OSError: sock.bind(('127.0.0.1', 0))
        return sock.getsockname()[1]


def download(target, progress=print):
    if target.exists():
        with target.open('rb') as cached:
            if hashlib.file_digest(cached, 'sha256').hexdigest() == SHA256:
                return
    target.parent.mkdir(parents=True, exist_ok=True)
    temporary = target.with_suffix('.download')
    digest = hashlib.sha256(); total = 0; reported = -1
    try:
        with urllib.request.urlopen(URL, timeout=60) as response, temporary.open('wb') as output:
            size = int(response.headers.get('Content-Length', 0))
            while chunk := response.read(1024*1024):
                output.write(chunk); digest.update(chunk); total += len(chunk)
                percent = int(total * 100 / size) if size else 0
                if percent // 10 != reported:
                    reported = percent // 10; progress(f'Dang tai PostgreSQL: {percent}%')
        if digest.hexdigest() != SHA256: raise ValueError('Checksum PostgreSQL khong khop.')
        os.replace(temporary, target)
    finally:
        temporary.unlink(missing_ok=True)


def install(state, progress=print):
    home = Path(state) / 'postgres'
    marker = home / 'installed.sha256'
    binary = home / 'pgsql/bin/postgres.exe'
    if binary.exists() and marker.exists() and marker.read_text().strip() == SHA256:
        return home / 'pgsql/bin'
    archive = Path(state) / 'downloads/postgresql.zip'
    download(archive, progress)
    staging = Path(state) / 'postgres.new'
    if staging.exists(): shutil.rmtree(staging)
    staging.mkdir()
    try:
        with zipfile.ZipFile(archive) as source:
            for entry in source.infolist():
                parts = Path(entry.filename).parts
                if Path(entry.filename).is_absolute() or '..' in parts: raise ValueError('Unsafe archive path')
                if len(parts) >= 2 and parts[0] == 'pgsql' and (parts[1] in {'bin','lib','share'} or len(parts)==2):
                    source.extract(entry, staging)
            # Runtime DLLs are distributed in the same verified vendor ZIP.
            for dll in ('vcruntime140.dll', 'vcruntime140_1.dll'):
                (staging/'pgsql/bin'/dll).write_bytes(source.read('pgsql/pgAdmin 4/python/'+dll))
        if home.exists(): shutil.rmtree(home)
        os.replace(staging, home)
        marker.write_text(SHA256+'\n')
    finally:
        if staging.exists(): shutil.rmtree(staging)
    return home / 'pgsql/bin'


def command(state, tool, args, **kwargs):
    exe = Path(state) / 'postgres/pgsql/bin' / (tool + '.exe')
    kwargs.setdefault('cwd',exe.parent)
    environment=dict(os.environ)
    environment['PATH']=str(exe.parent)+os.pathsep+environment.get('PATH','')
    kwargs.setdefault('env',environment)
    try:
        # initdb/pg_ctl re-execute under a restricted Windows token. Preserve the
        # installer's console for that child instead of detaching with CREATE_NO_WINDOW.
        return subprocess.run([str(exe), *map(str,args)], check=True, **kwargs)
    except subprocess.CalledProcessError as exc:
        if os.name=='nt' and exc.returncode in (0xc0000135,0xc0000139):
            diagnose_dependencies(exe.parent)
        raise


def diagnose_dependencies(binary_dir):
    """Name loader failures without printing database credentials."""
    import ctypes
    for name in ('vcruntime140.dll','vcruntime140_1.dll','msvcp140.dll',
                 'api-ms-win-crt-private-l1-1-0.dll','libiconv-2.dll','libintl-9.dll',
                 'libcrypto-3-x64.dll','libssl-3-x64.dll','libpq.dll','icudt67.dll','icuuc67.dll'):
        candidate=binary_dir/name
        try:
            loaded=ctypes.WinDLL(str(candidate) if candidate.exists() else name)
            print('PostgreSQL dependency OK:',name,flush=True)
            release=ctypes.windll.kernel32.FreeLibrary
            release.argtypes=[ctypes.c_void_p];release.restype=ctypes.c_int
            release(loaded._handle)
        except OSError as exc:
            print('PostgreSQL dependency FAILED:',name,str(exc),flush=True)


def initialize(state, port, progress=print):
    state = Path(state); data = state/'pgdata'; admin_file = state/'postgres-admin.json'
    install(state, progress)
    grant_current_user_access(state)
    if admin_file.exists():
        admin = json.loads(admin_file.read_text())
    else:
        if data.exists(): raise ValueError('Da co PG data nhung thieu khoa quan tri. Khong ghi de du lieu.')
        admin = {'user':'devyn_bootstrap','password':secrets.token_hex(32)}
        private_json(admin_file, admin)
    if not (data/'PG_VERSION').exists():
        if data.exists() and any(data.iterdir()):
            raise ValueError('Khoi tao PostgreSQL truoc do bi gian doan. Giu nguyen thu muc pgdata de kiem tra.')
        from launcher import secret_file
        pw = state/'initdb-password.tmp'
        secret_file(pw, admin['password']+'\n')
        try:
            command(state,'initdb',['-D',data,'-U',admin['user'],'--encoding=UTF8','--locale=C',
                '--auth-host=scram-sha-256','--auth-local=scram-sha-256','--pwfile',pw])
        finally: pw.unlink(missing_ok=True)
        with (data/'postgresql.conf').open('a') as stream:
            stream.write(f"\nlisten_addresses = '127.0.0.1'\nport = {int(port)}\nshared_buffers = '64MB'\nmax_connections = 50\n")
    start(state, port)
    return admin


def grant_current_user_access(state):
    """Keep PostgreSQL readable after it drops the Administrators group token.

    Python-created private Windows directories may rely on an Administrators
    ACL. Grant the *current user SID* explicitly, including existing binaries;
    no other user or group is added and PostgreSQL keeps its restricted token.
    """
    if os.name!='nt': return
    system=Path(os.environ['SystemRoot'])/'System32'
    result=subprocess.check_output([str(system/'whoami.exe'),'/user','/fo','csv','/nh'],
                                   text=True,encoding='utf-8',errors='replace')
    sid=list(csv.reader(result.splitlines()))[0][1]
    if not re.fullmatch(r'S-1-[0-9-]+',sid): raise ValueError('Khong xac dinh duoc Windows user SID.')
    subprocess.run([str(system/'icacls.exe'),str(state),'/grant:r',f'*{sid}:(OI)(CI)F','/T','/Q'],
                   check=True,stdout=subprocess.DEVNULL)


def start(state, port):
    state=Path(state);data=state/'pgdata'
    try:
        command(state,'pg_ctl',['-D',data,'status'],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
        return
    except subprocess.CalledProcessError as exc:
        if exc.returncode not in (3,4): raise
    (state/'logs').mkdir(exist_ok=True)
    command(state,'pg_ctl',['-D',data,'-l',state/'logs/postgres.log','-w','-t','45',
        '-o',f'-h 127.0.0.1 -p {int(port)}','start'])


def stop(state):
    command(state,'pg_ctl',['-D',Path(state)/'pgdata','-m','fast','-w','-t','45','stop'])
