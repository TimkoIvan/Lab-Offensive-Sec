FROM lscr.io/linuxserver/firefox:latest

RUN if command -v apt-get >/dev/null 2>&1; then \
        apt-get update && apt-get install -y --no-install-recommends iproute2 ca-certificates && rm -rf /var/lib/apt/lists/*; \
    elif command -v apk >/dev/null 2>&1; then \
        apk add --no-cache iproute2 ca-certificates; \
    fi

RUN mkdir -p /etc/firefox/policies /usr/lib/firefox/distribution /custom-cont-init.d

COPY policies.json /etc/firefox/policies/policies.json
COPY policies.json /usr/lib/firefox/distribution/policies.json
COPY custom-cont-init.d/10-setup-lab.sh /custom-cont-init.d/10-setup-lab.sh

RUN sed -i 's/\r$//' /etc/firefox/policies/policies.json /usr/lib/firefox/distribution/policies.json /custom-cont-init.d/10-setup-lab.sh \
    && chmod +x /custom-cont-init.d/10-setup-lab.sh
