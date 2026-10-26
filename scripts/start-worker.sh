#!/usr/bin/env bash
set -euo pipefail

project_root="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$project_root/apps/backend"

exec "$project_root/.venv/bin/celery" -A app.celery_app.celery worker \
  --loglevel "${CELERY_LOGLEVEL:-INFO}" \
  --concurrency "${CELERY_CONCURRENCY:-1}" \
  --pool "${CELERY_POOL:-solo}" \
  "$@"
