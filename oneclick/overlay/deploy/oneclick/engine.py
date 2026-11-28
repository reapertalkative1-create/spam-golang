"""Installation operations; the UI only gathers values and displays progress."""
from __future__ import annotations
import base64
import hashlib
import json
import os
from pathlib import Path
import re
import shlex
import shutil
import socket
import subprocess
import sys
import time
import uuid
import urllib.request
import venv

SOURCE = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(SOURCE / 'deploy/windows-full'))
import launcher as base
import portable_pg


def validate(values, mode):
    values = dict(values)
    values['dashboard'] = base.origin(values['dashboard'])
    values['api'] = base.origin(values['api'])
    username = values['username'].strip().lower()
    if not re.fullmatch(r'[a-z0-9][a-z0-9_.-]{2,31}', username):
        raise ValueError('Ten admin: 3-32 ky tu, chu thuong/so/dau . _ -')
    values['username'] = username
    password = values['password']
    if not 12 <= len(password) <= 128 or len(set(password)) < 5 or username in password.lower():
        raise ValueError('Mat khau admin can 12-128 ky tu, khong chua ten admin va khong qua don gian.')
    if password != values.pop('confirmation', password): raise ValueError('Hai mat khau admin khong khop.')
    if mode == 'windows':
        values['token'] = base.checked_token(values['token'])
    else:
        if not re.fullmatch(r'[A-Za-z0-9.:-]+', values['host']): raise ValueError('IP/hostname VPS khong hop le.')
        if not re.fullmatch(r'[a-z_][a-z0-9_-]*', values['ssh_user']): raise ValueError('Ten SSH user khong hop le.')
        values['ssh_port'] = int(values['ssh_port'])
        if not 1 <= values['ssh_port'] <= 65535: raise ValueError('Cong SSH khong hop le.')
        if not values['ssh_password']: raise ValueError('Nhap mat khau SSH.')
        if not re.fullmatch(r'[^\s@]+@[^\s@]+\.[^\s@]+', values['email']): raise ValueError('Email HTTPS khong hop le.')
    return values


def run(arguments, progress, *, env=None, stdin=None, cwd=None):
    with subprocess.Popen(list(map(str,arguments)), cwd=cwd, env=env, stdin=subprocess.PIPE,
                          stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
                          encoding='utf-8', errors='replace',
                          creationflags=subprocess.CREATE_NO_WINDOW if os.name=='nt' else 0) as process:
        if stdin is not None: process.stdin.write(stdin)
        process.stdin.close()
        for line in process.stdout:
            progress(line.rstrip())
        if process.wait() != 0:
            raise RuntimeError('Buoc cai dat that bai. Xem dong loi phia tren; co the chay lai de tiep tuc.')


def install_windows(values, progress=print):
    destination = base.STATE/'application'
    with base.runtime_lock():
        progress('1/6 - Chuan bi chuong trinh va Python runtime...')
        if SOURCE.resolve() != destination.resolve():
            shutil.copytree(SOURCE, destination, dirs_exist_ok=True,
                            ignore=shutil.ignore_patterns('__pycache__','*.egg-info','build','.pytest_cache'))
        base.ROOT = destination
        if not base.python_exe().exists(): venv.EnvBuilder(with_pip=True).create(base.RUNTIME)
        run([base.python_exe(),'-m','pip','install','--upgrade',str(destination/'apps/api'),
             str(destination/'workers/telegram-worker')], progress, env=base.clean_env())
        progress('2/6 - Cau hinh PostgreSQL rieng...')
        if base.CONFIG.exists():
            config = base.read_config()
            config['dashboard_url'] = values['dashboard']; config['api_public_origin'] = values['api']
        else:
            config = base.new_config(values['dashboard'], values['api'], portable_pg.free_port(), 8787)
            config['portable_postgres'] = True
        base.save_config(config)
        if config.get('portable_postgres'):
            admin = portable_pg.initialize(base.STATE, config['pg_port'], progress)
            if not config.get('database_ready'):
                run([base.python_exe(),destination/'deploy/windows-full/database.py'], progress,
                    env=base.clean_env(),stdin=json.dumps({'config':config,'admin_user':admin['user'],
                                                         'admin_password':admin['password']}))
                config['database_ready']=True; base.save_config(config)
        elif not config.get('database_ready'):
            raise ValueError('Cau hinh v2 chua hoan tat PostgreSQL. Hoan tat ban cu hoac dung Windows user moi; khong xoa data.')
        progress('3/6 - Tao/nang cap database...')
        (base.STATE/'media').mkdir(exist_ok=True)
        environment=base.api_env(config)
        run([base.python_exe(),'-m','alembic','upgrade','head'],progress,env=environment,cwd=destination)
        progress('4/6 - Tao admin va worker tu dong...')
        request={'username':values['username'],'password':values['password'],'platform':'windows',
                 'worker_state':str(base.WORKER_CONFIG)}
        run([base.python_exe(),destination/'deploy/oneclick/accounts.py'],progress,env=environment,
            stdin=json.dumps(request),cwd=destination)
        progress('5/6 - Cai Cloudflare Tunnel...')
        base.download_cloudflared()
        base.secret_file(base.TUNNEL_TOKEN, values['token']+'\n')
        manager=destination/'deploy/oneclick/background.py'
        run([base.python_exe(),'-X','utf8',manager,'shortcuts'],progress,env=base.clean_env())
    # Background supervision uses an independent hidden console, not this installer window.
    progress('6/6 - Khoi dong API, worker va Tunnel o che do nen...')
    run([base.python_exe(),'-X','utf8',manager,'start','--wait'],progress,env=base.clean_env())
    run([base.python_exe(),destination/'deploy/oneclick/accounts.py','--wait-online'],progress,
        env=base.api_env(config),stdin=json.dumps({'worker_state':str(base.WORKER_CONFIG)}),cwd=destination)
    check_web(values,progress)
    progress('DA CAI XONG. Co the dong cua so nay; backend van chay nen. Mo DEVYN tren Desktop de dieu khien. Giu may bat va tat Sleep.')
    return values['dashboard']


def install_vps(values, progress, confirm_host):
    try:
        import paramiko
    except ImportError:
        progress('Dang cai thu vien ket noi VPS...')
        run([sys.executable,'-m','pip','install','paramiko>=3.5,<5'],progress)
        import paramiko
    host_keys = Path(os.environ.get('LOCALAPPDATA',str(Path.home()))) / 'DEVYN-Installer/known_hosts'
    host_keys.parent.mkdir(parents=True,exist_ok=True)
    client=paramiko.SSHClient()
    if host_keys.exists(): client.load_host_keys(str(host_keys))
    class ConfirmKey(paramiko.MissingHostKeyPolicy):
        def missing_host_key(self, ssh, hostname, key):
            digest=base64.b64encode(hashlib.sha256(key.asbytes()).digest()).decode().rstrip('=')
            if not confirm_host(hostname,'SHA256:'+digest):
                raise ValueError('Da huy ket noi VPS vi chua xac nhan fingerprint.')
            ssh.get_host_keys().add(hostname,key.get_name(),key);ssh.save_host_keys(str(host_keys))
    client.set_missing_host_key_policy(ConfirmKey())
    progress('1/4 - Ket noi SSH va kiem tra Ubuntu...')
    remote='/tmp/devyn-install-'+uuid.uuid4().hex
    sftp=None
    try:
        client.connect(values['host'],port=values['ssh_port'],username=values['ssh_user'],
                       password=values['ssh_password'],look_for_keys=False,allow_agent=False,timeout=20)
        _,stdout,_=client.exec_command('cat /etc/os-release')
        release=stdout.read().decode()
        if 'ID=ubuntu' not in release or 'VERSION_ID="24.04"' not in release:
            raise ValueError('Bo cai tu dong can VPS Ubuntu 24.04 LTS. Chua thay doi VPS.')
        sftp=client.open_sftp();sftp.mkdir(remote,mode=0o700)
        progress('2/4 - Chuyen bo cai len VPS...')
        import tarfile,tempfile
        with tempfile.TemporaryDirectory() as temp:
            archive=Path(temp)/'app.tar.gz'
            with tarfile.open(archive,'w:gz') as bundle:
                for path in SOURCE.iterdir():
                    if path.name not in {'__pycache__','build','tests'}:
                        bundle.add(path,arcname='app/'+path.name,filter=archive_permissions)
            sftp.put(str(archive),remote+'/app.tar.gz')
        request={key:values[key] for key in ('dashboard','api','email','username','password')}
        with sftp.open(remote+'/request.json','w') as output: output.write(json.dumps(request))
        sftp.chmod(remote+'/request.json',0o600)
        progress('3/4 - Tu cai API, PostgreSQL, HTTPS, admin va worker (co the mat vai phut)...')
        shell='cd '+shlex.quote(remote)+' && tar -xzf app.tar.gz && bash app/deploy/oneclick/vps_entry.sh '+shlex.quote(remote+'/request.json')
        if values['ssh_user']=='root': command='bash -c '+shlex.quote(shell)
        else: command='sudo -S -p "" bash -c '+shlex.quote(shell)
        stdin,stdout,stderr=client.exec_command(command,get_pty=False,timeout=3600)
        stdout.channel.set_combine_stderr(True)
        if values['ssh_user']!='root': stdin.write((values.get('sudo_password') or values['ssh_password'])+'\n');stdin.flush()
        # Nothing else needs interactive stdin. A wrong sudo password must fail, not wait for another prompt.
        stdin.channel.shutdown_write()
        for line in iter(stdout.readline,''):
            # Never display password values in installer logs.
            text=line.rstrip()
            for secret in (values['ssh_password'], values.get('sudo_password',''),values['password']):
                if secret: text=text.replace(secret,'[hidden]')
            progress(text)
        if stdout.channel.recv_exit_status()!=0:
            raise ValueError('Cai VPS chua hoan tat. Kiem tra DNS ten mien, cong 80/443 va thong bao tren; co the chay lai.')
        check_web(values,progress)
        progress('4/4 - DA CAI XONG. VPS tu chay API va worker sau reboot; ban co the tat PC.')
        return values['dashboard']
    finally:
        if sftp:
            try: sftp.remove(remote+'/request.json')
            except OSError: pass
            sftp.close()
        # No credentials are retained in the temporary upload directory.
        try:
            _, cleanup, _ = client.exec_command('rm -rf -- '+shlex.quote(remote))
            cleanup.channel.recv_exit_status()
        except Exception: pass
        client.close()


def archive_permissions(entry):
    # The devyn service must read files uploaded by root, independent of local umask.
    if not (entry.isdir() or entry.isfile()):
        raise ValueError('Bo cai chua lien ket/file dac biet khong ho tro: '+entry.name)
    entry.uid=entry.gid=0
    entry.uname=entry.gname='root'
    entry.mode=0o755 if entry.isdir() else 0o644
    return entry


def check_web(values, progress):
    progress('Kiem tra API HTTPS va dashboard Cloudflare...')
    for label,url in [('API',values['api']),('dashboard',values['dashboard'])]:
        for attempt in range(15):
            try:
                request=urllib.request.Request(url+'/health/ready',headers={'Cache-Control':'no-cache'})
                with urllib.request.urlopen(request,timeout=5) as response:
                    if response.status==200:
                        # A static SPA fallback is not evidence of a ready API.
                        body=json.loads(response.read(4096))
                        if isinstance(body,dict) and body.get('status')=='ok' and body.get('database')=='up':break
            except (OSError,ValueError):pass
            time.sleep(2)
        else:
            raise ValueError('Backend da duoc cai, nhung '+label+' HTTPS chua ket noi. Kiem tra DNS/Tunnel, API_ORIGIN va redeploy Pages; du lieu da duoc giu.')
