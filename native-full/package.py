"""Assemble native editions from the verified backend archive and reviewed overlay."""
import argparse
import hashlib
from pathlib import Path
import shutil
import zipfile

ROOT = Path(__file__).resolve().parents[1]
BASE = ROOT / "devyn-vps-windows-cloudflare1.zip"
BASE_SHA256 = "23e128f9fa54f13c11e7b63f7756ee826e07b00c8e78fb024b8a742c1f09efc4"
VERSION = "2026.11.22-dual-backend2"

def prepare(destination: Path):
    if hashlib.sha256(BASE.read_bytes()).hexdigest() != BASE_SHA256:
        raise SystemExit("Base archive checksum mismatch")
    destination.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(BASE) as archive:
        if archive.testzip() is not None:
            raise SystemExit("Base archive CRC failed")
        for item in archive.infolist():
            path = Path(item.filename)
            if path.is_absolute() or ".." in path.parts:
                raise SystemExit("Unsafe archive path")
        archive.extractall(destination)
    shutil.copytree(ROOT / "native-full/overlay", destination, dirs_exist_ok=True)
    (destination / "APP_VERSION").write_text(VERSION + "\n", encoding="utf-8")
    commands = {"setup.cmd":"setup", "run.cmd":"run", "create-admin.cmd":"create-admin",
        "configure-worker.cmd":"configure-worker", "configure-tunnel.cmd":"configure-tunnel",
        "doctor.cmd":"doctor", "open-dashboard.cmd":"dashboard"}
    for name, command in commands.items():
        (destination / name).write_bytes(
            f'@echo off\r\ncall "%~dp0deploy\\windows-full\\dispatch.cmd" {command}\r\nexit /b %ERRORLEVEL%\r\n'.encode())
    (destination / "README.md").write_text(
        "# DEVYN: two independent backends\n\n"
        "Ubuntu: sudo bash setup-vps.sh --api-host ... --dashboard-origin ... --email ...\n\n"
        "Windows: install Python 3.12 and PostgreSQL 16, then setup.cmd, create-admin.cmd, run.cmd.\n\n"
        "Both use a Cloudflare Pages dashboard; Windows publishes API via Cloudflare Tunnel.\n\n"
        "Read HUONG_DAN_2_BAN_VPS_WINDOWS.md before installation.\n", encoding="utf-8")
    return destination

def archives(destination: Path, output: Path):
    output.mkdir(parents=True, exist_ok=True)
    for filename, windows in [("devyn-vps-24h2.zip",False),("devyn-windows-full2.zip",True)]:
        with zipfile.ZipFile(output / filename, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=9) as archive:
            for path in sorted(destination.rglob("*")):
                if not path.is_file() or path.is_symlink():
                    continue
                relative = path.relative_to(destination)
                if any(p in {"__pycache__","build","dist",".pytest_cache"} or p.endswith(".egg-info") for p in relative.parts):
                    continue
                if relative.parts[0] == "tests" or path.suffix in {".pyc",".log",".db",".sqlite"}:
                    continue
                if relative.as_posix().startswith("deploy/windows/"):
                    continue
                if not windows and ("windows-full" in relative.parts or path.suffix == ".cmd"):
                    continue
                archive.write(path, relative.as_posix())
        with zipfile.ZipFile(output / filename) as archive:
            if archive.testzip() is not None:
                raise SystemExit("Release CRC check failed")
            if windows:
                assert "windows-full" in archive.read("run.cmd").decode()
                assert "apps/api/pyproject.toml" in archive.namelist()
                assert "workers/telegram-worker/pyproject.toml" in archive.namelist()
            else:
                assert "setup-vps.sh" in archive.namelist()
        digest = hashlib.sha256((output / filename).read_bytes()).hexdigest()
        (output / (filename + ".sha256")).write_text(f"{digest}  {filename}\n", encoding="ascii")
        print(filename, digest)

if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("command", choices=["prepare","build"])
    parser.add_argument("--destination", type=Path, default=ROOT / "build/package")
    parser.add_argument("--output", type=Path, default=ROOT / "release")
    args = parser.parse_args()
    destination = prepare(args.destination)
    if args.command == "build":
        archives(destination, args.output)
