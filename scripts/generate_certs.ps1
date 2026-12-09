param(
    [string]$CertDir = "nginx\certs"
)

$ErrorActionPreference = "Stop"

New-Item -ItemType Directory -Force -Path $CertDir | Out-Null
$resolved = (Resolve-Path $CertDir).Path

$openssl = Get-Command openssl -ErrorAction SilentlyContinue
if ($openssl) {
    & openssl req -x509 -nodes -days 365 -newkey rsa:2048 `
        -keyout "$resolved\selfsigned.key" `
        -out "$resolved\selfsigned.crt" `
        -subj "/CN=localhost/O=CloudTaskAPI/C=US" `
        -addext "subjectAltName=DNS:localhost,IP:127.0.0.1"
} else {
    docker run --rm -v "${resolved}:/certs" alpine:3.20 sh -c `
        "apk add --no-cache openssl >/dev/null && openssl req -x509 -nodes -days 365 -newkey rsa:2048 -keyout /certs/selfsigned.key -out /certs/selfsigned.crt -subj '/CN=localhost/O=CloudTaskAPI/C=US' -addext 'subjectAltName=DNS:localhost,IP:127.0.0.1'"
}

Write-Output "Generated self-signed certificate in $resolved"
