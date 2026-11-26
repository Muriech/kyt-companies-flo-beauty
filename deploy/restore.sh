#!/bin/sh
# Restore a backup:  sh deploy/restore.sh backups/flo_YYYYMMDD_HHMMSS.sql.gz
# WARNING: replaces ALL current data.
set -e
[ -f "$1" ] || { echo "Give the backup file name"; exit 1; }
cd "$(dirname "$0")/.."
. ./.env
printf "This REPLACES all current data with %s. Type YES to continue: " "$1"; read ans; [ "$ans" = "YES" ] || exit 1
docker compose stop web worker beat
docker compose exec -T db psql -U "$POSTGRES_USER" -d postgres -c "DROP DATABASE IF EXISTS $POSTGRES_DB;" -c "CREATE DATABASE $POSTGRES_DB OWNER $POSTGRES_USER;"
gzip -dc "$1" | docker compose exec -T db psql -U "$POSTGRES_USER" -d "$POSTGRES_DB" -v ON_ERROR_STOP=1 -q
docker compose start web worker beat
echo "Restore finished."
