# Architecture, Least Privilege & Network Separation

This project isolates internal data/storage services behind Nginx on private Docker networks (`proxy_net` and `internal_net`) while exposing only `:80` and `:443` on `public_net`, and applies least-privilege IAM at both the **Floci S3** layer and the **FastAPI application** layer.

## Network Topology

```mermaid
flowchart LR
    Client["Client / Browser / curl"] -->|"HTTPS :443 (HTTP :80 -> 301)"| Nginx["Nginx Reverse Proxy (:80, :443)"]

    subgraph public_net ["public_net (bridge)"]
        Nginx
    end

    subgraph proxy_net ["proxy_net (internal: true)"]
        Nginx -->|"http://api:8000"| API["FastAPI API (no host port)"]
        Nginx -->|"https://localhost/task-api-files/... -> http://floci:4566"| Floci["Floci S3 + IAM (no host port)"]
    end

    subgraph internal_net ["internal_net (internal: true - no internet/host route)"]
        API -->|"SQLAlchemy :5432"| DB["PostgreSQL 16 (no host port)"]
        API -->|"boto3 S3 :4566"| Floci
    end
```

## Access & Credential Matrix

| Component | Can Reach | Cannot Reach | Credential Scope |
|---|---|---|---|
| Host / External Client | `nginx:80` (301 redirect), `nginx:443` (HTTPS API + presigned S3 GET) | `api:8000`, `floci:4566`, `db:5432` (no published ports) | JWT Bearer token for API; short-lived SigV4 query signature for `/task-api-files/*` |
| `nginx` container | `api:8000` and `floci:4566` via `proxy_net` | `db:5432` (`internal_net` only) | TLS server cert (`nginx/certs/selfsigned.crt` + `.key`) |
| `api` container | `db:5432`, `floci:4566` via `internal_net` | Other buckets / bucket admin (`CreateBucket`, `DeleteBucket`, `iam:*`) | Dedicated Floci IAM user `task-api-app-user` (`s3:PutObject`, `s3:GetObject`, `s3:DeleteObject`, `s3:ListBucket` on `task-api-files`) |
| `db` container | Nothing outbound (`internal: true`) | Host network, internet, external services | PostgreSQL credentials inside `.env` / Compose |
| `floci` container | Internal API + Nginx presigned GET requests | Docker socket (intentionally not mounted) | Enforces `FLOCI_SERVICES_IAM_ENFORCEMENT_ENABLED=true`, `FLOCI_SERVICES_S3_ENFORCE_AUTH=true`, `FLOCI_AUTH_VALIDATE_SIGNATURES=true` |
