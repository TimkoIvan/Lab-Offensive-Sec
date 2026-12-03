#!/bin/sh
set -eu

WAN_SUBNET="${WAN_SUBNET:-10.20.0.0/24}"
ROUTER_IP="${ROUTER_IP:-10.10.0.254}"
DNS_SERVER_IP="${DNS_SERVER_IP:-10.10.0.53}"

i=0
while [ ! -f /lab-certs/lab-ca.crt ]; do
    i=$((i + 1))
    if [ "$i" -ge 30 ]; then
        echo "[client-browser] ERROR: /lab-certs/lab-ca.crt not found after 30s" >&2
        exit 1
    fi
    sleep 1
done

if command -v update-ca-certificates >/dev/null 2>&1 && [ -d /usr/local/share/ca-certificates ]; then
    cp /lab-certs/lab-ca.crt /usr/local/share/ca-certificates/lab-ca.crt
    update-ca-certificates >/dev/null
fi

# Route WAN traffic explicitly through the LAN router while preserving gui-mgmt for noVNC
ip route replace "$WAN_SUBNET" via "$ROUTER_IP"
# Drop the default route (via the non-internal gui-mgmt bridge) so the demo browser
# cannot reach the real internet. Lab traffic still works: .lab/WAN via the router,
# noVNC inbound via the directly-connected gui-mgmt subnet (not the default route).
ip route del default 2>/dev/null || true
printf "nameserver %s\n" "$DNS_SERVER_IP" > /etc/resolv.conf

echo "[client-browser] Configured route ${WAN_SUBNET} via ${ROUTER_IP}, dns=${DNS_SERVER_IP}"
