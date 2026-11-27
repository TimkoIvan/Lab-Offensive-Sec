FROM python:3.11-slim

RUN apt-get update && apt-get install -y --no-install-recommends \
    iproute2 \
    iputils-ping \
    dnsutils \
    curl \
    ca-certificates \
    tcpdump \
    && rm -rf /var/lib/apt/lists/* \
    && pip install --no-cache-dir requests beautifulsoup4

ENV REQUESTS_CA_BUNDLE=/etc/ssl/certs/ca-certificates.crt
ENV SSL_CERT_FILE=/etc/ssl/certs/ca-certificates.crt
ENV PYTHONUNBUFFERED=1

WORKDIR /app
COPY simulate_user.py /app/simulate_user.py
COPY entrypoint.sh /entrypoint.sh

RUN sed -i 's/\r$//' /app/simulate_user.py /entrypoint.sh \
    && chmod +x /entrypoint.sh

ENTRYPOINT ["/entrypoint.sh"]
