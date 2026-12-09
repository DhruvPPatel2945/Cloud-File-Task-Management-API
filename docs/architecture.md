# Architecture, Least Privilege & Network Separation

This project isolates internal data/storage services on a private Docker network (`internal_net`) while exposing only the edge proxy/API on `public_net`, and applies least-privilege IAM at both the **Floci S3** layer and the **FastAPI application** layer.

## Network Topology

```mermaid
flowchart LR
    Client["Client / Browser / curl"] -->|"HTTPS / HTTP"| Edge["Nginx (Phase 11) / API :8000 (Phase 9)"]
    Client -->|"Presigned S3 GET (SigV4, 127.0.0.1:4566)"| Floci

    subgraph public_net ["public_net (bridge)"]
        Edge
        Floci["Floci S3 + IAM (:4566 bound to 127.0.0.1)"]
    end

    subgraph internal_net ["internal_net (internal: true - no internet/host route)"]
        Edge -.->|"SQLAlchemy :5432"| DB["PostgreSQL 16 (no host port)"]
        Edge -.->|"boto3 S3 :4566"| Floci
    end
```

## Access & Credential Matrix

| Component | Can Reach | Cannot Reach | Credential Scope |
|---|---|---|---|
| Host / External Client | `api:8000` (or Nginx `:443/:80`), `127.0.0.1:4566` (SigV4 presigned URLs only) | `db:5432` (no published port, `internal_net` only) | JWT Bearer token for API; short-lived SigV4 query signature for S3 GET |
| `api` container | `db:5432`, `floci:4566` via `internal_net` | Other users' S3 buckets / bucket management (`CreateBucket`, `DeleteBucket`, `iam:*`) | Dedicated Floci IAM user `task-api-app-user` (`s3:PutObject`, `s3:GetObject`, `s3:DeleteObject`, `s3:ListBucket` on `task-api-files`) |
| `db` container | Nothing outbound (`internal: true`) | Host network, internet, external services | PostgreSQL credentials inside `.env` / Compose |
| `floci` container | Internal requests + loopback presigned URLs | Docker socket (intentionally not mounted) | Enforces `FLOCI_SERVICES_IAM_ENFORCEMENT_ENABLED=true`, `FLOCI_SERVICES_S3_ENFORCE_AUTH=true`, `FLOCI_AUTH_VALIDATE_SIGNATURES=true` |

## Application IAM Policy Model (`app/iam.py`)

- **`member` (default for `/auth/register`)**: `tasks:create`, `tasks:read`, `tasks:update`, `tasks:delete`, `files:upload`, `files:read`, `files:download`, `files:delete`, `iam:inspect` — all scoped to `resource.owner_id == principal.id`.
- **`readonly`**: `tasks:read`, `files:read`, `files:download`, `iam:inspect` — write/delete routes return `403 Forbidden`.
- **`admin`**: `member` permissions + `iam:audit` (`GET /iam/policies`).
