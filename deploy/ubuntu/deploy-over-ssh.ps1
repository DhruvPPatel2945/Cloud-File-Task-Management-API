param(
    [Parameter(Mandatory = $true)]
    [string]$VmHost,
    [string]$VmUser = "deploy",
    [string]$SshKey = "$env:USERPROFILE\.ssh\id_ed25519",
    [string]$AppDir = "/opt/cloud-task-api",
    [string]$RepoUrl = "https://github.com/DhruvPPatel2945/Cloud-File-Task-Management-API.git",
    [string]$Branch = "main"
)

$ErrorActionPreference = "Stop"

$remoteCmd = @"
set -euo pipefail
if [ ! -d "$AppDir/.git" ]; then
  git clone --branch "$Branch" "$RepoUrl" "$AppDir"
else
  git -C "$AppDir" fetch origin "$Branch"
  git -C "$AppDir" checkout "$Branch"
  git -C "$AppDir" pull --ff-only origin "$Branch"
fi
cd "$AppDir"
if [ ! -f .env ]; then
  cp .env.example .env
  JWT_SECRET=`$(python3 -c "import secrets; print(secrets.token_hex(32))")
  sed -i "s|^JWT_SECRET_KEY=.*|JWT_SECRET_KEY=`$JWT_SECRET|" .env
fi
if [ ! -f nginx/certs/selfsigned.crt ] || [ ! -f nginx/certs/selfsigned.key ]; then
  bash scripts/generate_certs.sh nginx/certs
fi
docker compose up -d --build --wait db floci
docker compose run --rm --no-deps -v "$AppDir/.env:/app/.env" --entrypoint python api /app/scripts/bootstrap_floci_iam.py --endpoint http://floci:4566 --write-env /app/.env
docker compose up -d --build --wait
docker compose exec -T api alembic upgrade head
docker compose ps
"@

ssh -i $SshKey -o StrictHostKeyChecking=accept-new "$VmUser@$VmHost" $remoteCmd
