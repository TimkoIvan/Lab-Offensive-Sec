#!/bin/sh
set -eu

ROUTER_IP="${ROUTER_IP:-10.10.0.254}"
DNS_SERVER_IP="${DNS_SERVER_IP:-10.10.0.53}"

i=0
while [ ! -f /lab-certs/lab-ca.crt ]; do
    i=$((i + 1))
    if [ "$i" -ge 30 ]; then
        echo "[${CLIENT_NAME:-client}] ERROR: /lab-certs/lab-ca.crt not found after 30s" >&2
        exit 1
    fi
    sleep 1
done

cp /lab-certs/lab-ca.crt /usr/local/share/ca-certificates/lab-ca.crt
update-ca-certificates >/dev/null

ip route replace default via "$ROUTER_IP"
printf "nameserver %s\n" "$DNS_SERVER_IP" > /etc/resolv.conf

echo "[${CLIENT_NAME:-client}] Ready (gw=${ROUTER_IP}, dns=${DNS_SERVER_IP}, role=${CLIENT_ROLE:-active})"
exec python3 /app/simulate_user.py
