# Phase 11 — Nginx Reverse Proxy & Self-Signed HTTPS

## What Nginx Does Here
1. **HTTP -> HTTPS Redirect (`:80` -> `:443`)**: Any plaintext request to `http://localhost/...` receives `301 Moved Permanently` pointing to `https://localhost/...`.
2. **TLS Termination (`:443`)**: Nginx terminates TLS 1.2/1.3 using `nginx/certs/selfsigned.crt` and `nginx/certs/selfsigned.key` (which remain untracked and outside the container image).
3. **Single Public Entrypoint**: Only Nginx publishes ports `80` and `443`. The `api`, `floci`, and `db` containers sit on internal Docker networks (`proxy_net` and `internal_net`) with zero host ports published.
4. **Presigned S3 Downloads Over HTTPS**: `location ^~ /task-api-files/` proxies directly to `http://floci:4566` while preserving `Host` and the exact URI path so AWS SigV4 signatures remain valid.

## Why Browsers Show a Certificate Warning
`selfsigned.crt` is signed by itself rather than a Certificate Authority trusted by Windows/Linux/browsers. That is expected for local/VM learning; in `curl` or `httpx`, pass `--cacert nginx/certs/selfsigned.crt` (or `verify="nginx/certs/selfsigned.crt"`) to verify the certificate cleanly without disabling TLS checks.

## Regenerate Certificates
On Linux / Ubuntu VM:
```bash
bash scripts/generate_certs.sh
```
On Windows PowerShell:
```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File scripts/generate_certs.ps1
```
