FROM debian:bookworm-slim

RUN apt-get update && apt-get install -y --no-install-recommends \
    bind9 \
    bind9-utils \
    dnsutils \
    iproute2 \
    iputils-ping \
    tcpdump \
    && rm -rf /var/lib/apt/lists/* \
    && mkdir -p /var/cache/bind /run/named \
    && chown -R bind:bind /var/cache/bind /run/named

COPY named.conf /etc/bind/named.conf
COPY db.lab.template /etc/bind/db.lab.template
COPY entrypoint.sh /entrypoint.sh

RUN sed -i 's/\r$//' /etc/bind/named.conf /etc/bind/db.lab.template /entrypoint.sh \
    && chmod +x /entrypoint.sh

ENTRYPOINT ["/entrypoint.sh"]
