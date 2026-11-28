"""Run the reviewed Go API and its companion under the Windows background panel."""
from pathlib import Path
import socket
import time

import launcher as base
import portable_pg

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
LOCAL = 'http://localhost:8788'


def environment(config):
    env = base.api_env(config)
    env['TFCC_ALLOWED_ORIGINS'] = ','.join(dict.fromkeys([LOCAL, config['dashboard_url']]))
    env['DEVYN_INSTALLATION_ID'] = config['install_id']
    env['DEVYN_LEGACY_ORIGIN'] = 'http://127.0.0.1:' + str(config['companion_port'])
    return env


class OptionalTunnel:
    """An unavailable public connector must not take down the local dashboard."""
    def __init__(self):
        self.process = None
        self.generation = None
        self.next_try = 0

    def update(self, now):
        try:
            generation = base.TUNNEL_TOKEN.stat().st_mtime_ns
            if not base.CLOUDFLARED.is_file():
                return
        except FileNotFoundError:
            return
        if generation != self.generation:
            self.close()
            self.generation = generation
            self.next_try = 0
        if self.process is not None and self.process.poll() is None:
            return
        if now < self.next_try:
            return
        self.next_try = now + 30
        self.process = base.spawn('tunnel', [str(base.CLOUDFLARED), '--no-autoupdate', 'tunnel',
            'run', '--token-file', str(base.TUNNEL_TOKEN)], base.clean_env())

    def close(self):
        base.stop_process(self.process)
        self.process = None


def serve(stop_requested):
    config = base.read_config()
    env = environment(config)
    credential = base.read_worker()
    if not credential:
        raise ValueError('Chưa cấu hình worker. Mở lại bộ cài DEVYN GO.')
    processes = []
    tunnel = OptionalTunnel() if config.get('remote') else None
    for port in (config['api_port'], config['companion_port']):
        with socket.socket() as check:
            check.bind(('127.0.0.1', port))
    portable_pg.start(base.STATE, config['pg_port'])
    try:
        python = str(base.python_exe())
        processes.append(base.spawn('companion', [python, '-m', 'uvicorn', 'app.main:app', '--host',
            '127.0.0.1', '--port', str(config['companion_port']), '--no-proxy-headers', '--no-access-log'], env))
        processes.append(base.spawn('go', [str(ROOT/'devyngo.exe'), '-listen', '127.0.0.1:8788',
            '-dashboard-dir', str(ROOT/'dashboard')], env))
        deadline = time.monotonic() + 60
        while not base.ready(config):
            if stop_requested():
                return
            if any(p.poll() is not None for p in processes) or time.monotonic() > deadline:
                raise ValueError('DEVYN GO chưa sẵn sàng. Xem nhật ký go và companion.')
            time.sleep(.5)
        processes.append(base.spawn('worker', [python, '-m', 'worker.main', 'run'], base.worker_env(config, credential)))
        while not stop_requested():
            if tunnel is not None:
                try:
                    tunnel.update(time.monotonic())
                except OSError:
                    # Core services stay available even if Windows cannot start cloudflared.
                    pass
            if any(p.poll() is not None for p in processes):
                raise ValueError('Một dịch vụ đã dừng. Đang khởi động lại.')
            time.sleep(1)
    finally:
        if tunnel is not None:
            tunnel.close()
        for proc in reversed(processes):
            base.stop_process(proc)
        portable_pg.stop(base.STATE)
