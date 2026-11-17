#!/usr/bin/env bash
set -euo pipefail

project_root="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$project_root"

# Keep native development in sync with the database schema, as Docker startup does.
.venv/bin/alembic -c apps/backend/alembic.ini upgrade head

exec .venv/bin/uvicorn app.main:app \
  --app-dir apps/backend \
  --host "${API_HOST:-127.0.0.1}" \
  --port "${API_PORT:-8000}" \
  --reload
