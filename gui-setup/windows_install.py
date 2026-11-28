"""Install in the current user's private profile and preserve database identity on retry."""
import hashlib
import json
from contextlib import suppress
import shutil
import socket
import venv
import zipfile
from pathlib import Path

import engine
from engine import base, portable_pg
from diagnostics import SetupFailure, step
import go_runtime

ROOT = Path(__file__).resolve().parents[2]


def command(title, args, progress, **options):
    with step(title, progress) as observe:
        engine.run(args, observe, **options)


def install_libraries(progress):
    archive = ROOT.parent/'python-libs.zip'
    with step('kiểm tra gói thư viện trong bộ cài', progress):
        with archive.open('rb') as stream:
            if hashlib.file_digest(stream, 'sha256').hexdigest() != base.BUNDLE_SHA256:
                raise ValueError('Installer library checksum mismatch')
    with step('tạo môi trường Python riêng trong hồ sơ Windows', progress):
        venv.EnvBuilder(with_pip=False).create(base.RUNTIME)
    with step('giải nén thư viện API và worker vào hồ sơ Windows', progress):
        destination = base.RUNTIME/'Lib/site-packages'
        with zipfile.ZipFile(archive) as libraries:
            libraries.extractall(destination)
    command('kiểm tra thư viện API và worker', [base.python_exe(), '-I', '-c',
            'import app, worker, asyncpg, psutil, telethon, uvicorn, alembic, cryptography, sqlalchemy'],
            progress, env=base.clean_env())


def install(values, progress):
    target = base.STATE / 'application'
    with base.runtime_lock():
        if (base.STATE / 'installed').exists():
            raise ValueError('Đã cài DEVYN GO. Mở biểu tượng DEVYN GO trên Desktop để điều khiển.')
        config = base.read_config() if base.CONFIG.exists() else None
        if config is None:
            with socket.socket() as check:
                try:
                    check.bind(('127.0.0.1', 8788))
                except OSError:
                    raise ValueError('Cổng 8788 đang được dùng. Đóng bản DEVYN GO đang chạy rồi thử lại.') from None
            dashboard = values.get('dashboard') or 'https://localhost'
            config = base.new_config(dashboard, dashboard, portable_pg.free_port(54339), 8788)
            config.update(install_id=values['install_id'],portable_postgres=True,companion_port=portable_pg.free_port(18787))
        values['install_id'] = config.setdefault('install_id',values['install_id'])
        config['remote'] = bool(values.get('token'))
        config['dashboard_url'] = values.get('dashboard') or 'https://localhost'
        config['display_url'] = go_runtime.LOCAL
        config['api_public_origin'] = config['dashboard_url']
        base.save_config(config)
        py = base.python_exe()
        with step('chép chương trình vào hồ sơ Windows', progress):
            shutil.copytree(ROOT, target, dirs_exist_ok=True, ignore=shutil.ignore_patterns('__pycache__', '*.egg-info'))
        install_libraries(progress)
        with step('chuẩn bị PostgreSQL', progress):
            admin = portable_pg.initialize(base.STATE, config['pg_port'], progress)
        try:
            if not config['database_ready']:
                data = dict(config=config, admin_user=admin['user'], admin_password=admin['password'])
                command('tạo database riêng', [py,target/'deploy/windows-full/database.py'],progress,
                        env=base.clean_env(),stdin=json.dumps(data))
                config['database_ready'] = True
                base.save_config(config)
            env = go_runtime.environment(config)
            (base.STATE/'media').mkdir(exist_ok=True)
            request = dict(username='admin',password=values['password'],platform='windows',worker_state=str(base.WORKER_CONFIG))
            initialize = target/'deploy/oneclick/initialize.py'
            command('chuẩn bị database, admin và worker',[py,initialize],progress,env=env,stdin=json.dumps(request),cwd=target)
            manager = target/'deploy/oneclick/background.py'
            command('tạo biểu tượng trên Desktop',[py,manager,'shortcuts'],progress,env=base.clean_env())
        except Exception:
            with suppress(Exception):
                portable_pg.stop(base.STATE)
            raise
        with step('dừng PostgreSQL trước khi chuyển sang chạy nền', progress):
            portable_pg.stop(base.STATE)
    try:
        command('khởi động API trên máy này',[py,manager,'start','--wait'],progress,env=base.clean_env())
        command('chờ worker kết nối',[py,initialize,'--wait-online'],progress,env=env,
                stdin=json.dumps({'worker_state':str(base.WORKER_CONFIG)}))
    except Exception:
        # A cleanup error should not hide the original failed step.
        try:
            command('dừng tiến trình khởi động dở',[py,manager,'stop'],progress,env=base.clean_env())
        except (OSError, SetupFailure):
            pass
        raise
    base.secret_file(base.STATE/'installed',base.RUNTIME.name+'\n')
    return values.get('dashboard') or config['display_url']


def connect_remote(address, token, progress):
    """Run only after local setup has finished. Retain the user's PostgreSQL and worker credentials."""
    config = base.read_config()
    py = base.python_exe()
    scripts = base.STATE/'application/deploy/oneclick'
    manager = scripts/'background.py'
    with step('tải chương trình Cloudflare Tunnel', progress):
        base.download_cloudflared()
    source = ROOT/'deploy/oneclick/go_runtime.py'
    installed = scripts/'go_runtime.py'
    needs_restart = (not config.get('remote') or config['dashboard_url'] != address
                     or installed.read_bytes() != source.read_bytes())
    if needs_restart:
        command('dừng dịch vụ để đổi cấu hình web',[py,manager,'stop'],progress,env=base.clean_env())
    try:
        with step('lưu cấu hình kết nối điện thoại', progress):
            if needs_restart:
                with base.runtime_lock():
                    if installed.read_bytes() != source.read_bytes():
                        temporary = installed.with_suffix('.new')
                        shutil.copy2(source, temporary)
                        temporary.replace(installed)
                    config.update(remote=True, dashboard_url=address, api_public_origin=address)
                    base.save_config(config)
            base.secret_file(base.TUNNEL_TOKEN,token)
    except SetupFailure:
        if needs_restart:
            with suppress(SetupFailure):
                command('khởi động lại dịch vụ trên PC',[py,manager,'start','--wait'],progress,env=base.clean_env())
        raise
    command('mở dịch vụ với cấu hình web',[py,manager,'start','--wait'],progress,env=base.clean_env())
    return config['install_id']
