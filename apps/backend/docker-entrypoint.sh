#!/usr/bin/env bash
set -e

if [ "$1" = "api" ]; then
    echo "Waiting for PostgreSQL database to be ready..."
    python - << 'EOF'
import time, os, psycopg

url = os.environ.get("DATABASE_URL", "")
conn_url = url.replace("postgresql+psycopg://", "postgresql://")

max_retries = 30
for i in range(max_retries):
    try:
        conn = psycopg.connect(conn_url)
        conn.close()
        print("PostgreSQL is ready and accepting connections.")
        break
    except Exception as e:
        print(f"Waiting for database... retry {i+1}/{max_retries}: {e}")
        time.sleep(2)
else:
    print("Error: Timed out waiting for database.")
    exit(1)
EOF

    echo "Applying Alembic database migrations..."
    alembic upgrade head

    echo "Starting FastAPI with Uvicorn on 0.0.0.0:8000..."
    exec uvicorn app.main:app --host 0.0.0.0 --port 8000

elif [ "$1" = "worker" ]; then
    echo "Starting Celery worker..."
    exec celery -A app.celery_app.celery worker \
        --loglevel="${CELERY_LOGLEVEL:-INFO}" \
        --concurrency="${CELERY_CONCURRENCY:-2}"

else
    exec "$@"
fi
