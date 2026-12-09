#!/usr/bin/env bash
set -euo pipefail

# Provision an Ubuntu 22.04/24.04 VM for deploying Cloud File & Task Management API.
# Run as root or with sudo on the target Ubuntu VM:
#   sudo bash setup-vm.sh

DEPLOY_USER="${DEPLOY_USER:-deploy}"
APP_DIR="${APP_DIR:-/opt/cloud-task-api}"
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

if [[ $EUID -ne 0 ]]; then
  echo "Please run this script as root or via sudo." >&2
  exit 1
fi

echo "[1/5] Installing prerequisite packages..."
export DEBIAN_FRONTEND=noninteractive
apt-get update -y
apt-get install -y ca-certificates curl git gnupg openssh-server ufw

echo "[2/5] Installing Docker Engine & Compose plugin from official Docker APT repo..."
install -m 0755 -d /etc/apt/keyrings
if [[ ! -f /etc/apt/keyrings/docker.asc ]]; then
  curl -fsSL https://download.docker.com/linux/ubuntu/gpg -o /etc/apt/keyrings/docker.asc
  chmod a+r /etc/apt/keyrings/docker.asc
fi

# shellcheck disable=SC1091
source /etc/os-release
echo \
  "deb [arch=$(dpkg --print-architecture) signed-by=/etc/apt/keyrings/docker.asc] https://download.docker.com/linux/ubuntu \
  ${VERSION_CODENAME} stable" > /etc/apt/sources.list.d/docker.list

apt-get update -y
apt-get install -y docker-ce docker-ce-cli containerd.io docker-buildx-plugin docker-compose-plugin
systemctl enable --now docker
systemctl enable --now ssh

echo "[3/5] Creating non-root deployment user '${DEPLOY_USER}'..."
if ! id -u "${DEPLOY_USER}" >/dev/null 2>&1; then
  adduser --disabled-password --gecos "" "${DEPLOY_USER}"
fi
usermod -aG docker "${DEPLOY_USER}"

install -d -m 0700 -o "${DEPLOY_USER}" -g "${DEPLOY_USER}" "/home/${DEPLOY_USER}/.ssh"
touch "/home/${DEPLOY_USER}/.ssh/authorized_keys"
chown "${DEPLOY_USER}:${DEPLOY_USER}" "/home/${DEPLOY_USER}/.ssh/authorized_keys"
chmod 0600 "/home/${DEPLOY_USER}/.ssh/authorized_keys"

install -d -m 0755 -o "${DEPLOY_USER}" -g "${DEPLOY_USER}" "${APP_DIR}"

echo "[4/5] Configuring UFW firewall (SSH + HTTP + HTTPS only)..."
ufw allow OpenSSH
ufw allow 80/tcp
ufw allow 443/tcp
ufw --force enable

echo "[5/5] Installing systemd unit..."
if [[ -f "${SCRIPT_DIR}/cloud-task-api.service" ]]; then
  cp "${SCRIPT_DIR}/cloud-task-api.service" /etc/systemd/system/cloud-task-api.service
  sed -i "s|/opt/cloud-task-api|${APP_DIR}|g" /etc/systemd/system/cloud-task-api.service
  sed -i "s|User=deploy|User=${DEPLOY_USER}|g" /etc/systemd/system/cloud-task-api.service
  systemctl daemon-reload
  systemctl enable cloud-task-api.service
fi

echo "VM setup complete. Add your Windows SSH public key to /home/${DEPLOY_USER}/.ssh/authorized_keys."
