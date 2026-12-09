# Operations Runbook (Phase 12)

## 1. Start / Stop / Status
- Start full stack (Nginx HTTPS + API + PostgreSQL + Floci):
  ```bash
  docker compose up -d --build --wait
  ```
- Apply database migrations inside the internal network:
  ```bash
  docker compose exec -T api alembic upgrade head
  ```
- Stop containers while preserving `postgres_data` and `floci_data` volumes:
  ```bash
  docker compose down
  ```
  > Never pass `-v` unless you intentionally want to wipe all database and S3 data.

## 2. Health & Readiness Checks
- **Liveness** (`GET https://localhost/health`): returns `200 {"status": "healthy"}` whenever FastAPI is responsive.
- **Readiness** (`GET https://localhost/health/ready`): probes PostgreSQL (`SELECT 1`) and Floci S3 (`HeadBucket`):
  - `200`: `{"status": "ready", "checks": {"database": "ok", "storage": "ok"}}`
  - `503`: `{"status": "degraded", "checks": {"database": "error"|"ok", "storage": "error"|"ok"}}`
- Run operational snapshot:
  ```powershell
  powershell -NoProfile -ExecutionPolicy Bypass -File scripts/ops_check.ps1
  ```
  Or on Linux / Ubuntu VM:
  ```bash
  bash scripts/ops_check.sh
  ```

## 3. Logs & Container Metrics
- Stream structured JSON logs from the API:
  ```bash
  docker compose logs -f api --tail 100
  ```
  Every log line includes `timestamp`, `level`, `logger`, `message`, and `request_id` (matching the `X-Request-ID` response header). Passwords, JWT tokens, and presigned URLs are never logged.
- Check Nginx proxy access/error logs:
  ```bash
  docker compose logs nginx --tail 100
  ```
- Inspect CPU/memory/network usage:
  ```bash
  docker stats --no-stream
  ```

## 4. Failure Diagnosis & Recovery Playbook

| Symptom | Diagnostic Check | Root Cause & Recovery |
|---|---|---|
| `GET /health/ready` returns `503` with `"database": "error"` | `docker compose ps` & `docker compose logs db --tail 50` | PostgreSQL container is stopped/unhealthy or `DATABASE_URL` mismatch. Fix `.env`/Compose and run `docker compose up -d --wait db`. |
| `GET /health/ready` returns `503` with `"storage": "error"` | `docker compose logs floci --tail 50` & `docker compose logs api --tail 50` | Floci stopped, bucket missing, or IAM credentials invalid. Start Floci (`docker compose up -d --wait floci`) and re-run `scripts/bootstrap_floci_iam.py --endpoint http://floci:4566 --write-env .env`. |
| `api` crashes on startup with `RuntimeError: Invalid or missing configuration` | `docker compose logs api --tail 30` | Missing `DATABASE_URL`, short `<32` char `JWT_SECRET_KEY`, or missing S3 env vars in `.env`. Copy `.env.example` to `.env`, set valid secrets, then `docker compose up -d --force-recreate api`. |
| `502 Bad Gateway` from Nginx | `docker compose ps` & `docker compose logs api --tail 50` | `api` container stopped or crashed. Inspect `api` logs and run `docker compose up -d --wait api`. |
