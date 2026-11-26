#!/bin/sh
# Daily database backup. Keeps 14 days. Run from the project folder (cron does this for you, see README).
set -e
cd "$(dirname "$0")/.."
. ./.env
mkdir -p backups
FILE="backups/flo_$(date +%Y%m%d_%H%M%S).sql.gz"
docker compose exec -T db pg_dump -U "$POSTGRES_USER" -d "$POSTGRES_DB" --no-owner | gzip > "$FILE"
# Verify: a backup that is empty or truncated is useless
gzip -t "$FILE"
[ "$(gzip -dc "$FILE" | grep -c 'CREATE TABLE')" -gt 10 ] || { echo "BACKUP LOOKS WRONG: $FILE"; exit 1; }
find backups -name 'flo_*.sql.gz' -mtime +14 -delete
echo "Backup OK: $FILE"
