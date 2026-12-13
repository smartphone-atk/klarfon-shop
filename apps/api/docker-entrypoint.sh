#!/bin/sh
set -e
# Local Compose sets RUN_MIGRATIONS=1. On Render, migrations run once per deploy as the
# pre-deploy command instead (ADR 0012), so cron jobs and extra instances never migrate.
if [ "${RUN_MIGRATIONS:-0}" = "1" ]; then
    python manage.py migrate --noinput
fi
exec "$@"
