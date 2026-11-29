#!/bin/sh
# Container start-up: apply migrations (waiting for PostgreSQL), create the first administrator once, then run the API.
set -e

attempt=0
until alembic upgrade head; do
  attempt=$((attempt + 1))
  if [ "$attempt" -ge 30 ]; then
    echo "Database migrations failed after $attempt attempts; check DATABASE_URL and the db container." >&2
    exit 1
  fi
  echo "Waiting for the database (attempt $attempt)..."
  sleep 2
done

if [ -n "$ADMIN_EMAIL" ] && [ -n "$ADMIN_PASSWORD" ]; then
  if ! printf '%s\n' "$ADMIN_PASSWORD" | python -m app.cli create-admin --if-missing \
      --email "$ADMIN_EMAIL" --display-name "${ADMIN_DISPLAY_NAME:-Administrator}" --password-stdin; then
    echo "Could not create the administrator from ADMIN_EMAIL/ADMIN_PASSWORD; fix them in .env and restart." >&2
    exit 1
  fi
fi
unset ADMIN_PASSWORD

exec "$@"
