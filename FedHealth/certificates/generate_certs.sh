#!/bin/bash
# Generate self-signed TLS certificates for AWS EC2 + Local Docker deployment.
#
# Generates:
#   ca.pem / ca.key         — Certificate Authority
#   server.pem / server.key — Server certificate signed by CA (with SAN)
#
# Usage:
#   bash certificates/generate_certs.sh <AWS_PUBLIC_IP_OR_DNS>
#   # Example:
#   bash certificates/generate_certs.sh 13.234.56.78
#   # Local-only fallback (CN=localhost):
#   bash certificates/generate_certs.sh

set -e
export MSYS_NO_PATHCONV=1

CERT_DIR="$(cd "$(dirname "$0")" && pwd -W 2>/dev/null || pwd)"
SERVER_HOST="${1:-${SERVER_HOST:-localhost}}"
echo "Generating certificates in: $CERT_DIR (host: $SERVER_HOST)"

SAN_ENTRIES="DNS:localhost,IP:127.0.0.1"
if [ "$SERVER_HOST" != "localhost" ] && [ "$SERVER_HOST" != "127.0.0.1" ]; then
    if echo "$SERVER_HOST" | grep -Eq '^[0-9]+\.[0-9]+\.[0-9]+\.[0-9]+$'; then
        SAN_ENTRIES="$SAN_ENTRIES,IP:$SERVER_HOST"
    else
        SAN_ENTRIES="$SAN_ENTRIES,DNS:$SERVER_HOST"
    fi
fi

EXT_FILE="$CERT_DIR/.server_ext.tmp"
trap 'rm -f "$EXT_FILE" "$CERT_DIR/server.csr" "$CERT_DIR/ca.srl"' EXIT
cat > "$EXT_FILE" <<EOF
subjectAltName=${SAN_ENTRIES}
extendedKeyUsage=serverAuth
EOF

# 1. Generate CA key and certificate
echo "[1/3] Generating Certificate Authority..."
openssl req -x509 -newkey rsa:4096 -days 365 -nodes \
    -keyout "$CERT_DIR/ca.key" \
    -out "$CERT_DIR/ca.pem" \
    -subj "/CN=FedHealth-CA/O=FedHealth/C=IN"

# 2. Generate server key and CSR
echo "[2/3] Generating server certificate for $SERVER_HOST..."
openssl req -newkey rsa:4096 -nodes \
    -keyout "$CERT_DIR/server.key" \
    -out "$CERT_DIR/server.csr" \
    -subj "/CN=${SERVER_HOST}/O=FedHealth/C=IN"

# 3. Sign server certificate with CA including Subject Alternative Names
echo "[3/3] Signing server certificate with SAN (${SAN_ENTRIES})..."
openssl x509 -req \
    -in "$CERT_DIR/server.csr" \
    -CA "$CERT_DIR/ca.pem" \
    -CAkey "$CERT_DIR/ca.key" \
    -CAcreateserial \
    -out "$CERT_DIR/server.pem" \
    -days 365 \
    -extfile "$EXT_FILE"

echo ""
echo "Certificates generated successfully!"
echo "  CA Certificate:     $CERT_DIR/ca.pem"
echo "  CA Private Key:     $CERT_DIR/ca.key"
echo "  Server Certificate: $CERT_DIR/server.pem"
echo "  Server Private Key: $CERT_DIR/server.key"
echo ""
echo "Deployment next steps:"
echo "  1. Keep ca.pem, server.pem, server.key on AWS EC2."
echo "  2. Copy ONLY ca.pem to your local PC: FedHealth/certificates/ca.pem"
echo "  3. Ensure 'tls.enabled: true' in config.yaml (or TLS_ENABLED=true)."
