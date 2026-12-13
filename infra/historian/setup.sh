#!/bin/sh
# Write .env with fresh passwords, once, and start the historian. Grafana: admin, ADMIN_PASSWORD from .env.
set -eu
cd "$(dirname "$0")"
if [ ! -f .env ]; then
  umask 077
  cat > .env <<END
DB_PASSWORD=$(openssl rand -hex 16)
ADMIN_PASSWORD=Lab-$(openssl rand -hex 8)
END
fi
docker compose up -d
