#!/usr/bin/env bash
set -euo pipefail

# Generate a self-signed TLS certificate for local HTTPS via Nginx.
CERT_DIR="${1:-nginx/certs}"
mkdir -p "${CERT_DIR}"

openssl req -x509 -nodes -days 365 -newkey rsa:2048 \
  -keyout "${CERT_DIR}/selfsigned.key" \
  -out "${CERT_DIR}/selfsigned.crt" \
  -subj "/CN=localhost/O=CloudTaskAPI/C=US" \
  -addext "subjectAltName=DNS:localhost,IP:127.0.0.1"

chmod 600 "${CERT_DIR}/selfsigned.key"
chmod 644 "${CERT_DIR}/selfsigned.crt"
echo "Generated self-signed certificate in ${CERT_DIR}/"
