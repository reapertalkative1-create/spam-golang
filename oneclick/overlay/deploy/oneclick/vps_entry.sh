#!/usr/bin/env bash
set -euo pipefail
if [[ $EUID -ne 0 ]]; then echo 'Can quyen root/sudo.' >&2; exit 1; fi
source /etc/os-release
if [[ ${ID:-} != ubuntu || ${VERSION_ID:-} != 24.04 ]]; then echo 'Can Ubuntu 24.04 LTS.' >&2; exit 1; fi
export DEBIAN_FRONTEND=noninteractive
export PYTHONUNBUFFERED=1
apt-get update
apt-get install -y python3 python3-venv python3-pip
exec python3 "$(dirname "$0")/vps_install.py" "$1"
