#!/bin/sh
set -e

python - <<'PY'
import os, time
import psycopg

db_url = os.environ.get("DATABASE_URL", "")
if db_url.startswith(("postgres://", "postgresql://")):
    for attempt in range(30):
        try:
            with psycopg.connect(db_url, connect_timeout=3):
                print("PostgreSQL is ready.")
                break
        except Exception as exc:
            print(f"Waiting for PostgreSQL ({attempt + 1}/30): {exc}")
            time.sleep(1)
    else:
        raise SystemExit("PostgreSQL did not become ready in time.")
PY

python manage.py migrate --noinput
python manage.py collectstatic --noinput

exec gunicorn config.wsgi:application \
  --bind 0.0.0.0:${PORT:-8000} \
  --workers ${GUNICORN_WORKERS:-3} \
  --timeout 60 \
  --access-logfile -
