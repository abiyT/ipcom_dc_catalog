#!/bin/sh
# Wait for PostgreSQL, then run the given command.
# When the command starts the web server, apply migrations, create the default account on a
# fresh installation (S19) and collect static files first.
set -eu

python - <<'PY'
import os
import sys
import time

import psycopg

params = {
    "dbname": os.environ.get("POSTGRES_DB", "dccatalog"),
    "user": os.environ.get("POSTGRES_USER", "dccatalog"),
    "password": os.environ.get("POSTGRES_PASSWORD", ""),
    "host": os.environ.get("POSTGRES_HOST", "db"),
    "port": os.environ.get("POSTGRES_PORT", "5432"),
}
for attempt in range(60):
    try:
        psycopg.connect(connect_timeout=3, **params).close()
        break
    except psycopg.OperationalError:
        time.sleep(1)
else:
    print("Database did not become available after 60 seconds.", file=sys.stderr)
    sys.exit(1)
PY

if [ "${1:-}" = "gunicorn" ]; then
    python manage.py migrate --noinput
    # A fresh installation (no users yet) gets administrator admin / admin (S19).
    python manage.py ensure_default_admin
    python manage.py collectstatic --noinput --verbosity 0
fi

exec "$@"
