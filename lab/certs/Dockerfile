FROM alpine:3.20

RUN apk add --no-cache openssl

COPY generate_certs.sh /generate_certs.sh
RUN sed -i 's/\r$//' /generate_certs.sh && chmod +x /generate_certs.sh

ENTRYPOINT ["/generate_certs.sh"]
