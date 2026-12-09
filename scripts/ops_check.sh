#!/usr/bin/env bash
set -euo pipefail

echo "=== Container Status ==="
docker compose ps

echo ""
echo "=== Container Resource Stats ==="
docker stats --no-stream

echo ""
echo "=== Liveness & Readiness Probes (HTTPS) ==="
curl -fsS --cacert nginx/certs/selfsigned.crt https://localhost/health && echo ""
curl -fsS --cacert nginx/certs/selfsigned.crt https://localhost/health/ready && echo ""

echo ""
echo "=== Recent API Logs ==="
docker compose logs api --tail 15
