#!/bin/sh
set -e
if [ "$RUN_SETUP" = "1" ]; then
  echo "Waiting for database..."
  until pg_isready -h "$POSTGRES_HOST" -p "${POSTGRES_PORT:-5432}" -U "$POSTGRES_USER" >/dev/null 2>&1; do sleep 1; done
  python manage.py migrate --noinput
  python manage.py collectstatic --noinput
fi
exec "$@"
