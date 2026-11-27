#!/bin/sh
set -eu

ROUTER_IP="${ROUTER_IP:-10.10.0.254}"
DNS_SERVER_IP="${DNS_SERVER_IP:-10.10.0.53}"

i=0
while [ ! -f /lab-certs/lab-ca.crt ]; do
    i=$((i + 1))
    if [ "$i" -ge 30 ]; then
        echo "[tool-node] ERROR: /lab-certs/lab-ca.crt not found after 30s" >&2
        exit 1
    fi
    sleep 1
done

cp /lab-certs/lab-ca.crt /usr/local/share/ca-certificates/lab-ca.crt
update-ca-certificates >/dev/null

ip route replace default via "$ROUTER_IP"
printf "nameserver %s\n" "$DNS_SERVER_IP" > /etc/resolv.conf

sysctl -w net.ipv4.conf.all.send_redirects=0 >/dev/null 2>&1 || true
sysctl -w net.ipv4.conf.default.send_redirects=0 >/dev/null 2>&1 || true

echo "[tool-node] Ready (gw=${ROUTER_IP}, dns=${DNS_SERVER_IP}); /app/src and /captures mounted."
exec sleep infinity
