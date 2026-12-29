#!/bin/bash
set -euo pipefail
cd -- "$(dirname -- "$0")"
[ "$(id -u)" = 0 ] || { echo '请使用 sudo bash install.sh'; exit 1; }
[ "$(uname -m)" = x86_64 ] || { echo '此离线镜像适用于 Debian amd64'; exit 1; }
sha256sum --check SHA256SUMS
if ! command -v python3 >/dev/null || ! command -v docker >/dev/null; then
  packages=()
  command -v docker >/dev/null || packages+=(docker.io)
  command -v python3 >/dev/null || packages+=(python3)
  apt-get update
  DEBIAN_FRONTEND=noninteractive apt-get install -y --no-install-recommends "${packages[@]}"
fi
docker info >/dev/null 2>&1 || systemctl start docker
exec python3 -I setup.py "$@"
