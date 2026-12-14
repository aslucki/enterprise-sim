# Takes outgoing mail and hands every message to Dovecot, whatever its address: nothing can leave this machine.
FROM debian:13-slim
RUN apt-get update && apt-get install -y --no-install-recommends postfix && rm -rf /var/lib/apt/lists/*
RUN postconf -e \
    'maillog_file=/dev/stdout' \
    'default_transport=lmtp:inet:dovecot:31026' \
    'relay_transport=lmtp:inet:dovecot:31026' \
    'local_transport=lmtp:inet:dovecot:31026' \
    'lmtp_host_lookup=native' \
    'smtp_dns_support_level=disabled' \
    'myhostname=mail.herschel-drive.example' \
    'mydestination=' \
    'relay_domains=example' \
    'local_recipient_maps=' \
    'mynetworks=0.0.0.0/0' \
    'smtpd_relay_restrictions=permit_mynetworks,reject' \
    'inet_protocols=ipv4' \
    'compatibility_level=3.6'
CMD ["postfix", "start-fg"]
