"""Native Windows API + PostgreSQL + worker + Cloudflare Tunnel launcher."""
from __future__ import annotations
import argparse
import base64
from contextlib import contextmanager
import getpass
import hashlib
import json
import os
from pathlib import Path
import re
import secrets
import signal
import socket
import subprocess
import sys
import time
import urllib.error
import urllib.request
from urllib.parse import urlsplit
import venv
import webbrowser

ROOT = Path(__file__).resolve().parents[2]
STATE = Path(os.environ.get("LOCALAPPDATA", str(Path.home() / ".local/share"))) / "DEVYN-Full"
CONFIG = STATE / "api.json"
WORKER_CONFIG = STATE / "worker.json"
TUNNEL_TOKEN = STATE / "tunnel.token"
RUNTIME = STATE / "runtime"
CLOUDFLARED = STATE / "bin/cloudflared.exe"
CF_URL = "https://github.com/cloudflare/cloudflared/releases/download/2026.11.1/cloudflared-windows-amd64.exe"
CF_SHA256 = "341deda3db5ec498a0482254d6c38c0b7cf01a30c37bb5dd95d2216d08955e35"

def origin(value: str) -> str:
    value = value.strip().rstrip("/")
    try:
        url = urlsplit(value)
        if (url.scheme != "https" or not url.hostname or url.username is not None or url.password is not None
                or url.path or url.query or url.fragment or url.port == 0 or any(c.isspace() for c in value)):
            raise ValueError
    except ValueError:
        raise ValueError("Can URL HTTPS goc, vi du https://api.example.com; khong them /api.") from None
    return value

def secret_file(path: Path, value: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    temporary = path.with_suffix(path.suffix + ".tmp")
    fd = os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as stream:
        stream.write(value)
    os.replace(temporary, path)
    if os.name != "nt":
        path.chmod(0o600)

def save_config(config: dict) -> None:
    secret_file(CONFIG, json.dumps(config, ensure_ascii=False, indent=2) + "\n")

def new_config(dashboard: str, public_api: str, pg_port: int = 5432, api_port: int = 8787) -> dict:
    if not 1 <= pg_port <= 65535 or not 1024 <= api_port <= 65535 or pg_port == api_port:
        raise ValueError("Cong khong hop le hoac API trung cong PostgreSQL.")
    database = "devyn_" + secrets.token_hex(6)
    return {"dashboard_url": origin(dashboard), "api_public_origin": origin(public_api),
            "pg_port": pg_port, "api_port": api_port, "db_name": database, "db_user": database,
            "db_password": secrets.token_hex(32), "secret_key": secrets.token_hex(32),
            "encryption_key": base64.urlsafe_b64encode(secrets.token_bytes(32)).decode(),
            "database_ready": False}

def read_config() -> dict:
    if not CONFIG.exists():
        raise ValueError("Chua cau hinh. Chay setup.cmd truoc.")
    config = json.loads(CONFIG.read_text(encoding="utf-8-sig"))
    for key in ("dashboard_url", "api_public_origin"):
        config[key] = origin(config[key])
    for key in ("db_name", "db_user"):
        if not re.fullmatch(r"devyn_[0-9a-f]{12}", config[key]):
            raise ValueError("Ten database/role khong dung dinh dang cua bo cai.")
    if not re.fullmatch(r"[0-9a-f]{64}", config["db_password"]):
        raise ValueError("Mat khau database trong cau hinh khong hop le.")
    for key in ("pg_port", "api_port"):
        if not isinstance(config[key], int) or not 1 <= config[key] <= 65535:
            raise ValueError("Cong trong cau hinh khong hop le.")
    return config

def python_exe() -> Path:
    return RUNTIME / ("Scripts/python.exe" if os.name == "nt" else "bin/python")

def clean_env() -> dict:
    environment = {k: v for k, v in os.environ.items()
                   if not k.startswith(("TFCC_", "TUNNEL_"))}
    environment.update(PYTHONUTF8="1", PYTHONUNBUFFERED="1")
    return environment

def api_env(config: dict) -> dict:
    environment = clean_env()
    environment.update(
        TFCC_ENV="production", TFCC_COOKIE_SECURE="true", TFCC_TRUST_PROXY_HEADERS="false",
        TFCC_DATABASE_URL=f"postgresql+asyncpg://{config['db_user']}:{config['db_password']}@127.0.0.1:{config['pg_port']}/{config['db_name']}",
        TFCC_SECRET_KEY=config["secret_key"], TFCC_SESSION_ENCRYPTION_KEY=config["encryption_key"],
        TFCC_ALLOWED_ORIGINS=config["dashboard_url"], TFCC_MEDIA_DIR=str(STATE / "media"))
    return environment

def worker_env(config: dict, credential: str) -> dict:
    environment = clean_env()
    environment.update(TFCC_WORKER_CONTROL_PLANE_URL=f"http://127.0.0.1:{config['api_port']}",
                       TFCC_WORKER_CREDENTIAL=credential)
    return environment

@contextmanager
def runtime_lock():
    STATE.mkdir(parents=True, exist_ok=True, mode=0o700)
    with (STATE / "runtime.lock").open("a+b") as handle:
        try:
            # Windows byte-range locks also forbid reads through a second handle.
            if os.fstat(handle.fileno()).st_size == 0:
                handle.write(b"0"); handle.flush()
            handle.seek(0)
            if os.name == "nt":
                import msvcrt
                msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl
                fcntl.flock(handle.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            raise ValueError("Tool dang chay. Dung run.cmd truoc khi setup/chay them phien.") from None
        try:
            yield
        finally:
            handle.seek(0)
            if os.name == "nt":
                import msvcrt
                msvcrt.locking(handle.fileno(), msvcrt.LK_UNLCK, 1)
            else:
                import fcntl
                fcntl.flock(handle.fileno(), fcntl.LOCK_UN)

def run_python(arguments: list[str], config: dict | None = None, stdin: str | None = None):
    return subprocess.run([str(python_exe()), *arguments], cwd=ROOT,
                          env=api_env(config) if config else clean_env(), input=stdin,
                          text=True, encoding="utf-8", check=True)

def download_cloudflared():
    if CLOUDFLARED.exists() and hashlib.sha256(CLOUDFLARED.read_bytes()).hexdigest() == CF_SHA256:
        return
    CLOUDFLARED.parent.mkdir(parents=True, exist_ok=True)
    temporary = CLOUDFLARED.with_suffix(".download")
    try:
        request = urllib.request.Request(CF_URL, headers={"User-Agent": "DEVYN-native-setup"})
        digest = hashlib.sha256()
        with urllib.request.urlopen(request, timeout=60) as response, temporary.open("wb") as target:
            while chunk := response.read(1024 * 1024):
                target.write(chunk); digest.update(chunk)
        if digest.hexdigest() != CF_SHA256:
            raise ValueError("SHA-256 cloudflared khong khop. File tai ve da bi loai.")
        os.replace(temporary, CLOUDFLARED)
    finally:
        temporary.unlink(missing_ok=True)

def setup():
    if not python_exe().exists():
        venv.EnvBuilder(with_pip=True).create(RUNTIME)
    run_python(["-m", "pip", "install", "--upgrade", "pip"])
    run_python(["-m", "pip", "install", "--upgrade", "--force-reinstall",
                str(ROOT / "apps/api"), str(ROOT / "workers/telegram-worker")])
    if CONFIG.exists():
        config = read_config()
        print("Giu nguyen database va khoa ma hoa da co.")
    else:
        print("Cai PostgreSQL 16 tren Windows truoc. Bo cai tao database rieng, khong xoa database khac.")
        dashboard = input("Dashboard Cloudflare Pages (https://...): ")
        api = input("Ten mien API cua Tunnel (https://...): ")
        pg_port = int(input("Cong PostgreSQL [5432]: ").strip() or "5432")
        api_port = int(input("Cong API noi bo [8787]: ").strip() or "8787")
        config = new_config(dashboard, api, pg_port, api_port)
        # Keep generated identity if provisioning is interrupted; rerun never rotates the keys.
        save_config(config)
    if not config.get("database_ready"):
        admin = input("PostgreSQL admin user [postgres]: ").strip() or "postgres"
        password = getpass.getpass("Mat khau PostgreSQL admin (chi dung lan cau hinh nay): ")
        run_python([str(Path(__file__).with_name("database.py"))],
                   stdin=json.dumps({"config": config, "admin_user": admin, "admin_password": password}))
        config["database_ready"] = True
        save_config(config)
    (STATE / "media").mkdir(parents=True, exist_ok=True)
    run_python(["-m", "alembic", "upgrade", "head"], config)
    download_cloudflared()
    if not TUNNEL_TOKEN.exists():
        configure_tunnel()
    print("Setup xong. Chay create-admin.cmd (lan dau), sau do run.cmd va mo dashboard.")
    print("Tao worker Windows tren dashboard, roi chay configure-worker.cmd de dan credential.")
    print("Khong can cai Node.js, Docker hay VPS.")

def checked_token(value: str) -> str:
    value = value.strip()
    if not value or any(c.isspace() for c in value):
        raise ValueError("Chi dan token/credential, khong dan ca cau lenh.")
    return value

def configure_tunnel():
    token = checked_token(getpass.getpass("Cloudflare Tunnel token (an khi nhap): "))
    secret_file(TUNNEL_TOKEN, token + "\n")
    print("Da luu token rieng. Neu run.cmd dang chay, khoi dong lai de dung token moi.")

def configure_worker():
    credential = checked_token(getpass.getpass("Credential worker Windows tu dashboard (an khi nhap): "))
    secret_file(WORKER_CONFIG, json.dumps({"credential": credential}) + "\n")
    print("Da luu. run.cmd se nhan credential moi va khoi dong worker.")

def create_admin():
    config = read_config()
    username = input("Ten quan tri: ").strip()
    password = getpass.getpass("Mat khau (it nhat 12 ky tu): ")
    if password != getpass.getpass("Nhap lai mat khau: "):
        raise ValueError("Hai mat khau khong khop.")
    run_python(["-m", "app.cli", "create-admin", username, "--password-stdin"], config, password + "\n")

def ready(config: dict) -> bool:
    try:
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        with opener.open(f"http://127.0.0.1:{config['api_port']}/health/ready", timeout=3) as response:
            return response.status == 200
    except (OSError, urllib.error.URLError):
        return False

def stop_process(process):
    if process is None or process.poll() is not None:
        return
    try:
        if os.name == "nt":
            process.send_signal(signal.CTRL_BREAK_EVENT)
        else:
            process.send_signal(signal.SIGINT)
        process.wait(timeout=35)
    except (OSError, subprocess.TimeoutExpired, KeyboardInterrupt):
        process.terminate()
        try:
            process.wait(timeout=5)
        except subprocess.TimeoutExpired:
            process.kill(); process.wait()

def spawn(name: str, arguments: list[str], environment: dict):
    logs = STATE / "logs"; logs.mkdir(exist_ok=True)
    path = logs / (name + ".log")
    if path.exists() and path.stat().st_size > 5 * 1024 * 1024:
        path.replace(path.with_suffix(".log.1"))
    # Child owns an independent handle; parent does not keep files open between restarts.
    with path.open("ab", buffering=0) as log:
        return subprocess.Popen(arguments, cwd=ROOT, env=environment, stdout=log, stderr=subprocess.STDOUT,
            creationflags=subprocess.CREATE_NEW_PROCESS_GROUP if os.name == "nt" else 0)

def read_worker() -> str | None:
    if not WORKER_CONFIG.exists():
        return None
    return checked_token(json.loads(WORKER_CONFIG.read_text(encoding="utf-8-sig"))["credential"])

def serve():
    config = read_config()
    if not config.get("database_ready") or not python_exe().exists():
        raise ValueError("Chay setup.cmd truoc.")
    if not TUNNEL_TOKEN.exists() or not CLOUDFLARED.exists():
        raise ValueError("Thieu cloudflared/token. Chay setup.cmd va configure-tunnel.cmd.")
    # Do not silently connect this worker or Tunnel to another process on the same port.
    with socket.socket() as probe:
        try:
            probe.bind(("127.0.0.1", config["api_port"]))
        except OSError:
            raise ValueError("Cong API dang bi dung. Dung phien tool cu hoac doi cong va Tunnel.") from None
    api = tunnel = worker = None
    credential = None
    worker_retry_at = 0.0
    try:
        api = spawn("api", [str(python_exe()), "-m", "uvicorn", "app.main:app", "--host", "127.0.0.1",
                            "--port", str(config["api_port"]), "--workers", "1", "--no-proxy-headers"], api_env(config))
        deadline = time.monotonic() + 60
        while not ready(config):
            if api.poll() is not None or time.monotonic() > deadline:
                raise ValueError(f"API chua san sang. Xem {STATE / 'logs/api.log'}")
            time.sleep(1)
        tunnel = spawn("tunnel", [str(CLOUDFLARED), "--no-autoupdate", "tunnel", "run",
                                 "--token-file", str(TUNNEL_TOKEN)], clean_env())
        print(f"API va Tunnel dang chay. Dashboard: {config['dashboard_url']}")
        print(f"Log: {STATE / 'logs'}. Ctrl+C de dung API, worker va Tunnel.")
        print("Neu chua co worker: tao worker Windows tren web, roi mo configure-worker.cmd.")
        while True:
            if api.poll() is not None:
                raise ValueError("API da dung. Xem api.log, sua loi va chay lai run.cmd.")
            if tunnel.poll() is not None:
                raise ValueError("Tunnel da dung. Xem tunnel.log; kiem tra token va ket noi Internet.")
            current = read_worker()
            if current != credential:
                stop_process(worker); worker = None; credential = current; worker_retry_at = 0
            if credential and (worker is None or worker.poll() is not None) and time.monotonic() >= worker_retry_at:
                worker = spawn("worker", [str(python_exe()), "-m", "worker.main", "run"], worker_env(config, credential))
                worker_retry_at = time.monotonic() + 60
                print("Da khoi dong worker; xem trang Worker & may chu de xac nhan Online.")
            time.sleep(1)
    finally:
        stop_process(worker); stop_process(tunnel); stop_process(api)

def doctor():
    config = read_config()
    print("Local API + database:", "READY" if ready(config) else "NOT READY (chay run.cmd va kiem tra PostgreSQL)")
    print("Tunnel binary:", "OK" if CLOUDFLARED.exists() else "MISSING")
    print("Tunnel credential:", "CONFIGURED" if TUNNEL_TOKEN.exists() else "MISSING")
    print("Worker credential:", "CONFIGURED" if read_worker() else "MISSING")
    try:
        with urllib.request.urlopen(config["api_public_origin"] + "/health/ready", timeout=15) as response:
            print("Public HTTPS API:", response.status)
    except (OSError, urllib.error.URLError):
        print("Public HTTPS API: NOT READY. Kiem tra Tunnel, DNS va Published application route.")
    print("Dashboard:", config["dashboard_url"])

def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("command", choices=["setup", "run", "create-admin", "configure-worker",
        "configure-tunnel", "doctor", "dashboard"])
    args = parser.parse_args()
    if sys.version_info < (3, 11):
        print("Can Python 3.11+, khuyen nghi 3.12 64-bit."); return 2
    try:
        if args.command in {"setup", "run"}:
            with runtime_lock():
                setup() if args.command == "setup" else serve()
        elif args.command == "create-admin": create_admin()
        elif args.command == "configure-worker": configure_worker()
        elif args.command == "configure-tunnel": configure_tunnel()
        elif args.command == "doctor": doctor()
        else: webbrowser.open(read_config()["dashboard_url"])
        return 0
    except KeyboardInterrupt:
        print("\nDa dung."); return 130
    except (ValueError, KeyError, OSError, subprocess.CalledProcessError) as exc:
        # Never stringify environment/config or dump the stored credentials.
        print(f"Loi: {exc}", file=sys.stderr); return 1

if __name__ == "__main__":
    raise SystemExit(main())
