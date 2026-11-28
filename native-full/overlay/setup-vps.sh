#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
if [[ $EUID -ne 0 ]]; then
  echo 'Run with sudo bash setup-vps.sh --api-host ... --dashboard-origin ... --email ...' >&2
  exit 1
fi
# Drain the local worker before updating its shared Python runtime.
if systemctl is-active --quiet devyn-worker; then
  systemctl stop devyn-worker
fi
bash deploy/ubuntu/install.sh "$@"
/opt/devyn/venv/bin/python -m pip install --upgrade --force-reinstall /opt/devyn/app/workers/telegram-worker
if [[ -f /etc/devyn/worker.env && -f /etc/systemd/system/devyn-worker.service ]]; then
  systemctl enable --now devyn-worker
fi
echo 'API + PostgreSQL + worker package installed.'
echo 'First install: create admin, then create a Linux worker in the dashboard.'
echo 'Activate 24/7 worker: sudo /opt/devyn/venv/bin/python /opt/devyn/app/deploy/ubuntu/configure_worker.py'
