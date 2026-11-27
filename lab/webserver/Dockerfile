FROM python:3.11-slim

RUN apt-get update && apt-get install -y --no-install-recommends \
    nginx \
    iproute2 \
    iputils-ping \
    curl \
    ca-certificates \
    && rm -rf /var/lib/apt/lists/* \
    && rm -f /etc/nginx/sites-enabled/default /etc/nginx/conf.d/default.conf \
    && pip install --no-cache-dir flask gunicorn

WORKDIR /app
COPY nginx.conf.template /app/nginx.conf.template
COPY app.py /app/app.py
COPY entrypoint.sh /entrypoint.sh

RUN sed -i 's/\r$//' /app/nginx.conf.template /app/app.py /entrypoint.sh \
    && chmod +x /entrypoint.sh

ENTRYPOINT ["/entrypoint.sh"]
