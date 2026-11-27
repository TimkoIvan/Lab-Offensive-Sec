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
    && chown -R bind:bind /var/cache/bind /run/named \
    && rndc-confgen -a -b 256 \
    && chown bind:bind /etc/bind/rndc.key \
    && chmod 640 /etc/bind/rndc.key

COPY named.conf.template /etc/bind/named.conf.template
COPY entrypoint.sh /entrypoint.sh

RUN sed -i 's/\r$//' /etc/bind/named.conf.template /entrypoint.sh \
    && chmod +x /entrypoint.sh

ENTRYPOINT ["/entrypoint.sh"]
