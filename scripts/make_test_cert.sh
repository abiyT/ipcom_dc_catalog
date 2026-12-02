#!/bin/sh
# Make a self-signed test certificate for the HTTPS server stack (S15), valid 30 days, for
# localhost, nginx and 127.0.0.1. Only for testing: on the server, put the client's
# certificate (cert.pem, with its chain) and key (key.pem) in certs/ instead (docs/runbook.md).
#
#   docker compose run --rm --no-deps app sh scripts/make_test_cert.sh
set -eu
dir="${1:-certs}"
mkdir -p "$dir"
openssl req -x509 -newkey rsa:2048 -sha256 -nodes -days 30 \
    -keyout "$dir/key.pem" -out "$dir/cert.pem" \
    -subj "/CN=DC Catalog test certificate" \
    -addext "subjectAltName=DNS:localhost,DNS:nginx,IP:127.0.0.1" 2>/dev/null
chmod 600 "$dir/key.pem"
echo "Test certificate written to $dir/cert.pem and $dir/key.pem (30 days)."
