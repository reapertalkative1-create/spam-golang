"""Activate the default same-VPS Linux worker as a persistent systemd service."""
import getpass
import os
from pathlib import Path
import subprocess
import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'ubuntu'))
from manage import write_env

def main():
    if os.geteuid() != 0:
        raise SystemExit("Run with sudo.")
    token = sys.stdin.read().strip()
    if not token or any(c.isspace() for c in token):
        raise SystemExit("Paste only the Linux worker credential.")
    write_env({"TFCC_WORKER_CONTROL_PLANE_URL":"http://127.0.0.1:8000",
               "TFCC_WORKER_CREDENTIAL":token}, Path("/etc/devyn/worker.env"))
    Path("/etc/systemd/system/devyn-worker.service").write_text("""[Unit]
Description=DEVYN Telegram worker
After=network-online.target devyn-api.service
Wants=network-online.target

[Service]
User=devyn
Group=devyn
WorkingDirectory=/var/lib/devyn
EnvironmentFile=/etc/devyn/worker.env
Environment=PYTHONUNBUFFERED=1
ExecStart=/opt/devyn/venv/bin/python -m worker.main run
Restart=on-failure
RestartSec=10
TimeoutStopSec=60
UMask=0077
NoNewPrivileges=true
PrivateTmp=true
ProtectSystem=strict
ProtectHome=true
ReadWritePaths=/var/lib/devyn

[Install]
WantedBy=multi-user.target
""", encoding="utf-8")
    subprocess.run(["systemctl","daemon-reload"], check=True)
    subprocess.run(["systemctl","enable","devyn-worker"], check=True)
    subprocess.run(["systemctl","restart","devyn-worker"], check=True)
    print("Worker service started and enabled at boot. Confirm Online in the dashboard.")
    print("You may close SSH and turn off your Windows PC.")

if __name__ == "__main__":
    main()
