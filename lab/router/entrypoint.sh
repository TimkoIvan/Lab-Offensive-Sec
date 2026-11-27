#!/bin/sh
set -eu

LAN_SUBNET="${LAN_SUBNET:-10.10.0.0/24}"
WAN_SUBNET="${WAN_SUBNET:-10.20.0.0/24}"

sysctl -w net.ipv4.ip_forward=1 >/dev/null 2>&1 || true

# Remove any Docker-injected default route so router cannot forward out to the internet
ip route del default 2>/dev/null || true

# Enforce strict offline isolation: forward ONLY between LAN and WAN
iptables -F FORWARD
iptables -P FORWARD DROP
iptables -A FORWARD -s "$LAN_SUBNET" -d "$WAN_SUBNET" -j ACCEPT
iptables -A FORWARD -s "$WAN_SUBNET" -d "$LAN_SUBNET" -j ACCEPT

echo "[router] IP forwarding: $(cat /proc/sys/net/ipv4/ip_forward)"
echo "[router] Interfaces:"
ip -brief addr
echo "[router] Routes:"
ip route
echo "[router] FORWARD rules:"
iptables -S FORWARD

exec sleep infinity
