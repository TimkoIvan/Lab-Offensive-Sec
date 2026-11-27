#!/bin/sh
set -eu

DNS_AUTH_IP="${DNS_AUTH_IP:-10.20.0.53}"
WEBSERVER_IP="${WEBSERVER_IP:-10.20.0.80}"
ROUTER_IP="${ROUTER_IP:-10.20.0.254}"

sed -e "s|__DNS_AUTH_IP__|${DNS_AUTH_IP}|g" \
    -e "s|__WEBSERVER_IP__|${WEBSERVER_IP}|g" \
    /etc/bind/db.lab.template > /etc/bind/db.lab

named-checkconf /etc/bind/named.conf
named-checkzone lab /etc/bind/db.lab

ip route replace default via "$ROUTER_IP"

echo "[dns-auth] Serving .lab zone (ns1=${DNS_AUTH_IP}, web=${WEBSERVER_IP}, gw=${ROUTER_IP})"
exec /usr/sbin/named -g -u bind
