#!/bin/sh
# Standalone container entrypoint.
#
# Used by both `make docker-solo` (single container) and the `app` service in
# docker-compose. The `seed_*` commands are idempotent thanks to --if-empty,
# so re-running this on container restart is safe.
set -e

python manage.py migrate --noinput
python manage.py seed_users     --if-empty
python manage.py seed_snapshots --if-empty

# `exec` replaces the shell so signals (SIGTERM from `docker stop`) reach gunicorn directly.
exec gunicorn treasury_app.wsgi:application \
    --bind 0.0.0.0:8000 \
    --workers 3 \
    --access-logfile -
