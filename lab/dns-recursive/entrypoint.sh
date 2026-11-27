#!/bin/sh
set -eu

UPSTREAM_DNS_IP="${UPSTREAM_DNS_IP:-10.20.0.53}"
ROUTER_IP="${ROUTER_IP:-10.10.0.254}"
DNSSEC_VALIDATION="${DNSSEC_VALIDATION:-no}"
SEND_COOKIE="${SEND_COOKIE:-no}"

sed -e "s|__UPSTREAM_DNS_IP__|${UPSTREAM_DNS_IP}|g" \
    -e "s|__DNSSEC_VALIDATION__|${DNSSEC_VALIDATION}|g" \
    -e "s|__SEND_COOKIE__|${SEND_COOKIE}|g" \
    /etc/bind/named.conf.template > /etc/bind/named.conf

named-checkconf /etc/bind/named.conf

ip route replace default via "$ROUTER_IP"

echo "[dns-recursive] Forwarding .lab -> ${UPSTREAM_DNS_IP} (gw=${ROUTER_IP}, dnssec=${DNSSEC_VALIDATION}, send-cookie=${SEND_COOKIE})"
exec /usr/sbin/named -g -u bind
