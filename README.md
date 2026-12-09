# Cloud File & Task Management API ($0 Local Cloud Stack)

A FastAPI + PostgreSQL + S3-compatible (**Floci**) + Nginx HTTPS task and file management API engineered for **$0 cost** local cloud development and Ubuntu VM deployment.

## Features
- **Authentication & Security**: User registration, Argon2 password hashing (`pwdlib`), HS256 JWT tokens (`PyJWT`), normalized email uniqueness, and fail-fast Pydantic Settings configuration.
- **Tasks & File Management**:
  - User-owned Task CRUD (`POST/GET/PUT/DELETE /tasks`)
  - File upload (`POST /files/upload` with content-type, magic-byte signature, 5 MiB limit, randomized S3 object keys, optional `task_id` link)
  - File metadata, short-lived SigV4 presigned download URLs (`GET /files/{id}/download`), and deletion (`DELETE /files/{id}`)
- **Least-Privilege IAM & Network Isolation**:
  - Application IAM-style RBAC (`member`, `readonly`, `admin`) via `app/iam.py` + `GET /iam/me` and `GET /iam/policies`
  - Floci IAM enforcement (`FLOCI_SERVICES_IAM_ENFORCEMENT_ENABLED=true`, `FLOCI_SERVICES_S3_ENFORCE_AUTH=true`, `FLOCI_AUTH_VALIDATE_SIGNATURES=true`) with a dedicated least-privilege IAM user (`scripts/bootstrap_floci_iam.py`)
  - Segmented Docker networks (`public_net`, `proxy_net`, `internal_net`): PostgreSQL and Floci have zero published host ports; Nginx `:80`/`:443` is the sole public entrypoint
- **Reverse Proxy, HTTPS & Observability**:
  - Nginx TLS 1.2/1.3 termination with self-signed certificates (`scripts/generate_certs.{sh,ps1}`), HTTP->HTTPS 301 redirect, and HTTPS presigned S3 download proxying
  - Liveness (`GET /health`), dependency readiness (`GET /health/ready`), `X-Request-ID` correlation, structured JSON logs, container `healthcheck`s, and runbook (`docs/runbook.md`)

## Quick Start ($0 Local Stack)
1. Copy `.env.example` to `.env` and set a strong 64-hex `JWT_SECRET_KEY`.
2. Generate local self-signed HTTPS certificates:
   ```powershell
   powershell -NoProfile -ExecutionPolicy Bypass -File scripts/generate_certs.ps1
   ```
3. Start PostgreSQL and Floci, bootstrap the S3 bucket & least-privilege IAM key, then start the full stack:
   ```powershell
   docker compose up -d --wait db floci
   docker compose run --rm --no-deps -v "${PWD}/.env:/app/.env" --entrypoint python api /app/scripts/bootstrap_floci_iam.py --endpoint http://floci:4566 --write-env /app/.env
   docker compose up -d --build --wait
   docker compose exec -T api alembic upgrade head
   ```
4. Verify health & tests:
   ```powershell
   curl.exe --cacert nginx/certs/selfsigned.crt https://localhost/health/ready
   .\.venv\Scripts\python.exe -m pytest -v
   ```

## Documentation
- [Architecture & Network Separation](docs/architecture.md)
- [Nginx & Self-Signed HTTPS](docs/https-nginx.md)
- [Ubuntu VM Deployment over SSH](docs/ubuntu-deployment.md)
- [Operations & Failure Recovery Runbook](docs/runbook.md)
- [Optional Real AWS Migration Guide](docs/aws-optional-guide.md)
