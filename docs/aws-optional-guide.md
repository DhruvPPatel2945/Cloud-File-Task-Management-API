# Phase 13 (Optional) — AWS Migration Guide ($0 Local Floci Used by Default)

This project runs at **$0 cost** locally using **Floci** (`floci/floci:latest`) for S3, IAM, and SigV4 validation, PostgreSQL 16, FastAPI, and Nginx.

If you ever choose to deploy to real AWS later (outside this $0 local setup):

## Local Floci -> Real AWS Mapping
| Local Component | AWS Equivalent | Required Config Change |
|---|---|---|
| `floci` S3 (`http://floci:4566`) | Amazon S3 bucket | Remove `S3_ENDPOINT_URL` / `S3_PUBLIC_ENDPOINT_URL` overrides (or omit `endpoint_url` in `app/storage.py` when empty) and use IAM instance role / task role instead of static keys. |
| `task-api-app-user` Floci IAM policy | IAM Role for EC2 / ECS Task | Attach `TaskApiS3LeastPrivilegePolicy` (`s3:PutObject`, `s3:GetObject`, `s3:DeleteObject`, `s3:ListBucket` on your bucket). |
| `db` (`postgres:16` on `internal_net`) | Amazon RDS for PostgreSQL (Private Subnet) | Update `DATABASE_URL` with SSL (`?sslmode=require`) in Secrets Manager / `.env`. |
| `nginx` + self-signed cert | ALB + ACM TLS certificate (or Nginx + Let's Encrypt) | Point DNS domain to ALB/EC2 and restrict Security Groups to ports `80`/`443` inbound only. |

## Cleanup Discipline (If You Ever Provision AWS Resources)
1. Enable MFA on root + configure AWS Budgets billing alerts before creating any resources.
2. Delete uploaded objects and the S3 bucket, terminate EC2/ECS compute, delete RDS instances (skipping final snapshot if disposable), and remove unused Elastic IPs, NAT Gateways, and EBS snapshots.
3. Verify zero active resources remain across the Billing & Cost Management console and Resource Groups / Tag Editor.
