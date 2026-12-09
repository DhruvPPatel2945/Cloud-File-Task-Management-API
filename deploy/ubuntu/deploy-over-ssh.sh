#!/usr/bin/env bash
set -euo pipefail

# Deploy or update Cloud File & Task Management API over SSH on an Ubuntu VM.
# Usage (from Windows Git Bash / WSL / Linux):
#   VM_HOST=192.168.x.x VM_USER=deploy REPO_URL=https://github.com/<you>/Cloud-File-Task-Management-API.git bash deploy-over-ssh.sh

VM_HOST="${VM_HOST:?Set VM_HOST to your Ubuntu VM IP or hostname}"
VM_USER="${VM_USER:-deploy}"
SSH_KEY="${SSH_KEY:-$HOME/.ssh/id_ed25519}"
APP_DIR="${APP_DIR:-/opt/cloud-task-api}"
REPO_URL="${REPO_URL:-https://github.com/DhruvPPatel2945/Cloud-File-Task-Management-API.git}"
BRANCH="${BRANCH:-main}"

SSH_OPTS=(-i "${SSH_KEY}" -o StrictHostKeyChecking=accept-new)

ssh "${SSH_OPTS[@]}" "${VM_USER}@${VM_HOST}" bash -s -- "${APP_DIR}" "${REPO_URL}" "${BRANCH}" <<'REMOTE'
set -euo pipefail
APP_DIR="$1"
REPO_URL="$2"
BRANCH="$3"

if [[ ! -d "${APP_DIR}/.git" ]]; then
  git clone --branch "${BRANCH}" "${REPO_URL}" "${APP_DIR}"
else
  git -C "${APP_DIR}" fetch origin "${BRANCH}"
  git -C "${APP_DIR}" checkout "${BRANCH}"
  git -C "${APP_DIR}" pull --ff-only origin "${BRANCH}"
fi

cd "${APP_DIR}"

if [[ ! -f .env ]]; then
  cp .env.example .env
  JWT_SECRET="$(python3 -c 'import secrets; print(secrets.token_hex(32))')"
  sed -i "s|^JWT_SECRET_KEY=.*|JWT_SECRET_KEY=${JWT_SECRET}|" .env
  echo "Created .env from .env.example with fresh JWT secret."
fi

if [[ ! -f nginx/certs/selfsigned.crt || ! -f nginx/certs/selfsigned.key ]]; then
  bash scripts/generate_certs.sh nginx/certs
fi

docker compose up -d --build --wait db floci
docker compose run --rm --no-deps -v "${APP_DIR}/.env:/app/.env" --entrypoint python api /app/scripts/bootstrap_floci_iam.py --endpoint http://floci:4566 --write-env /app/.env
docker compose up -d --build --wait
docker compose exec -T api alembic upgrade head
docker compose ps
curl -fsS --cacert nginx/certs/selfsigned.crt https://localhost/health
echo ""
echo "Deployment verified."
REMOTE
