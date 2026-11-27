#!/bin/sh
set -eu

ROUTER_IP="${ROUTER_IP:-10.20.0.254}"
ENABLE_HSTS="${ENABLE_HSTS:-false}"

i=0
while [ ! -f /lab-certs/webserver.crt ] || [ ! -f /lab-certs/webserver.key ]; do
    i=$((i + 1))
    if [ "$i" -ge 30 ]; then
        echo "[webserver] ERROR: /lab-certs/webserver.crt or key not found after 30s" >&2
        exit 1
    fi
    sleep 1
done

if [ "$ENABLE_HSTS" = "true" ] || [ "$ENABLE_HSTS" = "1" ]; then
    HSTS_HEADER='add_header Strict-Transport-Security "max-age=31536000; includeSubDomains" always;'
else
    HSTS_HEADER='# HSTS disabled for baseline downgrade testing'
fi

sed -e "s|__HSTS_HEADER__|${HSTS_HEADER}|g" \
    /app/nginx.conf.template > /etc/nginx/conf.d/lab.conf

nginx -t

ip route replace default via "$ROUTER_IP"

echo "[webserver] Starting Flask + Nginx (gw=${ROUTER_IP}, ENABLE_HSTS=${ENABLE_HSTS})"
gunicorn --bind 127.0.0.1:5000 --workers 2 app:app --daemon
exec nginx -g "daemon off;"
