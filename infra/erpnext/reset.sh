#!/bin/sh
# Empty the ERPNext database. Containers and their network stay up, unlike `docker compose down -v`.
set -eu
cd "$(dirname "$0")"
. ./.env
docker compose exec -T backend bench --site erp reinstall --yes \
  --db-root-username root --db-root-password "$DB_ROOT_PASSWORD" --admin-password "$ADMIN_PASSWORD"
