#!/bin/sh
set -eu

CERT_DIR="/certs"
mkdir -p "$CERT_DIR"

if [ -f "$CERT_DIR/lab-ca.crt" ] && [ -f "$CERT_DIR/webserver.crt" ] && [ -f "$CERT_DIR/webserver.key" ]; then
    echo "[cert-init] Existing lab certificates found; ensuring permissions."
    chmod 644 "$CERT_DIR/lab-ca.crt" "$CERT_DIR/webserver.crt" "$CERT_DIR/webserver.key"
    [ -f "$CERT_DIR/lab-ca.key" ] && chmod 600 "$CERT_DIR/lab-ca.key"
    exit 0
fi

echo "[cert-init] Generating 2IC80 Lab Root CA and webserver TLS certificate..."

cat > /tmp/ca.cnf <<'EOF'
[req]
prompt = no
distinguished_name = dn
x509_extensions = v3_ca

[dn]
CN = 2IC80 Lab Root CA
O = 2IC80 Lab

[v3_ca]
subjectKeyIdentifier = hash
authorityKeyIdentifier = keyid:always,issuer
basicConstraints = critical, CA:TRUE
keyUsage = critical, digitalSignature, cRLSign, keyCertSign
EOF

openssl genrsa -out "$CERT_DIR/lab-ca.key" 4096
openssl req -x509 -new -nodes -key "$CERT_DIR/lab-ca.key" \
    -sha256 -days 3650 \
    -out "$CERT_DIR/lab-ca.crt" \
    -config /tmp/ca.cnf

cat > /tmp/server.cnf <<'EOF'
[req]
prompt = no
distinguished_name = dn
req_extensions = req_ext

[dn]
CN = bank.lab
O = 2IC80 Lab Services

[req_ext]
subjectAltName = @alt_names

[v3_ext]
authorityKeyIdentifier = keyid,issuer
basicConstraints = CA:FALSE
keyUsage = digitalSignature, keyEncipherment
extendedKeyUsage = serverAuth
subjectAltName = @alt_names

[alt_names]
DNS.1 = bank.lab
DNS.2 = shop.lab
DNS.3 = news.lab
DNS.4 = *.lab
IP.1 = 10.20.0.80
IP.2 = 192.168.60.80
EOF

openssl genrsa -out "$CERT_DIR/webserver.key" 2048
openssl req -new -key "$CERT_DIR/webserver.key" \
    -out /tmp/webserver.csr \
    -config /tmp/server.cnf

openssl x509 -req -in /tmp/webserver.csr \
    -CA "$CERT_DIR/lab-ca.crt" \
    -CAkey "$CERT_DIR/lab-ca.key" \
    -CAcreateserial \
    -CAserial /tmp/lab-ca.srl \
    -out "$CERT_DIR/webserver.crt" \
    -days 825 -sha256 \
    -extensions v3_ext -extfile /tmp/server.cnf

chmod 600 "$CERT_DIR/lab-ca.key"
chmod 644 "$CERT_DIR/lab-ca.crt" "$CERT_DIR/webserver.crt" "$CERT_DIR/webserver.key"
rm -f /tmp/ca.cnf /tmp/server.cnf /tmp/webserver.csr /tmp/lab-ca.srl

echo "[cert-init] Done: generated lab-ca.crt and webserver.crt."
