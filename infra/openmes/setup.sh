#!/bin/sh
# Write .env with fresh passwords, once, and start OpenMES. The admin password is in .env.
set -eu
cd "$(dirname "$0")"
if [ ! -f .env ]; then
  umask 077
  cat > .env <<END
APP_KEY=base64:$(openssl rand -base64 32)
DB_PASSWORD=$(openssl rand -hex 16)
REVERB_APP_SECRET=$(openssl rand -hex 16)
ADMIN_PASSWORD=Lab-$(openssl rand -hex 8)
END
fi
docker compose up -d
