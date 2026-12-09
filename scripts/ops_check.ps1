$ErrorActionPreference = "Stop"

Write-Output "=== Container Status ==="
docker compose ps

Write-Output "`n=== Container Resource Stats ==="
docker stats --no-stream

Write-Output "`n=== Liveness & Readiness Probes (HTTPS) ==="
curl.exe -fsS --cacert nginx/certs/selfsigned.crt https://localhost/health
Write-Output ""
curl.exe -fsS --cacert nginx/certs/selfsigned.crt https://localhost/health/ready
Write-Output ""

Write-Output "`n=== Recent API Logs ==="
docker compose logs api --tail 15
