# syntax=docker/dockerfile:1
# Postfix receive-only SMTP gateway
FROM ubuntu:24.04

ENV DEBIAN_FRONTEND=noninteractive

RUN apt-get update && apt-get install -y --no-install-recommends \
    postfix \
    postfix-pcre \
    python3 \
    openssl \
    ca-certificates \
    && rm -rf /var/lib/apt/lists/*

# Copy config & stdlib hook scripts
COPY main.cf /etc/postfix/main.cf
COPY master.cf /etc/postfix/master.cf
COPY recipient_validator.py /usr/local/bin/recipient_validator.py
COPY deliver_to_worker.py /usr/local/bin/deliver_to_worker.py
COPY entrypoint.sh /usr/local/bin/entrypoint.sh

RUN chmod +x /usr/local/bin/recipient_validator.py /usr/local/bin/deliver_to_worker.py /usr/local/bin/entrypoint.sh && \
    printf "/.*/ OK\n" > /etc/postfix/virtual_domains.pcre

EXPOSE 25

ENTRYPOINT ["/usr/local/bin/entrypoint.sh"]
